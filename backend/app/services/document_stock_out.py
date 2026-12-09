"""Sample/Gift and Export documents: workflow and stock out.

Draft -> Submitted -> Approved (stock leaves the depot) -> Delivered
Submitted -> Rejected (terminal, reason required); Draft -> Cancelled (reason required).

Approval issues every line from the document's depot, earliest expiry first, through
StockMovementService (the same sellable rule as orders: nothing expiring within the minimum
shelf life). All or nothing: the caller commits. The batches that left are stored in
document_stock_allocations. Before approval nothing touches stock.

Roles follow the manager's proposed policy (draft_status_transition.py): admin and manager
submit, approve and reject; a manager may not approve or reject their own document (an
administrator may, so a depot with a single manager can still get approval from head office).
"""
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.core.config import get_settings
from app.core.depot_scope import hide_foreign_depot, is_admin
from app.models import DocumentStockAllocation, Employee, ExportDelivery, Product, SampleGiftDelivery
from app.services import pricing_service as pricing
from app.services.audit_service import AuditService
from app.services.draft_document_lock import load_document_for_update
from app.services.order_validation_service import OrderValidationService
from app.services.stock_movement_service import StockMovementService

DocumentType = Literal["sample_gift", "export"]

DRAFT = "Draft"
SUBMITTED = "Submitted"
APPROVED = "Approved"
DELIVERED = "Delivered"
REJECTED = "Rejected"
CANCELLED = "Cancelled"

MODELS = {"sample_gift": SampleGiftDelivery, "export": ExportDelivery}
ENTITY = {"sample_gift": "sample_gift_delivery", "export": "export_delivery"}
LABEL = {"sample_gift": "Sample/Gift delivery", "export": "Export delivery"}
WORKFLOW_ROLES = ("admin", "manager")


def _bad(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _require_role(user: Employee) -> None:
    if (user.role or "").strip().lower() not in WORKFLOW_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to perform this action")


def _require_status(doc, allowed: str, action: str) -> None:
    current = doc.status or DRAFT
    if current != allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot {action} a {current} document (only {allowed})",
        )


def _require_other_person(doc, user: Employee, action: str) -> None:
    if is_admin(user):
        return
    if doc.created_by == user.id or doc.submitted_by == user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Another manager or an administrator must {action} this document",
        )


def _reason(text: str | None, action: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        raise _bad(f"A reason is required to {action}")
    return cleaned


def load_for_action(db: Session, kind: DocumentType, document_id: int, user: Employee):
    """Lock the document row (no double approval) and hide other depots' documents."""
    doc = load_document_for_update(db, MODELS[kind], document_id)
    hide_foreign_depot(user, doc.depot_id)
    return doc


def _log(db: Session, kind: DocumentType, doc, user: Employee, old: str, **kwargs) -> None:
    AuditService.log_status_change(db, ENTITY[kind], str(doc.id), old, doc.status, user, **kwargs)


def submit(db: Session, kind: DocumentType, doc, user: Employee):
    _require_role(user)
    _require_status(doc, DRAFT, "submit")
    if not list(doc.items or []):
        raise _bad("Add at least one item before submitting")
    doc.status = SUBMITTED
    doc.submitted_by = user.id
    doc.submitted_at = datetime.utcnow()
    db.flush()
    _log(db, kind, doc, user, DRAFT)
    return doc


def approve(db: Session, kind: DocumentType, doc, user: Employee):
    """Issue every line from the document's depot (earliest expiry first). All or nothing."""
    _require_role(user)
    _require_status(doc, SUBMITTED, "approve")
    _require_other_person(doc, user, "approve")
    cutoff = business_today() + timedelta(days=get_settings().min_shelf_life_days)
    for item in list(doc.items or []):
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise _bad(f"Product {item.product_id} not found")
        quantity = pricing.to_decimal(item.quantity)
        chosen_batch = (getattr(item, "batch_number", None) or "").strip() or None
        allocations, shortfall = OrderValidationService._allocate_fefo(
            db, product, quantity, doc.depot_id, batch_no=chosen_batch, cutoff=cutoff,
        )
        if shortfall > 0 and chosen_batch and not allocations:
            reason = OrderValidationService._batch_unusable_reason(db, product, doc.depot_id, chosen_batch, cutoff)
            if reason:
                raise _bad(reason)
        if shortfall > 0:
            where = f"batch {chosen_batch}" if chosen_batch else "unexpired batches"
            raise _bad(f"Not enough stock for {product.name} in {where}: short by {shortfall}")
        for alloc in allocations:
            StockMovementService.issue_available(
                db, product_id=product.id, depot_id=doc.depot_id,
                batch_no=alloc["batch_no"], quantity=alloc["allocated_qty"],
            )
            db.add(DocumentStockAllocation(
                document_type=kind, document_id=doc.id, item_id=item.id, product_id=product.id,
                depot_id=doc.depot_id, batch_number=alloc["batch_no"], expiry_date=alloc["expiry_date"],
                quantity=alloc["allocated_qty"], created_at=datetime.utcnow(),
            ))
    doc.status = APPROVED
    doc.approved_by = user.id
    doc.approved_at = datetime.utcnow()
    db.flush()
    AuditService.log_approval(db, ENTITY[kind], str(doc.id), user,
                              new_value={"status": APPROVED, "delivery_number": doc.delivery_number})
    return doc


def mark_delivered(db: Session, kind: DocumentType, doc, user: Employee):
    _require_role(user)
    _require_status(doc, APPROVED, "mark delivered")
    doc.status = DELIVERED
    doc.delivered_by = user.id
    doc.delivered_at = datetime.utcnow()
    db.flush()
    _log(db, kind, doc, user, APPROVED)
    return doc


def reject(db: Session, kind: DocumentType, doc, user: Employee, reason: str | None):
    _require_role(user)
    text = _reason(reason, "reject")
    _require_status(doc, SUBMITTED, "reject")
    _require_other_person(doc, user, "reject")
    doc.status = REJECTED
    doc.closed_by = user.id
    doc.closed_at = datetime.utcnow()
    doc.close_reason = text
    db.flush()
    _log(db, kind, doc, user, SUBMITTED, reason=text)
    return doc


def cancel(db: Session, kind: DocumentType, doc, user: Employee, reason: str | None):
    """Only a Draft can be cancelled; it never moved stock."""
    _require_role(user)
    text = _reason(reason, "cancel")
    _require_status(doc, DRAFT, "cancel")
    doc.status = CANCELLED
    doc.closed_by = user.id
    doc.closed_at = datetime.utcnow()
    doc.close_reason = text
    db.flush()
    _log(db, kind, doc, user, DRAFT, reason=text)
    return doc


def allocations_for(db: Session, kind: DocumentType, document_id: int) -> list[dict]:
    rows = (
        db.query(DocumentStockAllocation)
        .filter(DocumentStockAllocation.document_type == kind, DocumentStockAllocation.document_id == document_id)
        .order_by(DocumentStockAllocation.id)
        .all()
    )
    return [
        {
            "item_id": row.item_id,
            "product_id": row.product_id,
            "product_name": row.product.name if row.product else None,
            "batch_number": row.batch_number,
            "expiry_date": row.expiry_date,
            "quantity": row.quantity,
        }
        for row in rows
    ]


def workflow_fields(doc) -> dict:
    """Extra response fields for the document screens."""
    return {
        "submitted_by": doc.submitted_by,
        "submitted_at": doc.submitted_at,
        "approved_by": doc.approved_by,
        "approved_at": doc.approved_at,
        "delivered_by": doc.delivered_by,
        "delivered_at": doc.delivered_at,
        "closed_by": doc.closed_by,
        "closed_at": doc.closed_at,
        "close_reason": doc.close_reason,
    }


def issued_quantity(allocations: list[dict]) -> Decimal:
    return sum((pricing.to_decimal(a["quantity"]) for a in allocations), Decimal("0"))
