"""Order validation rules engine with FEFO, credit, stock, and promotion checks.

Outcomes (docs/STATUS_MODEL.md):
- VALIDATED: every rule passed. Stock is reserved batch by batch (FEFO), the memo number is
  issued and the order moves to VALIDATED.
- PENDING_APPROVAL: only approvable rules tripped (credit limit, credit day, high value).
  Batches are allocated but not reserved until a manager approves the exception.
- FAILED: a hard rule tripped (no depot, short stock, missing/inactive customer or product).
  Nothing is reserved and the order goes back to "created" until it is fixed.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import asc, or_
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.core.config import get_settings
from app.models import (
    Customer,
    Depot,
    Order,
    OrderItem,
    OrderStatusEnum,
    Product,
    ProductItemStock,
    ProductItemStockDetail,
)
from app.models_platform import (
    OrderBatchAllocation,
    OrderValidationMessage,
    OrderValidationRun,
    RiskLevelEnum,
    ValidationRuleConfig,
    ValidationStatusEnum,
)
from app.services import numbering_service
from app.services import pricing_service as pricing
from app.services import receivable_service
from app.services.audit_service import AuditService
from app.services.promotion_service import PromotionService
from app.services.status_service import (
    StatusTransitionService,
    delivery_code,
)
from app.services.stock_reservation_service import StockReservationService


DEFAULT_RULES = [
    ("CUSTOMER_ACTIVE", "Customer must be active", "ERROR", True),
    ("PRODUCT_ACTIVE", "Product must be active", "ERROR", True),
    ("CREDIT_LIMIT", "Credit limit check", "ERROR", True),
    ("CREDIT_PERIOD", "Credit period / day-of-month rule", "ERROR", True),
    ("STOCK_AVAILABLE", "Sellable stock availability", "ERROR", True),
    ("FEFO_ALLOCATION", "FEFO batch allocation", "ERROR", True),
    ("PRICE_AVAILABLE", "Price must exist", "ERROR", True),
    ("DISCOUNT_VALID", "Discount within limits", "WARNING", False),
    ("PROMOTION_APPLY", "Promotion scheme application", "WARNING", False),
    ("HIGH_VALUE", "High value order flag", "WARNING", False),
    ("OVERDUE_CUSTOMER", "Overdue customer flag", "ERROR", True),
]

SELLABLE_STATUSES = ("Unrestricted", "Sellable")


class OrderValidationService:
    HIGH_VALUE_THRESHOLD = Decimal("500000")

    @staticmethod
    def ensure_default_rules(db: Session) -> None:
        added = False
        for code, name, severity, enabled in DEFAULT_RULES:
            existing = db.query(ValidationRuleConfig).filter(ValidationRuleConfig.rule_code == code).first()
            if not existing:
                db.add(ValidationRuleConfig(
                    rule_code=code, rule_name=name, severity=severity, enabled=enabled,
                    config_json={"credit_order_days": list(range(1, 8))},
                ))
                added = True
        if added:
            db.flush()

    @staticmethod
    def _order_total(order: Order, items: List[OrderItem]) -> Decimal:
        return pricing.items_amount(items)

    @staticmethod
    def _get_customer(db: Session, order: Order) -> Optional[Customer]:
        if order.customer_code:
            return db.query(Customer).filter(Customer.code == order.customer_code).first()
        return db.query(Customer).filter(Customer.code == order.customer_id).first()

    @staticmethod
    def _open_memos(db: Session, customer: Customer, exclude_order_id: Optional[int] = None) -> list[dict]:
        """The customer's unpaid approved deliveries, as on Billing -> Receivables (credit notes count)."""
        query = receivable_service.open_memo_query(db).filter(
            or_(Order.customer_code == customer.code, Order.customer_id == customer.code),
        )
        if exclude_order_id:
            query = query.filter(Order.id != exclude_order_id)
        return receivable_service.memo_rows(db, query.all())

    @staticmethod
    def _resolve_depot_id(db: Session, order: Order) -> Optional[int]:
        if not order.depot_code:
            return None
        depot = db.query(Depot).filter(Depot.code == order.depot_code).first()
        return depot.id if depot else None

    @staticmethod
    def _shelf_life_cutoff(order: Order, items: List[OrderItem]) -> date:
        """Batches expiring on or before this date are not sellable for this order."""
        reference = business_today()
        for item in items:
            if item.delivery_date and item.delivery_date > reference:
                reference = item.delivery_date
        return reference + timedelta(days=get_settings().min_shelf_life_days)

    @staticmethod
    def _allocate_fefo(
        db: Session,
        product: Product,
        required_qty: Decimal,
        depot_id: int,
        *,
        batch_no: Optional[str] = None,
        cutoff: Optional[date] = None,
    ) -> Tuple[List[dict], Decimal]:
        """Allocate sellable, unexpired batches in one depot, earliest expiry first.

        When the order line names a batch, only that batch is used.
        Returns (allocations, shortfall); quantities are Decimal.
        """
        required = pricing.to_decimal(required_qty)
        allocations: List[dict] = []
        if required <= 0:
            return allocations, Decimal("0")

        header_ids = [
            h.id for h in db.query(ProductItemStock.id).filter(
                ProductItemStock.product_id == product.id,
                ProductItemStock.depot_id == depot_id,
            ).all()
        ]
        if not header_ids:
            return allocations, required

        query = (
            db.query(ProductItemStockDetail)
            .filter(
                ProductItemStockDetail.item_code.in_(header_ids),
                ProductItemStockDetail.available_quantity > 0,
                or_(
                    ProductItemStockDetail.status.in_(SELLABLE_STATUSES),
                    ProductItemStockDetail.status.is_(None),
                ),
            )
        )
        if cutoff is not None:
            query = query.filter(
                or_(ProductItemStockDetail.expiry_date.is_(None), ProductItemStockDetail.expiry_date > cutoff)
            )
        if batch_no and batch_no.strip():
            query = query.filter(ProductItemStockDetail.batch_no == batch_no.strip())
        details = query.order_by(
            asc(ProductItemStockDetail.expiry_date).nullslast(),
            asc(ProductItemStockDetail.batch_no),
            asc(ProductItemStockDetail.id),
        ).all()

        remaining = required
        for detail in details:
            if remaining <= 0:
                break
            available = pricing.to_decimal(detail.available_quantity)
            if available <= 0:
                continue
            allocated = min(available, remaining)
            allocations.append({
                "product_id": product.id,
                "batch_no": detail.batch_no,
                "expiry_date": detail.expiry_date,
                "allocated_qty": allocated,
                "stock_source_id": detail.id,
            })
            remaining -= allocated
        return allocations, max(remaining, Decimal("0"))

    @staticmethod
    def _batch_unusable_reason(
        db: Session, product: Product, depot_id: int, batch_no: str, cutoff: date
    ) -> Optional[str]:
        """Explain why a chosen batch gave nothing (for a clearer validation message)."""
        detail = (
            db.query(ProductItemStockDetail)
            .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
            .filter(
                ProductItemStock.product_id == product.id,
                ProductItemStock.depot_id == depot_id,
                ProductItemStockDetail.batch_no == batch_no.strip(),
            )
            .first()
        )
        if not detail:
            return f"Batch {batch_no} of {product.name} is not stocked in this depot"
        if detail.expiry_date and detail.expiry_date <= cutoff:
            return f"Batch {batch_no} of {product.name} expires on {detail.expiry_date} and cannot be sold"
        if detail.status and detail.status not in SELLABLE_STATUSES:
            return f"Batch {batch_no} of {product.name} is {detail.status} (not sellable)"
        return None

    @staticmethod
    def _issue_memo_number(db: Session, order: Order) -> None:
        if not order.memo_number:
            order.memo_number = numbering_service.next_memo_number(db)

    @staticmethod
    def validate_order(
        db: Session,
        order: Order,
        user,
        *,
        auto_approve_low_risk: bool = True,
    ) -> OrderValidationRun:
        # Only orders that are not yet printed/assigned can be (re)validated.
        StatusTransitionService.ensure_allowed(order, "VALIDATE")
        OrderValidationService.ensure_default_rules(db)

        # Re-validation must never double-reserve: release whatever this order holds first.
        StockReservationService.release_for_order(db, order.id, user)

        # Supersede previous current run
        db.query(OrderValidationRun).filter(
            OrderValidationRun.order_id == order.id,
            OrderValidationRun.is_current == True,
        ).update({"is_current": False})

        selected_items = [i for i in order.items if i.selected]
        if not selected_items:
            run = OrderValidationRun(
                order_id=order.id,
                validation_status=ValidationStatusEnum.FAILED,
                risk_level=RiskLevelEnum.HIGH,
                requires_approval=False,
                is_current=True,
            )
            db.add(run)
            db.flush()
            db.add(OrderValidationMessage(
                validation_run_id=run.id, order_id=order.id,
                severity="ERROR", rule_code="ITEMS_SELECTED", message="No items selected",
                blocking=True,
            ))
            OrderValidationService._apply_failure(db, order, user, requires_approval=False)
            db.commit()
            db.refresh(run)
            return run

        rules = {r.rule_code: r for r in db.query(ValidationRuleConfig).filter(ValidationRuleConfig.enabled == True).all()}
        messages: List[OrderValidationMessage] = []
        batch_rows: List[dict] = []
        hard_block = False          # cannot be approved away (stock, master data, depot)
        requires_approval = False   # a manager may approve (credit, high value)
        risk = RiskLevelEnum.LOW
        short_stock_total = Decimal("0")
        order_total = OrderValidationService._order_total(order, selected_items)
        customer = OrderValidationService._get_customer(db, order)
        order_type = (order.order_type or "COD").upper()
        today = business_today()

        def add(severity, rule_code, message, blocking, item_id=None):
            messages.append(OrderValidationMessage(
                order_id=order.id, order_item_id=item_id, severity=severity,
                rule_code=rule_code, message=message, blocking=blocking,
            ))

        # Customer active
        if rules.get("CUSTOMER_ACTIVE") and customer and not customer.is_active:
            add("ERROR", "CUSTOMER_ACTIVE", f"Customer {customer.name} is inactive", True)
            hard_block = True

        if rules.get("CUSTOMER_ACTIVE") and not customer:
            add("ERROR", "CUSTOMER_ACTIVE", "Customer not found in master", True)
            hard_block = True

        outstanding = Decimal("0")
        credit_limit = Decimal("0")
        open_memos: list[dict] = []
        if customer:
            credit_limit = pricing.to_decimal(customer.credit_limit)
            open_memos = OrderValidationService._open_memos(db, customer, exclude_order_id=order.id)
            outstanding = pricing.money(sum((r["outstanding"] for r in open_memos), Decimal("0")))

        exposure = outstanding + order_total

        # BR-CREDIT, for every order (the order screen does not set a credit/cash type, and a cash
        # memo can still end on credit at the door). A manager may approve the exception.
        if customer and rules.get("CREDIT_LIMIT") and credit_limit > 0 and exposure > credit_limit:
            add("ERROR", "CREDIT_LIMIT",
                f"Outstanding {outstanding} + this order {pricing.money(order_total)} = {pricing.money(exposure)}, "
                f"over the credit limit {pricing.money(credit_limit)}", True)
            requires_approval = True
            risk = RiskLevelEnum.HIGH

        overdue = [r for r in open_memos if r["overdue_days"] > 0]
        if customer and rules.get("OVERDUE_CUSTOMER") and overdue:
            oldest = max(overdue, key=lambda r: r["overdue_days"])
            add("ERROR", "OVERDUE_CUSTOMER",
                f"{len(overdue)} unpaid memo(s) past the payment days; oldest {oldest['memo_number']} "
                f"is {oldest['overdue_days']} day(s) overdue", True)
            requires_approval = True
            risk = RiskLevelEnum.HIGH

        # Credit-type orders only
        if order_type in ("CREDIT", "INVOICE") and customer:
            if rules.get("CREDIT_PERIOD"):
                credit_days = rules["CREDIT_PERIOD"].config_json or {}
                allowed_days = credit_days.get("credit_order_days", list(range(1, 8)))
                if order_type == "CREDIT" and today.day not in allowed_days:
                    add("ERROR", "CREDIT_PERIOD",
                        f"Credit orders only allowed on days {allowed_days} unless approved", True)
                    requires_approval = True
                    risk = RiskLevelEnum.HIGH

        if order_total >= OrderValidationService.HIGH_VALUE_THRESHOLD:
            add("WARNING", "HIGH_VALUE", f"High value order: {order_total}", False)
            if risk == RiskLevelEnum.LOW:
                risk = RiskLevelEnum.MEDIUM
            requires_approval = True

        depot_id = OrderValidationService._resolve_depot_id(db, order)
        if depot_id is None:
            add("ERROR", "STOCK_AVAILABLE",
                "Order has no valid depot; stock cannot be allocated. Set the order's depot and validate again.", True)
            hard_block = True

        cutoff = OrderValidationService._shelf_life_cutoff(order, selected_items)

        # Per-item stock + FEFO
        for item in selected_items:
            product = db.query(Product).filter(
                # Order lines carry the code shown on the order screen (the legacy/client code).
                (Product.code == item.product_code) | (Product.old_code == item.product_code)
                | (Product.sku == item.product_code)
            ).first()
            if not product:
                add("ERROR", "PRODUCT_ACTIVE", f"Product {item.product_code} not found", True, item.id)
                hard_block = True
                continue

            if rules.get("PRODUCT_ACTIVE") and not product.is_active:
                add("ERROR", "PRODUCT_ACTIVE", f"Product {product.name} inactive", True, item.id)
                hard_block = True

            if pricing.unit_price_of(item) <= 0 and pricing.paid_quantity_of(item) > 0 and rules.get("PRICE_AVAILABLE"):
                add("ERROR", "PRICE_AVAILABLE", f"No price for {product.name}", True, item.id)
                hard_block = True

            if depot_id is None:
                continue

            # Free goods leave the depot too, so stock covers paid + free quantity.
            qty = pricing.total_quantity_of(item)
            allocations, shortfall = OrderValidationService._allocate_fefo(
                db, product, qty, depot_id, batch_no=item.batch_number, cutoff=cutoff,
            )
            if shortfall > 0:
                short_stock_total += shortfall * pricing.net_unit_price(item)
                reason = None
                if item.batch_number and not allocations:
                    reason = OrderValidationService._batch_unusable_reason(
                        db, product, depot_id, item.batch_number, cutoff,
                    )
                if not reason:
                    where = f" in batch {item.batch_number}" if item.batch_number else ""
                    reason = f"Short stock {shortfall} for {product.name}{where} (need {qty})"
                add("ERROR", "STOCK_AVAILABLE", reason, True, item.id)
                hard_block = True

            for alloc in allocations:
                batch_rows.append({**alloc, "order_item_id": item.id})

            if item.discount_percent and pricing.discount_of(item) > Decimal("50"):
                add("WARNING", "DISCOUNT_VALID", "Discount exceeds 50%", False, item.id)

        # Promotions
        promo_msgs = PromotionService.simulate_for_order(db, order, selected_items, customer)
        for pm in promo_msgs:
            add(pm.get("severity", "INFO"), "PROMOTION_APPLY", pm.get("message", ""), False)

        # Determine status
        if hard_block:
            val_status = ValidationStatusEnum.FAILED
        elif requires_approval:
            val_status = ValidationStatusEnum.PENDING_APPROVAL
        else:
            val_status = ValidationStatusEnum.VALIDATED

        run = OrderValidationRun(
            order_id=order.id,
            validation_status=val_status,
            risk_level=risk,
            total_requested_value=order_total,
            total_validated_value=order_total if val_status == ValidationStatusEnum.VALIDATED else Decimal("0"),
            total_short_stock_value=pricing.money(short_stock_total),
            credit_limit=credit_limit,
            outstanding_amount=outstanding,
            credit_exposure_after_order=exposure,
            requires_approval=requires_approval and not hard_block,
            approval_reason="; ".join(m.message for m in messages if m.blocking) or None,
            validated_by=user.id if val_status == ValidationStatusEnum.VALIDATED else None,
            validated_at=datetime.utcnow() if val_status == ValidationStatusEnum.VALIDATED else None,
            is_current=True,
        )
        db.add(run)
        db.flush()

        for m in messages:
            m.validation_run_id = run.id
            db.add(m)

        created_allocations: List[OrderBatchAllocation] = []
        if not hard_block:
            for alloc in batch_rows:
                row = OrderBatchAllocation(
                    validation_run_id=run.id,
                    order_id=order.id,
                    order_item_id=alloc["order_item_id"],
                    product_id=alloc["product_id"],
                    batch_no=alloc["batch_no"],
                    expiry_date=alloc["expiry_date"],
                    allocated_qty=alloc["allocated_qty"],
                    stock_source_id=alloc["stock_source_id"],
                )
                db.add(row)
                created_allocations.append(row)
        db.flush()

        if val_status == ValidationStatusEnum.VALIDATED:
            if created_allocations:
                StockReservationService.reserve_allocations(db, order.id, created_allocations, user)
            all_selected = all(i.selected for i in order.items)
            order.validation_status = val_status.value
            order.risk_level = risk.value
            order.requires_approval = False
            order.status = OrderStatusEnum.APPROVED if all_selected else OrderStatusEnum.PARTIALLY_APPROVED
            StatusTransitionService.transition(db, order, "VALIDATE", user, force=True)
            OrderValidationService._issue_memo_number(db, order)
        elif val_status == ValidationStatusEnum.PENDING_APPROVAL:
            order.validation_status = val_status.value
            order.risk_level = risk.value
            order.requires_approval = True
            StatusTransitionService.transition(
                db, order, "VALIDATE_WITH_EXCEPTION", user, force=True,
                reason=run.approval_reason,
            )
        else:
            order.risk_level = risk.value
            OrderValidationService._apply_failure(db, order, user, requires_approval=False)

        AuditService.log_action(
            db, entity_type="order", entity_id=str(order.id), action="VALIDATE",
            user=user, new_value={
                "validation_status": val_status.value,
                "risk_level": risk.value,
                "messages": [m.message for m in messages],
            },
        )
        db.commit()
        db.refresh(run)
        return run

    @staticmethod
    def _apply_failure(db: Session, order: Order, user, *, requires_approval: bool) -> None:
        order.validation_status = ValidationStatusEnum.FAILED.value
        order.requires_approval = requires_approval
        if order.status in (OrderStatusEnum.APPROVED, OrderStatusEnum.PARTIALLY_APPROVED):
            order.status = OrderStatusEnum.SUBMITTED
        if StatusTransitionService.next_status(order, "VALIDATION_FAILED") not in (None, delivery_code(order)):
            StatusTransitionService.transition(db, order, "VALIDATION_FAILED", user, force=True)
        order.validated = False

    @staticmethod
    def approve_exception(db: Session, order: Order, user, reason: str) -> OrderValidationRun:
        from fastapi import HTTPException, status

        run = (
            db.query(OrderValidationRun)
            .filter(OrderValidationRun.order_id == order.id, OrderValidationRun.is_current == True)
            .first()
        )
        if not run:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Validate the order first")
        if run.validation_status not in (ValidationStatusEnum.PENDING_APPROVAL, ValidationStatusEnum.PENDING):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Only orders waiting for exception approval can be approved (current result: {run.validation_status.value})",
            )
        StatusTransitionService.ensure_allowed(order, "APPROVE_EXCEPTION")

        allocations = (
            db.query(OrderBatchAllocation)
            .filter(OrderBatchAllocation.validation_run_id == run.id)
            .all()
        )
        if allocations:
            # Raises 400 if the stock was taken since validation; the order must then be re-validated.
            StockReservationService.reserve_allocations(db, order.id, allocations, user)

        run.validation_status = ValidationStatusEnum.VALIDATED
        run.validated_by = user.id
        run.validated_at = datetime.utcnow()
        run.requires_approval = False
        run.total_validated_value = run.total_requested_value
        order.validation_status = ValidationStatusEnum.VALIDATED.value
        order.requires_approval = False
        order.status = (
            OrderStatusEnum.APPROVED if all(i.selected for i in order.items) else OrderStatusEnum.PARTIALLY_APPROVED
        )
        StatusTransitionService.transition(db, order, "APPROVE_EXCEPTION", user, force=True, reason=reason)
        OrderValidationService._issue_memo_number(db, order)

        AuditService.log_approval(db, "order", str(order.id), user, reason=reason, remarks="Exception approval")
        db.commit()
        db.refresh(run)
        return run
