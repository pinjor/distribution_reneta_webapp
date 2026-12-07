"""Where delivery persons are: positions from the delivery app, shown on the web tracking map.

The app sends its position every few minutes while it is open (no background tracking), and
check-in and the delivery report add the position at the shop. The web map shows each
person's last position and the day's trail with the shops visited.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.business_date import BUSINESS_TZ, business_today
from app.models import DeliveryLocation, Depot, Employee, Order
from app.services.status_service import Delivery, delivery_code

APP_PING_MIN_SECONDS = 45  # the app sends about every 2 minutes; closer pings are dropped
ONLINE_MINUTES = 10  # a person with a position this recent counts as online
_UTC_OFFSET = BUSINESS_TZ.utcoffset(None)
DONE_CODES = (Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED, Delivery.POSTPONED, Delivery.NOT_DELIVERED)


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min) - _UTC_OFFSET
    return start, start + timedelta(days=1)


def record_location(
    db: Session,
    user: Employee,
    latitude: Optional[float],
    longitude: Optional[float],
    *,
    source: str = "app",
    accuracy: Optional[float] = None,
    order_id: Optional[int] = None,
) -> Optional[DeliveryLocation]:
    """Store a position. App pings closer together than APP_PING_MIN_SECONDS are ignored."""
    if latitude is None or longitude is None:
        return None
    now = datetime.utcnow()
    if source == "app":
        last = (
            db.query(func.max(DeliveryLocation.recorded_at))
            .filter(DeliveryLocation.employee_id == user.id, DeliveryLocation.source == "app")
            .scalar()
        )
        if last and (now - last).total_seconds() < APP_PING_MIN_SECONDS:
            return None
    row = DeliveryLocation(
        employee_id=user.id, latitude=latitude, longitude=longitude,
        accuracy_m=round(accuracy, 1) if accuracy is not None else None,
        source=source, order_id=order_id, recorded_at=now,
    )
    db.add(row)
    db.flush()
    return row


def _point(row: DeliveryLocation) -> dict:
    return {
        "latitude": float(row.latitude),
        "longitude": float(row.longitude),
        "accuracy_m": float(row.accuracy_m) if row.accuracy_m is not None else None,
        "source": row.source,
        "order_id": row.order_id,
        "at": row.recorded_at,
    }


def _name(e: Employee) -> str:
    return " ".join(p for p in (e.first_name, e.last_name) if p).strip() or (e.phone or f"#{e.id}")


def delivery_staff(db: Session, user: Employee, depot_id: Optional[int], *, admin: bool) -> list[Employee]:
    query = db.query(Employee).filter(Employee.role == "delivery", Employee.is_active.is_(True))
    if not admin:
        if not user.depot_id:
            return []
        query = query.filter(Employee.depot_id == user.depot_id)
    elif depot_id:
        query = query.filter(Employee.depot_id == depot_id)
    return query.order_by(Employee.first_name, Employee.last_name, Employee.id).all()


def live(db: Session, staff: list[Employee], day: Optional[date] = None) -> list[dict]:
    """Each person's last position today and today's memo progress."""
    day = day or business_today()
    since, until = _day_bounds(day)
    ids = [e.id for e in staff]
    last_at = dict(
        db.query(DeliveryLocation.employee_id, func.max(DeliveryLocation.recorded_at))
        .filter(DeliveryLocation.employee_id.in_(ids or [0]), DeliveryLocation.recorded_at >= since,
                DeliveryLocation.recorded_at < until)
        .group_by(DeliveryLocation.employee_id)
        .all()
    )
    latest = {}
    for employee_id, at in last_at.items():
        row = (
            db.query(DeliveryLocation)
            .filter(DeliveryLocation.employee_id == employee_id, DeliveryLocation.recorded_at == at)
            .order_by(DeliveryLocation.id.desc())
            .first()
        )
        if row:
            latest[employee_id] = row
    memos = (
        db.query(Order)
        .filter(Order.assigned_to.in_(ids or [0]), Order.loading_date == day)
        .all()
    )
    progress: dict[int, dict] = {i: {"memos": 0, "done": 0} for i in ids}
    for order in memos:
        progress[order.assigned_to]["memos"] += 1
        if order.field_reported_at or delivery_code(order) in DONE_CODES:
            progress[order.assigned_to]["done"] += 1
    depots = {d.id: d.name for d in db.query(Depot.id, Depot.name).all()}
    now = datetime.utcnow()
    out = []
    for e in staff:
        row = latest.get(e.id)
        out.append({
            "employee_id": e.id,
            "employee_code": e.employee_id,
            "name": _name(e),
            "phone": e.phone,
            "depot_name": depots.get(e.depot_id),
            "position": _point(row) if row else None,
            "online": bool(row and (now - row.recorded_at) <= timedelta(minutes=ONLINE_MINUTES)),
            "memos_today": progress[e.id]["memos"],
            "memos_done": progress[e.id]["done"],
        })
    return out


def trail(db: Session, employee: Employee, day: date) -> dict:
    """The day's positions in time order, and the shops checked in at."""
    since, until = _day_bounds(day)
    rows = (
        db.query(DeliveryLocation)
        .filter(DeliveryLocation.employee_id == employee.id, DeliveryLocation.recorded_at >= since,
                DeliveryLocation.recorded_at < until)
        .order_by(DeliveryLocation.recorded_at, DeliveryLocation.id)
        .limit(5000)
        .all()
    )
    stops = []
    for order in (
        db.query(Order)
        .filter(Order.assigned_to == employee.id, Order.checked_in_at >= since, Order.checked_in_at < until)
        .order_by(Order.checked_in_at)
        .all()
    ):
        if order.check_in_latitude is None or order.check_in_longitude is None:
            continue
        stops.append({
            "order_id": order.id,
            "memo_number": order.memo_number,
            "customer_name": order.customer_name,
            "latitude": float(order.check_in_latitude),
            "longitude": float(order.check_in_longitude),
            "checked_in_at": order.checked_in_at,
            "delivery_status": delivery_code(order),
            "field_outcome": order.field_outcome,
        })
    return {
        "employee_id": employee.id,
        "name": _name(employee),
        "date": day,
        "points": [_point(r) for r in rows],
        "stops": stops,
    }
