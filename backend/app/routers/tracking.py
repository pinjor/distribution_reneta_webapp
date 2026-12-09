"""Delivery tracking map (web): delivery persons' last positions and their trail for a day.

Rules live in app/services/tracking_service.py. Lists are limited to the user's depot (admins see all).
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.core.deps import require_auth
from app.core.depot_scope import is_admin
from app.database import get_db
from app.models import Employee
from app.services import tracking_service as tracking

router = APIRouter()


@router.get("/live")
def live_positions(
    depot_id: Optional[int] = None,
    day: Optional[date] = None,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    staff = tracking.delivery_staff(db, user, depot_id, admin=is_admin(user))
    the_day = day or business_today()
    return {
        "date": the_day,
        "online_minutes": tracking.ONLINE_MINUTES,
        "data": tracking.live(db, staff, the_day),
    }


@router.get("/trail/{employee_id}")
def employee_trail(
    employee_id: int,
    day: Optional[date] = None,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    person = db.query(Employee).filter(Employee.id == employee_id, Employee.role == "delivery").first()
    if person is None or (not is_admin(user) and person.depot_id != user.depot_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery person not found")
    return tracking.trail(db, person, day or business_today())
