"""Sample/gift and export deliveries: stock that leaves a depot without a sale.

No order, no customer due, no cash. Approval issues the stock batch-wise through
StockMovementService (on hand down, header ``issue`` up, ledger out). A line without a batch is
filled earliest-expiry first from sellable, unexpired batches of the document's depot (it may be
split across batches). Callers own the transaction.
"""
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.core.config import get_settings
from app.core.depot_scope import is_admin
from app.models import Depot, Employee, Product, StockOutDelivery, StockOutDeliveryItem
from app.schemas import StockOutCreate
from app.services import numbering_service as numbering
from app.services import pricing_service as pricing
from app.services.audit_service import AuditService
from app.services.order_validation_service import OrderValidationService
from app.services.stock_movement_service import StockMovementService

SAMPLE_GIFT = "SAMPLE_GIFT"
EXPORT = "EXPORT"
TYPES = (SAMPLE_GIFT, EXPORT)

PENDING = "Pending"
DELIVERED = "Delivered"
CANCELLED = "Cancelled"
# Status after approval (stock has left the depot).
ISSUED_STATUS = {SAMPLE_GIFT: "Dispatched", EXPORT: "Shipped"}


def _error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def normalize_type(value: Optional[str]) -> str:
    code = (value or "").strip().upper().replace("-", "_")
    if code not in TYPES:
        raise _error(status.HTTP_400_BAD_REQUEST, "delivery_type must be SAMPLE_GIFT or EXPORT")
    return code


def _clean(value: Optional[str]) -> Optional[str]:
    text = (value or "").strip()
    return text or None


def resolve_depot(db: Session, user: Employee, requested_id: Optional[int]) -> Depot:
    """The user's own depot; admins (and users without a depot) choose one."""
    own = db.query(Depot).filter(Depot.id == user.depot_id).first() if user.depot_id else None
    if own and not is_admin(user):
        if requested_id and int(requested_id) != own.id:
            raise _error(status.HTTP_403_FORBIDDEN, f"You can only send stock from your depot ({own.name})")
        return own
    if requested_id:
        depot = db.query(Depot).filter(Depot.id == requested_id).first()
        if not depot:
            raise _error(status.HTTP_400_BAD_REQUEST, "Depot not found")
        return depot
    if own:
        return own
    raise _error(status.HTTP_400_BAD_REQUEST, "Select the depot the stock leaves from")


def create(db: Session, payload: StockOutCreate, user: Employee) -> StockOutDelivery:
    delivery_type = normalize_type(payload.delivery_type)
    if not payload.items:
        raise _error(status.HTTP_400_BAD_REQUEST, "Add at least one item")
    if delivery_type == SAMPLE_GIFT and not _clean(payload.recipient_name):
        raise _error(status.HTTP_400_BAD_REQUEST, "Recipient name is required")
    if delivery_type == EXPORT and not (
        _clean(payload.destination_country) and _clean(payload.port_of_loading) and _clean(payload.port_of_discharge)
    ):
        raise _error(status.HTTP_400_BAD_REQUEST, "Destination country, port of loading and port of discharge are required")
    depot = resolve_depot(db, user, payload.depot_id)

    product_ids = {item.product_id for item in payload.items}
    found = {p.id for p in db.query(Product.id).filter(Product.id.in_(product_ids)).all()}
    missing = sorted(product_ids - found)
    if missing:
        raise _error(status.HTTP_400_BAD_REQUEST, f"Product not found: {', '.join(map(str, missing))}")

    fields = {
        name: _clean(getattr(payload, name))
        for name in (
            "recipient_name", "recipient_type", "recipient_address", "recipient_phone", "recipient_email",
            "gift_type", "occasion", "destination_country", "port_of_loading", "port_of_discharge",
            "shipping_line", "container_number", "bl_number", "invoice_number", "lc_number",
            "incoterms", "payment_terms", "remarks",
        )
    }
    doc = StockOutDelivery(
        delivery_type=delivery_type,
        delivery_number=numbering.next_stock_out_number(db, delivery_type),
        delivery_date=payload.delivery_date,
        depot_id=depot.id,
        status=PENDING,
        created_by=user.id,
        **fields,
    )
    for line in payload.items:
        doc.items.append(StockOutDeliveryItem(
            product_id=line.product_id,
            batch_number=_clean(line.batch_number),
            quantity=pricing.to_decimal(line.quantity),
            unit_price=pricing.to_decimal(line.unit_price or 0),
            gift_type=_clean(line.gift_type),
            hsn_code=_clean(line.hsn_code),
        ))
    db.add(doc)
    db.flush()
    AuditService.log_create(
        db, "stock_out_delivery", str(doc.id),
        {"delivery_number": doc.delivery_number, "type": delivery_type, "depot_id": depot.id, "lines": len(doc.items)},
        user,
    )
    return doc


def _require_status(doc: StockOutDelivery, allowed: str, action: str) -> None:
    if doc.status != allowed:
        raise _error(status.HTTP_400_BAD_REQUEST, f"Cannot {action} a {doc.status} delivery (only {allowed})")


def approve(db: Session, doc: StockOutDelivery, user: Employee) -> StockOutDelivery:
    """Issue every line's stock from the document's depot. All or nothing (the caller commits)."""
    _require_status(doc, PENDING, "approve")
    # Same sellable rule as orders: nothing expiring within the minimum shelf life leaves the depot.
    cutoff = business_today() + timedelta(days=get_settings().min_shelf_life_days)
    lines = list(doc.items)
    for item in lines:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise _error(status.HTTP_400_BAD_REQUEST, f"Product {item.product_id} not found")
        qty = pricing.to_decimal(item.quantity)
        allocations, shortfall = OrderValidationService._allocate_fefo(
            db, product, qty, doc.depot_id, batch_no=item.batch_number, cutoff=cutoff,
        )
        if shortfall > 0 and item.batch_number and not allocations:
            reason = OrderValidationService._batch_unusable_reason(db, product, doc.depot_id, item.batch_number, cutoff)
            if reason:
                raise _error(status.HTTP_400_BAD_REQUEST, reason)
        if shortfall > 0:
            where= f"batch {item.batch_number}" if item.batch_number else "unexpired batches"
            raise _error(
                status.HTTP_400_BAD_REQUEST,
                f"Not enough stock for {product.name} in {where}: short by {shortfall}",
            )
        for index, alloc in enumerate(allocations):
            StockMovementService.issue_available(
                db, product_id=product.id, depot_id=doc.depot_id,
                batch_no=alloc["batch_no"], quantity=alloc["allocated_qty"],
            )
            if index == 0:
                target = item
            else:
                # The line spans batches: one line per batch, so the document shows what left.
                target = StockOutDeliveryItem(
                    product_id=item.product_id, unit_price=item.unit_price,
                    gift_type=item.gift_type, hsn_code=item.hsn_code,
                )
                doc.items.append(target)
            target.batch_number = alloc["batch_no"]
            target.expiry_date = alloc["expiry_date"]
            target.quantity = alloc["allocated_qty"]
    doc.status = ISSUED_STATUS[doc.delivery_type]
    doc.approved_by = user.id
    doc.approved_at = datetime.utcnow()
    db.flush()
    AuditService.log_approval(db, "stock_out_delivery", str(doc.id), user,
                              new_value={"status": doc.status, "delivery_number": doc.delivery_number})
    return doc


def mark_delivered(db: Session, doc: StockOutDelivery, user: Employee) -> StockOutDelivery:
    _require_status(doc, ISSUED_STATUS[doc.delivery_type], "mark delivered")
    doc.status = DELIVERED
    doc.delivered_by = user.id
    doc.delivered_at = datetime.utcnow()
    db.flush()
    AuditService.log_status_change(db, "stock_out_delivery", str(doc.id),
                                   ISSUED_STATUS[doc.delivery_type], DELIVERED, user)
    return doc


def cancel(db: Session, doc: StockOutDelivery, user: Employee, reason: str) -> StockOutDelivery:
    """Only a Pending document can be cancelled; it never moved stock."""
    text = (reason or "").strip()
    if not text:
        raise _error(status.HTTP_400_BAD_REQUEST, "A reason is required to cancel")
    _require_status(doc, PENDING, "cancel")
    doc.status = CANCELLED
    doc.cancel_reason = text
    doc.cancelled_by = user.id
    doc.cancelled_at = datetime.utcnow()
    db.flush()
    AuditService.log_status_change(db, "stock_out_delivery", str(doc.id), PENDING, CANCELLED, user, reason=text)
    return doc


def total_quantity(doc: StockOutDelivery) -> Decimal:
    return sum((pricing.to_decimal(i.quantity) for i in doc.items), Decimal("0"))


def total_value(doc: StockOutDelivery) -> Decimal:
    return sum(
        (pricing.to_decimal(i.quantity) * pricing.to_decimal(i.unit_price or 0) for i in doc.items),
        Decimal("0"),
    ).quantize(Decimal("0.01"))
