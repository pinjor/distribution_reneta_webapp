"""Delivery returns: goods that came back undelivered on a loading, waiting for the depot to count them.

Return checks are opened by delivery approval (app/routers/orders.py approve_delivery). Until a
check is verified the goods stay reserved; verifying puts the received quantity back to available
stock and writes off any shortfall (app/services/delivery_outcome_service.py).
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app import models, schemas
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_id_filter, ensure_depot_id_visible
from app.database import get_db
from app.models import Employee
from app.models_platform import DeliveryAllocationOutcome, ReturnVerification
from app.services.delivery_outcome_service import DeliveryOutcomeService

router = APIRouter()


def _rows(db: Session, verifications: list[ReturnVerification]) -> list[dict]:
    order_ids = {v.order_id for v in verifications}
    product_ids = {v.product_id for v in verifications}
    depot_ids = {v.depot_id for v in verifications}
    user_ids = {v.verified_by for v in verifications if v.verified_by}
    orders = {o.id: o for o in db.query(models.Order).filter(models.Order.id.in_(order_ids or [0])).all()}
    products = {p.id: p for p in db.query(models.Product).filter(models.Product.id.in_(product_ids or [0])).all()}
    depots = {d.id: d for d in db.query(models.Depot).filter(models.Depot.id.in_(depot_ids or [0])).all()}
    users = {u.id: u for u in db.query(Employee).filter(Employee.id.in_(user_ids or [0])).all()}
    outcome_ids = {v.outcome_id for v in verifications}
    outcomes = {
        o.id: o for o in db.query(DeliveryAllocationOutcome).filter(DeliveryAllocationOutcome.id.in_(outcome_ids or [0])).all()
    }
    rows = []
    for v in verifications:
        order = orders.get(v.order_id)
        product = products.get(v.product_id)
        depot = depots.get(v.depot_id)
        verifier = users.get(v.verified_by)
        rows.append({
            "id": v.id,
            "verification_number": v.verification_number,
            "order_id": v.order_id,
            "memo_number": order.memo_number if order else None,
            "customer_name": order.customer_name if order else None,
            # The loading the goods came back on (the delivery outcome reference).
            "loading_number": outcomes[v.outcome_id].delivery_reference if v.outcome_id in outcomes else None,
            "depot_id": v.depot_id,
            "depot_name": depot.name if depot else None,
            "product_id": v.product_id,
            "product_code": product.code if product else None,
            "product_name": product.name if product else None,
            "batch_no": v.batch_no,
            "expected_return_quantity": v.expected_return_quantity,
            "received_quantity": v.received_quantity,
            "status": v.status,
            "remarks": v.remarks,
            "created_at": v.created_at,
            "verified_at": v.verified_at,
            "verified_by_name": f"{verifier.first_name} {verifier.last_name or ''}".strip() if verifier else None,
        })
    return rows


@router.get("", response_model=List[schemas.DeliveryReturnRow])
def list_delivery_returns(
    status_filter: Optional[str] = Query(None, alias="status", description="REQUESTED or VERIFIED"),
    search: Optional[str] = Query(None, description="Memo number or batch"),
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    query = db.query(ReturnVerification)
    query = apply_depot_id_filter(query, user, ReturnVerification.depot_id)
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(ReturnVerification.status == status_filter.upper())
    term = (search or "").strip()
    if term:
        memo_order_ids = [
            row.id for row in db.query(models.Order.id).filter(models.Order.memo_number.ilike(f"%{term}%")).all()
        ]
        query = query.filter(
            ReturnVerification.batch_no.ilike(f"%{term}%")
            | ReturnVerification.order_id.in_(memo_order_ids or [0])
        )
    verifications = query.order_by(ReturnVerification.created_at.desc(), ReturnVerification.id.desc()).limit(limit).all()
    return _rows(db, verifications)


@router.post("/{verification_id}/verify", response_model=schemas.DeliveryReturnRow)
def verify_delivery_return(
    verification_id: int,
    payload: schemas.ReturnVerifyRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Count the returned goods in. The received quantity goes back to available stock."""
    verification = db.query(ReturnVerification).filter(ReturnVerification.id == verification_id).first()
    if verification is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return not found")
    ensure_depot_id_visible(user, verification.depot_id, "Return not found")
    try:
        verified = DeliveryOutcomeService.verify_return(
            db, verification_id=verification_id, user=user,
            received_quantity=payload.received_quantity, remarks=payload.remarks,
        )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    db.refresh(verified)
    return _rows(db, [verified])[0]
