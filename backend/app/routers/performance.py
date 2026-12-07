"""Performance targets for delivery persons (web): set monthly targets and see them against actuals.

Rules live in app/services/performance_service.py. Lists are limited to the user's depot (admins see all).
"""
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.core.deps import require_auth
from app.core.depot_scope import is_admin
from app.database import get_db
from app.models import Depot, Employee, PerformanceTarget
from app.services import performance_service as perf
from app.services import pricing_service as pricing
from app.services.audit_service import AuditService

router = APIRouter()


class PerformanceTargetWrite(BaseModel):
    employee_id: int
    month: str = Field(..., description="YYYY-MM")
    target_deliveries: int = Field(0, ge=0, le=100000)
    target_collections: int = Field(0, ge=0, le=100000)
    target_amount: Decimal = Field(Decimal("0"), ge=0, max_digits=15, decimal_places=2)
    notes: Optional[str] = Field(None, max_length=1000)


def _delivery_staff(db: Session, user: Employee, depot_id: Optional[int] = None):
    query = db.query(Employee).filter(Employee.role == "delivery", Employee.is_active.is_(True))
    if not is_admin(user):
        if not user.depot_id:
            return []
        query = query.filter(Employee.depot_id == user.depot_id)
    elif depot_id:
        query = query.filter(Employee.depot_id == depot_id)
    return query.order_by(Employee.first_name, Employee.last_name, Employee.id).all()


def _name(e: Employee) -> str:
    return " ".join(p for p in (e.first_name, e.last_name) if p).strip() or (e.phone or f"#{e.id}")


@router.get("/targets")
def list_targets(
    month: Optional[str] = Query(None, description="YYYY-MM (default: this month)"),
    depot_id: Optional[int] = None,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    first = perf.parse_month(month, business_today())
    last = perf.month_end(first)
    staff = _delivery_staff(db, user, depot_id)
    ids = [e.id for e in staff]
    rows = {
        t.employee_id: t
        for t in db.query(PerformanceTarget).filter(PerformanceTarget.employee_id.in_(ids or [0]), PerformanceTarget.month == first)
    }
    actual = perf.actuals(db, ids, first, last)
    depots = {d.id: d.name for d in db.query(Depot.id, Depot.name).all()}
    data = []
    for e in staff:
        t = rows.get(e.id)
        a = actual[e.id]
        data.append({
            "employee_id": e.id,
            "employee_code": e.employee_id,
            "name": _name(e),
            "phone": e.phone,
            "depot_name": depots.get(e.depot_id),
            "target_id": t.id if t else None,
            "target_deliveries": t.target_deliveries if t else 0,
            "target_collections": t.target_collections if t else 0,
            "target_amount": pricing.money(pricing.to_decimal(t.target_amount)) if t else Decimal("0.00"),
            "notes": t.notes if t else None,
            "actual_deliveries": a["deliveries"],
            "actual_collections": a["collections"],
            "actual_amount": a["amount"],
        })
    return {"month": first.strftime("%Y-%m"), "start": first, "end": last, "data": data}


@router.put("/targets")
def save_target(
    payload: PerformanceTargetWrite,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    first = perf.parse_month(payload.month, business_today())
    person = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if person is None or (person.role or "").lower() != "delivery":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery person not found")
    if not is_admin(user) and person.depot_id != user.depot_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery person not found")
    if payload.target_collections > payload.target_deliveries:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fully collected memos cannot be more than delivered memos",
        )
    target = (
        db.query(PerformanceTarget)
        .filter(PerformanceTarget.employee_id == person.id, PerformanceTarget.month == first)
        .with_for_update()
        .first()
    )
    old = None
    if target is None:
        target = PerformanceTarget(employee_id=person.id, month=first, created_by=user.id)
        db.add(target)
    else:
        old = {
            "target_deliveries": target.target_deliveries,
            "target_collections": target.target_collections,
            "target_amount": str(target.target_amount),
        }
    target.target_deliveries = payload.target_deliveries
    target.target_collections = payload.target_collections
    target.target_amount = pricing.money(payload.target_amount)
    target.notes = (payload.notes or "").strip() or None
    target.updated_by = user.id
    db.flush()
    AuditService.log_action(
        db, entity_type="performance_target", entity_id=str(target.id), action="UPDATE" if old else "CREATE", user=user,
        old_value=old,
        new_value={
            "employee_id": person.id, "month": first.isoformat(), "target_deliveries": target.target_deliveries,
            "target_collections": target.target_collections, "target_amount": str(target.target_amount),
        },
    )
    db.commit()
    return {
        "id": target.id,
        "employee_id": person.id,
        "month": first.strftime("%Y-%m"),
        "target_deliveries": target.target_deliveries,
        "target_collections": target.target_collections,
        "target_amount": target.target_amount,
        "notes": target.notes,
    }
