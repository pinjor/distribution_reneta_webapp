"""Sample/gift and export deliveries (stock out with no sale).

Pending -> approve (stock leaves the depot through the stock ledger) -> Dispatched/Shipped ->
Delivered. A Pending document can be cancelled. Business rules: app/services/stock_out_service.py.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app import schemas
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_id_filter, ensure_depot_id_visible
from app.database import get_db
from app.models import Employee, StockOutDelivery
from app.services import stock_out_service as svc

router = APIRouter()

_HEADER_FIELDS = (
    "id", "delivery_type", "delivery_number", "delivery_date", "depot_id", "status",
    "recipient_name", "recipient_type", "recipient_address", "recipient_phone", "recipient_email",
    "gift_type", "occasion", "destination_country", "port_of_loading", "port_of_discharge",
    "shipping_line", "container_number", "bl_number", "invoice_number", "lc_number",
    "incoterms", "payment_terms", "remarks", "cancel_reason", "approved_at", "delivered_at",
    "cancelled_at", "created_at",
)


def _name(user: Optional[Employee]) -> Optional[str]:
    return f"{user.first_name} {user.last_name or ''}".strip() if user else None


def _row(doc: StockOutDelivery, *, with_items: bool = False) -> dict:
    row = {field: getattr(doc, field) for field in _HEADER_FIELDS}
    row["depot_name"] = doc.depot.name if doc.depot else None
    row["created_by_name"] = _name(doc.creator)
    row["approved_by_name"] = _name(doc.approver)
    row["total_items"] = len(doc.items)
    row["total_quantity"] = svc.total_quantity(doc)
    row["total_value"] = svc.total_value(doc)
    if with_items:
        row["items"] = [
            {
                "id": item.id,
                "product_id": item.product_id,
                "product_code": item.product.code if item.product else None,
                "old_code": item.product.old_code if item.product else None,
                "product_name": item.product.name if item.product else None,
                "batch_number": item.batch_number,
                "expiry_date": item.expiry_date,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "unit_value": item.unit_price,
                "line_value": (item.quantity or 0) * (item.unit_price or 0),
                "gift_type": item.gift_type,
                "hsn_code": item.hsn_code,
            }
            for item in doc.items
        ]
    return row


def _load(db: Session, delivery_id: int, user: Employee, *, lock: bool = False) -> StockOutDelivery:
    query = db.query(StockOutDelivery).filter(StockOutDelivery.id == delivery_id)
    if lock:
        query = query.with_for_update()
    doc = query.first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")
    ensure_depot_id_visible(user, doc.depot_id, "Delivery not found")
    return doc


@router.get("")
def list_stock_out(
    delivery_type: str = Query(..., description="SAMPLE_GIFT or EXPORT"),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = None,
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    code = svc.normalize_type(delivery_type)
    query = db.query(StockOutDelivery).filter(StockOutDelivery.delivery_type == code)
    query = apply_depot_id_filter(query, user, StockOutDelivery.depot_id)
    if status_filter and status_filter.strip():
        query = query.filter(StockOutDelivery.status == status_filter.strip())
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(
            StockOutDelivery.delivery_number.ilike(term),
            StockOutDelivery.recipient_name.ilike(term),
            StockOutDelivery.recipient_type.ilike(term),
            StockOutDelivery.gift_type.ilike(term),
            StockOutDelivery.destination_country.ilike(term),
            StockOutDelivery.container_number.ilike(term),
            StockOutDelivery.shipping_line.ilike(term),
        ))
    total = query.count()
    docs = (
        query.options(
            selectinload(StockOutDelivery.items),
            selectinload(StockOutDelivery.depot),
            selectinload(StockOutDelivery.creator),
            selectinload(StockOutDelivery.approver),
        )
        .order_by(StockOutDelivery.delivery_date.desc(), StockOutDelivery.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"data": [_row(doc) for doc in docs], "total": total}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_stock_out(
    payload: schemas.StockOutCreate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    doc = svc.create(db, payload, user)
    db.commit()
    db.refresh(doc)
    return _row(doc, with_items=True)


@router.get("/{delivery_id}")
def get_stock_out(delivery_id: int, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    return _row(_load(db, delivery_id, user), with_items=True)


@router.post("/{delivery_id}/approve")
def approve_stock_out(delivery_id: int, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    doc = _load(db, delivery_id, user, lock=True)
    try:
        svc.approve(db, doc, user)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(doc)
    return _row(doc, with_items=True)


@router.post("/{delivery_id}/deliver")
def deliver_stock_out(delivery_id: int, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    doc = _load(db, delivery_id, user, lock=True)
    svc.mark_delivered(db, doc, user)
    db.commit()
    db.refresh(doc)
    return _row(doc, with_items=True)


@router.post("/{delivery_id}/cancel")
def cancel_stock_out(
    delivery_id: int,
    payload: schemas.StockOutCancelRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    doc = _load(db, delivery_id, user, lock=True)
    svc.cancel(db, doc, user, payload.reason)
    db.commit()
    db.refresh(doc)
    return _row(doc, with_items=True)
