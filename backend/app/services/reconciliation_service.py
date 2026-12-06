"""Finance reconciliation and day-end closing."""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Employee, Order
from app.models_platform import (
    DayEndClosing,
    ReconciliationLine,
    ReconciliationRun,
    ReconciliationStatusEnum,
    ReconciliationVariance,
)
from app.services.audit_service import AuditService


class ReconciliationService:
    TOLERANCE = Decimal("0.01")

    @staticmethod
    def _generate_recon_no(db: Session) -> str:
        from app.services import numbering_service
        return numbering_service.next_reconciliation_number(db)

    @staticmethod
    def _order_delivered_value(order: Order) -> Decimal:
        """Value of goods the customer kept (0 if the delivery was not approved or nothing was delivered)."""
        from app.services import pricing_service
        from app.services.status_service import Delivery, delivery_code

        if not order.delivery_approved_at:
            return Decimal("0")
        if delivery_code(order) not in (Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED):
            return Decimal("0")
        return pricing_service.order_amount(order)

    @staticmethod
    def _order_money(db: Session, order: Order) -> tuple[Decimal, Decimal]:
        """(collected, deposited) for an order, from the collection transactions (legacy: order amount)."""
        from sqlalchemy import func

        from app.models import CollectionTransaction

        collected = db.query(func.coalesce(func.sum(CollectionTransaction.collected_amount), 0)).filter(
            CollectionTransaction.order_id == order.id
        ).scalar()
        deposited = db.query(func.coalesce(func.sum(CollectionTransaction.collected_amount), 0)).filter(
            CollectionTransaction.order_id == order.id,
            CollectionTransaction.deposit_id.isnot(None),
        ).scalar()
        collected = Decimal(str(collected or 0))
        if collected == 0 and order.collected_amount:
            collected = Decimal(str(order.collected_amount))  # recorded before transactions existed
        return collected, Decimal(str(deposited or 0))

    @staticmethod
    def create_from_assignment(
        db: Session,
        loading_number: str,
        user: Employee,
        depot_id: Optional[int] = None,
    ) -> ReconciliationRun:
        """Reconcile one loading: delivered value = cash collected + receivables the depot approved.

        Receivables (postponed / credit / partly paid memos whose collection the depot approved) go
        in the adjustment columns; anything else unpaid is a variance that must be resolved.
        """
        from app.core.depot_scope import order_visible_to
        from app.models import Depot
        from app.services.status_service import Collection, collection_code, collection_label, delivery_code

        orders = [
            o for o in db.query(Order).filter(Order.loading_number == loading_number).all()
            if order_visible_to(db, user, o)
        ]
        if not orders:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No orders for loading number")

        existing = db.query(ReconciliationRun).filter(
            ReconciliationRun.loading_number == loading_number,
            ReconciliationRun.status != ReconciliationStatusEnum.REJECTED,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Loading {loading_number} already has reconciliation {existing.reconciliation_no}",
            )
        not_approved = [o.memo_number or str(o.id) for o in orders if not o.delivery_approved_at
                        and delivery_code(o) != "CANCELLED"]
        if not_approved:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Approve the delivery first for memo(s): " + ", ".join(not_approved[:20]),
            )

        if depot_id is None:
            depot_code = next((o.depot_code for o in orders if o.depot_code), None)
            depot = db.query(Depot).filter(Depot.code == depot_code).first() if depot_code else None
            depot_id = depot.id if depot else user.depot_id

        total_delivered = Decimal("0")
        total_collected = Decimal("0")
        total_receivable = Decimal("0")
        total_deposited = Decimal("0")

        run = ReconciliationRun(
            reconciliation_no=ReconciliationService._generate_recon_no(db),
            depot_id=depot_id,
            loading_number=loading_number,
            delivery_man_id=orders[0].assigned_to,
            vehicle_id=orders[0].assigned_vehicle,
            status=ReconciliationStatusEnum.DRAFT,
            prepared_by=user.id,
        )
        db.add(run)
        db.flush()

        unexplained: List[str] = []
        for order in orders:
            delivered = ReconciliationService._order_delivered_value(order)
            collected, deposited = ReconciliationService._order_money(db, order)
            code = collection_code(order)
            receivable = Decimal("0")
            if order.collection_approved and code in (
                Collection.POSTPONED, Collection.CREDIT, Collection.PARTIALLY_COLLECTED,
            ):
                receivable = max(delivered - collected, Decimal("0"))
            line_variance = delivered - collected - receivable
            if abs(line_variance) > ReconciliationService.TOLERANCE:
                unexplained.append(order.memo_number or str(order.id))

            total_delivered += delivered
            total_collected += collected
            total_receivable += receivable
            total_deposited += deposited

            db.add(ReconciliationLine(
                reconciliation_run_id=run.id,
                order_id=order.id,
                invoice_no=order.memo_number,
                delivered_value=delivered,
                collected_value=collected,
                return_value=Decimal("0"),
                adjustment_value=receivable,
                variance_amount=line_variance,
                collection_status=collection_label(code),
                delivery_status=delivery_code(order),
            ))

        run.total_delivered_value = total_delivered
        run.total_collection_value = total_collected
        run.total_return_value = Decimal("0")
        run.total_adjustment_value = total_receivable
        variance = total_delivered - total_collected - total_receivable
        run.variance_amount = variance
        run.deposit_value = total_deposited
        run.cash_in_hand = total_collected - total_deposited

        if abs(variance) > ReconciliationService.TOLERANCE or unexplained:
            db.add(ReconciliationVariance(
                reconciliation_run_id=run.id,
                variance_type="BALANCE_MISMATCH",
                variance_amount=variance,
                reason=(
                    "Delivered value is not covered by collected cash and approved receivables"
                    + (f" (memos: {', '.join(unexplained[:20])})" if unexplained else "")
                ),
                resolution_status="OPEN",
            ))
            run.status = ReconciliationStatusEnum.PENDING_VERIFICATION

        AuditService.log_create(db, "reconciliation", str(run.id), {
            "loading_number": loading_number,
            "variance": float(variance),
        }, user)
        db.commit()
        db.refresh(run)
        return run

    @staticmethod
    def resolve_variance(db: Session, run: ReconciliationRun, variance_id: int, user: Employee, note: str) -> ReconciliationRun:
        variance = db.query(ReconciliationVariance).filter(
            ReconciliationVariance.id == variance_id,
            ReconciliationVariance.reconciliation_run_id == run.id,
        ).first()
        if not variance:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variance not found")
        if run.status in (ReconciliationStatusEnum.APPROVED, ReconciliationStatusEnum.CLOSED):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reconciliation is already approved")
        if not (note or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Explain how the variance was resolved")
        variance.resolution_status = "RESOLVED"
        variance.responsible_user_id = user.id
        variance.reason = f"{variance.reason or ''}\nResolved by {user.first_name}: {note.strip()}".strip()
        AuditService.log_action(
            db, entity_type="reconciliation", entity_id=str(run.id), action="RESOLVE_VARIANCE",
            user=user, new_value={"variance_id": variance_id, "note": note.strip()},
        )
        db.commit()
        db.refresh(run)
        return run

    @staticmethod
    def verify(db: Session, run: ReconciliationRun, user: Employee) -> ReconciliationRun:
        if run.status not in (
            ReconciliationStatusEnum.DRAFT,
            ReconciliationStatusEnum.PENDING_VERIFICATION,
            ReconciliationStatusEnum.REJECTED,
        ):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Reconciliation is {run.status.value}")
        run.status = ReconciliationStatusEnum.PENDING_APPROVAL
        run.checked_by = user.id
        AuditService.log_action(
            db, entity_type="reconciliation", entity_id=str(run.id), action="VERIFY", user=user,
        )
        db.commit()
        db.refresh(run)
        return run

    @staticmethod
    def approve(db: Session, run: ReconciliationRun, user: Employee) -> ReconciliationRun:
        if run.status != ReconciliationStatusEnum.PENDING_APPROVAL:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verify the reconciliation before approving it",
            )
        if abs(Decimal(str(run.variance_amount or 0))) > ReconciliationService.TOLERANCE:
            open_var = db.query(ReconciliationVariance).filter(
                ReconciliationVariance.reconciliation_run_id == run.id,
                ReconciliationVariance.resolution_status == "OPEN",
            ).count()
            if open_var > 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot approve reconciliation with unresolved variance",
                )
        run.status = ReconciliationStatusEnum.APPROVED
        run.approved_by = user.id
        run.approved_at = datetime.utcnow()
        AuditService.log_approval(db, "reconciliation", str(run.id), user)
        db.commit()
        db.refresh(run)
        return run

    @staticmethod
    def create_day_end(db: Session, depot_id: int, closing_date: date, user: Employee) -> DayEndClosing:
        pending = db.query(ReconciliationRun).filter(
            ReconciliationRun.depot_id == depot_id,
            ReconciliationRun.status.notin_([
                ReconciliationStatusEnum.APPROVED,
                ReconciliationStatusEnum.CLOSED,
            ]),
        ).count()
        if pending > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{pending} reconciliation(s) still pending for depot",
            )

        closing = DayEndClosing(
            depot_id=depot_id,
            closing_date=closing_date,
            status="DRAFT",
            closed_by=user.id,
        )
        db.add(closing)
        AuditService.log_create(db, "day_end_closing", str(closing.id), {
            "depot_id": depot_id, "date": str(closing_date),
        }, user)
        db.commit()
        db.refresh(closing)
        return closing
