"""Order status transition API."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.deps import get_client_ip, get_user_agent, require_auth, require_permission
from app.database import get_db
from app.models import Employee, Order
from app.models_platform import OrderStatusHistory
from app.core.depot_scope import hide_order
from app.services.status_service import DELIVERY_TRANSITIONS, StatusTransitionService
from app.core.depot_scope import ensure_order_visible
from app.services.status_service import (
    COLLECTION_LABELS,
    DELIVERY_LABELS,
    DELIVERY_TRANSITIONS,
    StatusTransitionService,
)

router = APIRouter()

# Events that have their own workflow endpoint (stock reservation, memo/loading numbers,
# delivery approval) are not accepted here, so they can never be applied half-way.
GENERIC_EVENTS = frozenset({
    "CANCEL", "DISPATCH", "ACCEPT_ASSIGNMENT", "CHECK_IN",
    "DELIVER_FULL", "DELIVER_PARTIAL", "POSTPONE", "REFUSE",
})
OUTCOME_EVENTS = frozenset({"DELIVER_FULL", "DELIVER_PARTIAL", "POSTPONE", "REFUSE"})


class StatusTransitionRequest(BaseModel):
    event_code: str
    reason: Optional[str] = None
    remarks: Optional[str] = None
    geo_latitude: Optional[float] = None
    geo_longitude: Optional[float] = None
    source_system: str = "DMS_WEB"


@router.post("/{order_id}/transition-status")
def transition_order_status(
    order_id: int,
    payload: StatusTransitionRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("orders.status")),
):
    order = db.query(Order).filter(Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    hide_order(db, user, order, detail="Order not found")
    event = (payload.event_code or "").strip().upper()
    if event not in GENERIC_EVENTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{event or 'This event'} must be done from its own screen (validate, print, assign or approve delivery)",
        )
    if event in OUTCOME_EVENTS and order.delivery_approved_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Delivery is already approved")
    if event == "CANCEL" and not (payload.reason or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A reason is required to cancel an order")
    if event in OUTCOME_EVENTS and not order.loading_number:
        # A postponed memo leaves its loading; it needs a new loading before a new outcome.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order is not on a loading")
    payload.event_code = event
    StatusTransitionService.transition(
        db, order, payload.event_code, user,
        reason=payload.reason, remarks=payload.remarks,
        geo_latitude=payload.geo_latitude, geo_longitude=payload.geo_longitude,
        source_system=payload.source_system,
    )
    db.commit()
    db.refresh(order)
    return order


@router.get("/{order_id}/status-history")
def order_status_history(
    order_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("orders.read")),
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    hide_order(db, user, order, detail="Order not found")
    return db.query(OrderStatusHistory).filter(
        OrderStatusHistory.order_id == order_id
    ).order_by(OrderStatusHistory.changed_at.desc()).all()


@router.get("/status/config")
def status_config(user: Employee = Depends(require_auth)):
    events = sorted({event for (_, event) in DELIVERY_TRANSITIONS.keys()})
    return {
        "delivery_statuses": list(DELIVERY_LABELS.keys()),
        "delivery_labels": DELIVERY_LABELS,
        "collection_statuses": list(COLLECTION_LABELS.keys()),
        "collection_labels": COLLECTION_LABELS,
        "events": events,
        "generic_events": sorted(GENERIC_EVENTS),
    }
