"""Batch delivery outcomes, posting an approved delivery, and verified returns.

How stock moves (docs/STATUS_MODEL.md, Phase 3):
- At validation the order's batches are RESERVED (on hand unchanged, available -> reserved).
- At delivery approval (post_delivery) each allocation is split into what the customer kept and
  what came back on the van. The delivered part is issued (on hand and reserved drop, ledger out).
  The undelivered part stays reserved on a RETURN_PENDING allocation and a return request is opened.
- When the depot counts the goods back (verify_return) the received part goes back to available;
  anything missing is written off (on hand drops, booked as an adjustment out) and audited.
So batch on hand = available + reserved holds at every step, and nothing is counted twice.
"""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Depot, Employee, Order, ProductItemStock, ProductItemStockDetail
from app.models_platform import DeliveryAllocationOutcome, OrderBatchAllocation, ReturnVerification
from app.services import pricing_service as pricing
from app.services.audit_service import AuditService
from app.services.stock_movement_service import StockMovementService

CUSTODY_IN_DEPOT = "RESERVED_IN_DEPOT"
CUSTODY_DISPATCHED = "DISPATCHED"
CUSTODY_DELIVERED = "DELIVERED"
CUSTODY_RETURN_UNVERIFIED = "RETURN_UNVERIFIED"
CUSTODY_RETURN_VERIFIED = "RETURN_VERIFIED"

RETURN_REQUESTED = "REQUESTED"
RETURN_VERIFIED = "VERIFIED"

# order_batch_allocations.allocation_status
ALLOC_RESERVED = "RESERVED"
ALLOC_ISSUED = "ISSUED"
ALLOC_RETURN_PENDING = "RETURN_PENDING"   # came back undelivered; still reserved until verified
ALLOC_RETURNED = "RETURNED"


def _dec(value) -> Decimal:
    try:
        return Decimal(str(value if value is not None else 0))
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid quantity")


def _require_user(user: Employee) -> Employee:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    if not user.is_active or user.is_blocked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is not allowed to verify returns")
    return user


class DeliveryOutcomeService:
    """Record what happened to one reserved allocation. Stock posting stays in later steps."""

    @staticmethod
    def record_outcome(
        db: Session,
        *,
        allocation_id: int,
        delivered_quantity,
        undelivered_quantity,
        delivery_reference: str,
        custody_status: str,
        depot_id: int,
        product_id: int,
        batch_no: str,
        user: Employee,
    ) -> DeliveryAllocationOutcome:
        _require_user(user)
        reference = (delivery_reference or "").strip()
        if not reference:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid delivery reference")
        allocation = db.query(OrderBatchAllocation).filter(OrderBatchAllocation.id == allocation_id).first()
        if allocation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown allocation")
        detail = db.query(ProductItemStockDetail).filter(ProductItemStockDetail.id == allocation.stock_source_id).first()
        header = db.query(ProductItemStock).filter(ProductItemStock.id == detail.item_code).first() if detail else None
        depot = db.query(Depot).filter(Depot.id == header.depot_id).first() if header and header.depot_id else None
        if detail is None or (detail.batch_no or "").strip() != (allocation.batch_no or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid batch")
        if header is None or depot is None or header.product_id != allocation.product_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid depot")
        if depot_id != depot.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid depot")
        if product_id != allocation.product_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown product")
        if (batch_no or "").strip() != (allocation.batch_no or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid batch")

        delivered = _dec(delivered_quantity)
        undelivered = _dec(undelivered_quantity)
        reserved = _dec(allocation.allocated_qty)
        if delivered < 0 or undelivered < 0 or reserved <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid quantity")
        if delivered + undelivered != reserved:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Delivered and undelivered quantities must equal the allocation",
            )
        _require_custody(custody_status, delivered, undelivered, reserved)

        existing = db.query(DeliveryAllocationOutcome).filter(
            DeliveryAllocationOutcome.allocation_id == allocation.id
        ).first()
        if existing is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate delivery outcome")

        outcome = DeliveryAllocationOutcome(
            order_id=allocation.order_id,
            order_item_id=allocation.order_item_id,
            allocation_id=allocation.id,
            product_id=allocation.product_id,
            depot_id=depot.id,
            batch_no=(allocation.batch_no or "").strip(),
            reserved_quantity=reserved,
            delivered_quantity=delivered,
            undelivered_quantity=undelivered,
            delivery_reference=reference,
            custody_status=custody_status,
            created_by=user.id,
        )
        db.add(outcome)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate delivery outcome")
        return outcome

    @staticmethod
    def request_return(
        db: Session,
        *,
        outcome_id: int,
        expected_return_quantity,
        received_quantity,
        user: Employee,
        remarks: str | None = None,
    ) -> ReturnVerification:
        """Record a return request. This does not verify it and does not change stock."""
        _require_user(user)
        outcome = db.query(DeliveryAllocationOutcome).filter(DeliveryAllocationOutcome.id == outcome_id).first()
        if outcome is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown delivery outcome")
        if outcome.custody_status == CUSTODY_IN_DEPOT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Stock never left the depot. Do not create a physical return",
            )
        if outcome.custody_status not in {CUSTODY_DISPATCHED, CUSTODY_RETURN_UNVERIFIED}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid custody status")

        expected = _dec(expected_return_quantity)
        received = _dec(received_quantity)
        if expected <= 0 or received <= 0 or received > expected:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid quantity")
        open_request = db.query(ReturnVerification).filter(
            ReturnVerification.allocation_id == outcome.allocation_id,
            ReturnVerification.status == RETURN_REQUESTED,
        ).first()
        if open_request is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate return verification")
        if expected > _outstanding(db, outcome):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Return quantity exceeds the outstanding quantity")

        verification = ReturnVerification(
            verification_number=_next_verification_number(db, outcome.allocation_id),
            outcome_id=outcome.id,
            order_id=outcome.order_id,
            allocation_id=outcome.allocation_id,
            product_id=outcome.product_id,
            depot_id=outcome.depot_id,
            batch_no=outcome.batch_no,
            expected_return_quantity=expected,
            received_quantity=received,
            status=RETURN_REQUESTED,
            remarks=(remarks or "").strip() or None,
            created_by=user.id,
        )
        outcome.custody_status = CUSTODY_RETURN_UNVERIFIED
        db.add(verification)
        db.flush()
        return verification

    @staticmethod
    def verify_return(
        db: Session,
        *,
        verification_id: int,
        user: Employee,
        received_quantity=None,
        remarks: str | None = None,
    ) -> ReturnVerification:
        """The depot counts the returned goods back in.

        The received quantity goes from reserved back to available. Anything expected but not
        received is written off (on hand drops, ledger out, audited). A request is verified once.
        """
        _require_user(user)
        verification = (
            db.query(ReturnVerification)
            .filter(ReturnVerification.id == verification_id)
            .with_for_update()
            .first()
        )
        if verification is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown return verification")
        if verification.status == RETURN_VERIFIED:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate return verification")
        if verification.status != RETURN_REQUESTED:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid custody status")
        expected = _dec(verification.expected_return_quantity)
        received = _dec(verification.received_quantity if received_quantity is None else received_quantity)
        if received < 0 or received > expected:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Received quantity must be between 0 and {expected}",
            )
        outcome = db.query(DeliveryAllocationOutcome).filter(DeliveryAllocationOutcome.id == verification.outcome_id).one()
        held = _held_allocation(db, outcome)
        if held is None or _dec(held.allocated_qty) < expected:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No stock is held for this return")

        if received > 0:
            StockMovementService.release_reserved(db, stock_source_id=held.stock_source_id, quantity=received)
        shortfall = expected - received
        if shortfall > 0:
            StockMovementService.issue_reserved_quantity(
                db, stock_source_id=held.stock_source_id, quantity=shortfall, loss=True,
            )
            AuditService.log_action(
                db, entity_type="return_verification", entity_id=str(verification.id), action="RETURN_SHORTFALL",
                user=user,
                new_value={"order_id": verification.order_id, "batch_no": verification.batch_no,
                           "expected": str(expected), "received": str(received), "written_off": str(shortfall)},
            )
        left = _dec(held.allocated_qty) - expected
        if left == 0:
            held.allocation_status = ALLOC_RETURNED
            held.allocated_qty = _dec(outcome.undelivered_quantity)  # keep the full returned quantity for history
        else:
            held.allocated_qty = left

        verification.received_quantity = received
        verification.status = RETURN_VERIFIED
        verification.verified_by = user.id
        verification.verified_at = datetime.utcnow()
        note = (remarks or "").strip()
        if note:
            verification.remarks = f"{verification.remarks}; {note}" if verification.remarks else note
        db.flush()
        if _verified_total(db, outcome.allocation_id) == _dec(outcome.undelivered_quantity):
            outcome.custody_status = CUSTODY_RETURN_VERIFIED
        else:
            outcome.custody_status = CUSTODY_RETURN_UNVERIFIED
        db.flush()
        return verification


def _require_custody(custody_status: str, delivered: Decimal, undelivered: Decimal, reserved: Decimal) -> None:
    if delivered == reserved and undelivered == 0:
        if custody_status != CUSTODY_DELIVERED:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid custody status")
        return
    if delivered == 0 and undelivered == reserved:
        if custody_status not in {CUSTODY_IN_DEPOT, CUSTODY_DISPATCHED}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid custody status")
        return
    if delivered > 0 and undelivered > 0 and custody_status == CUSTODY_DISPATCHED:
        return
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid custody status")


def _outstanding(db: Session, outcome: DeliveryAllocationOutcome) -> Decimal:
    used = (
        db.query(ReturnVerification)
        .filter(
            ReturnVerification.allocation_id == outcome.allocation_id,
            ReturnVerification.status.in_([RETURN_REQUESTED, RETURN_VERIFIED]),
        )
        .all()
    )
    consumed = sum((_dec(row.expected_return_quantity) for row in used), Decimal("0"))
    return _dec(outcome.undelivered_quantity) - consumed


def _verified_total(db: Session, allocation_id: int) -> Decimal:
    rows = db.query(ReturnVerification).filter(
        ReturnVerification.allocation_id == allocation_id,
        ReturnVerification.status == RETURN_VERIFIED,
    ).all()
    return sum((_dec(row.expected_return_quantity) for row in rows), Decimal("0"))


def _held_allocation(db: Session, outcome: DeliveryAllocationOutcome):
    """The RETURN_PENDING allocation that holds this outcome's undelivered stock."""
    source = db.query(OrderBatchAllocation).filter(OrderBatchAllocation.id == outcome.allocation_id).first()
    if source is None:
        return None
    return (
        db.query(OrderBatchAllocation)
        .filter(
            OrderBatchAllocation.order_id == outcome.order_id,
            OrderBatchAllocation.order_item_id == outcome.order_item_id,
            OrderBatchAllocation.stock_source_id == source.stock_source_id,
            OrderBatchAllocation.allocation_status == ALLOC_RETURN_PENDING,
        )
        .order_by(OrderBatchAllocation.id)
        .with_for_update()
        .first()
    )


def _batch_depot_id(db: Session, allocation: OrderBatchAllocation) -> int:
    detail = db.query(ProductItemStockDetail).filter(ProductItemStockDetail.id == allocation.stock_source_id).first()
    header = db.query(ProductItemStock).filter(ProductItemStock.id == detail.item_code).first() if detail else None
    if header is None or header.depot_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid depot")
    return header.depot_id


def post_delivery(
    db: Session,
    *,
    order: Order,
    delivered_by_item: dict,
    user: Employee,
    reference: str,
) -> dict:
    """Post the approved outcome of one memo: issue what was delivered, hold what came back.

    ``delivered_by_item`` maps every billable order item id to the quantity handed over
    (paid + free goods). Within an item the earliest-expiry batch is delivered first (FEFO).
    Returns {"delivered": qty, "returning": qty, "verifications": [ReturnVerification]}.
    Callers check the status transition first and own the transaction.
    """
    items = {item.id: item for item in pricing.billable_items(order.items)}
    allocations = (
        db.query(OrderBatchAllocation)
        .filter(
            OrderBatchAllocation.order_id == order.id,
            OrderBatchAllocation.allocation_status == ALLOC_RESERVED,
        )
        .order_by(OrderBatchAllocation.id)
        .with_for_update()
        .all()
    )
    by_item: dict[int, list] = defaultdict(list)
    for alloc in allocations:
        if alloc.order_item_id not in items:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid allocation status")
        by_item[alloc.order_item_id].append(alloc)

    delivered_total = Decimal("0")
    returning_total = Decimal("0")
    verifications = []
    for item_id, item in items.items():
        if item_id not in delivered_by_item:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Delivered quantity missing for an item")
        delivered = _dec(delivered_by_item[item_id])
        ordered = pricing.total_quantity_of(item)
        if delivered < 0 or delivered > ordered:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Delivered quantity for {item.product_code} must be between 0 and {ordered}",
            )
        rows = sorted(by_item.get(item_id, []), key=lambda a: (a.expiry_date or date.max, a.id))
        if sum((_dec(a.allocated_qty) for a in rows), Decimal("0")) != ordered:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing allocation")

        remaining = delivered
        for alloc in rows:
            qty = _dec(alloc.allocated_qty)
            kept = min(remaining, qty)
            back = qty - kept
            remaining -= kept
            outcome = DeliveryOutcomeService.record_outcome(
                db,
                allocation_id=alloc.id,
                delivered_quantity=kept,
                undelivered_quantity=back,
                delivery_reference=reference,
                custody_status=CUSTODY_DELIVERED if back == 0 else CUSTODY_DISPATCHED,
                depot_id=_batch_depot_id(db, alloc),
                product_id=alloc.product_id,
                batch_no=alloc.batch_no,
                user=user,
            )
            if kept > 0:
                StockMovementService.issue_reserved_quantity(db, stock_source_id=alloc.stock_source_id, quantity=kept)
            if back == 0:
                alloc.allocation_status = ALLOC_ISSUED
                continue
            if kept > 0:
                # Split: the delivered part is issued, the rest stays held until the return is verified.
                alloc.allocated_qty = kept
                alloc.allocation_status = ALLOC_ISSUED
                db.add(OrderBatchAllocation(
                    validation_run_id=alloc.validation_run_id,
                    order_id=alloc.order_id,
                    order_item_id=alloc.order_item_id,
                    product_id=alloc.product_id,
                    batch_no=alloc.batch_no,
                    expiry_date=alloc.expiry_date,
                    allocated_qty=back,
                    stock_source_id=alloc.stock_source_id,
                    allocation_status=ALLOC_RETURN_PENDING,
                ))
            else:
                alloc.allocation_status = ALLOC_RETURN_PENDING
            db.flush()
            verifications.append(DeliveryOutcomeService.request_return(
                db,
                outcome_id=outcome.id,
                expected_return_quantity=back,
                received_quantity=back,
                user=user,
                remarks=f"Not delivered on loading {reference}",
            ))
            returning_total += back
        item.delivered_quantity = delivered
        delivered_total += delivered
    db.flush()
    return {"delivered": delivered_total, "returning": returning_total, "verifications": verifications}


def _next_verification_number(db: Session, allocation_id: int) -> str:
    count = db.query(ReturnVerification).filter(ReturnVerification.allocation_id == allocation_id).count()
    return f"RV-{allocation_id}-{count + 1:04d}"
