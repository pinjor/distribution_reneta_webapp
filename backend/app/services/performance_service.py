"""Delivery person performance: monthly targets against what actually happened.

Targets are set per person per month (performance_targets). Actuals come from the records:
- deliveries: memos assigned to the person whose delivery the depot approved in the period,
  fully or partly delivered;
- collections: those memos that are fully collected;
- amount: money the person collected in the period (collection transactions; credit notes are
  not cash and are not counted).

For a period that is not one whole month the targets are pro-rated by the days covered.
Business dates are Asia/Dhaka (approval timestamps are stored in UTC).
"""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.business_date import BUSINESS_TZ
from app.models import CollectionTransaction, Order, PerformanceTarget
from app.services import pricing_service as pricing
from app.services.status_service import Collection, Delivery, collection_code

ZERO = Decimal("0")
DELIVERED_CODES = (Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED)
_UTC_OFFSET = BUSINESS_TZ.utcoffset(None)


def month_start(value: date) -> date:
    return value.replace(day=1)


def month_end(value: date) -> date:
    return value.replace(day=calendar.monthrange(value.year, value.month)[1])


def parse_month(text: Optional[str], default: date) -> date:
    """'YYYY-MM' (or a full date) -> first day of that month."""
    if not text:
        return month_start(default)
    try:
        parts = text.strip().split("-")
        return date(int(parts[0]), int(parts[1]), 1)
    except (ValueError, IndexError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Month must look like 2026-12")


def _utc_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """UTC datetimes covering business days start..end."""
    return datetime.combine(start, time.min) - _UTC_OFFSET, datetime.combine(end + timedelta(days=1), time.min) - _UTC_OFFSET


def actuals(db: Session, employee_ids: Iterable[int], start: date, end: date) -> dict[int, dict]:
    ids = list(set(employee_ids))
    result = {i: {"deliveries": 0, "collections": 0, "amount": ZERO} for i in ids}
    if not ids:
        return result
    since, until = _utc_bounds(start, end)
    orders = (
        db.query(Order)
        .filter(
            Order.assigned_to.in_(ids),
            Order.delivery_approved_at >= since,
            Order.delivery_approved_at < until,
            Order.delivery_status.in_(list(DELIVERED_CODES)),
        )
        .all()
    )
    for order in orders:
        row = result[order.assigned_to]
        row["deliveries"] += 1
        if collection_code(order) == Collection.COLLECTED:
            row["collections"] += 1
    money = (
        db.query(CollectionTransaction.collection_person_id, func.coalesce(func.sum(CollectionTransaction.collected_amount), 0))
        .filter(
            CollectionTransaction.collection_person_id.in_(ids),
            CollectionTransaction.collection_date >= start,
            CollectionTransaction.collection_date <= end,
        )
        .group_by(CollectionTransaction.collection_person_id)
        .all()
    )
    for person_id, total in money:
        result[person_id]["amount"] = pricing.money(pricing.to_decimal(total))
    return result


def _months(start: date, end: date) -> list[date]:
    months, m = [], month_start(start)
    while m <= end:
        months.append(m)
        m = (m + timedelta(days=32)).replace(day=1)
    return months


def targets(db: Session, employee_ids: Iterable[int], start: date, end: date) -> dict[int, dict]:
    """Targets for the period: whole months as set, part months pro-rated by days."""
    ids = list(set(employee_ids))
    out: dict[int, dict] = {}
    if not ids:
        return out
    rows = (
        db.query(PerformanceTarget)
        .filter(PerformanceTarget.employee_id.in_(ids), PerformanceTarget.month.in_(_months(start, end)))
        .all()
    )
    sums: dict[int, dict] = defaultdict(lambda: {"deliveries": ZERO, "collections": ZERO, "amount": ZERO})
    for row in rows:
        first, last = row.month, month_end(row.month)
        covered = (min(end, last) - max(start, first)).days + 1
        if covered <= 0:
            continue
        share = Decimal(covered) / Decimal((last - first).days + 1)
        s = sums[row.employee_id]
        s["deliveries"] += Decimal(row.target_deliveries or 0) * share
        s["collections"] += Decimal(row.target_collections or 0) * share
        s["amount"] += pricing.to_decimal(row.target_amount) * share
    for employee_id, s in sums.items():
        out[employee_id] = {
            "deliveries": int(s["deliveries"].quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            "collections": int(s["collections"].quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            "amount": pricing.money(s["amount"]),
        }
    return out


def summary(db: Session, employee_id: int, start: date, end: date) -> dict:
    """One person's targets and actuals for a period (the app's Performance Analysis)."""
    if end < start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The end date is before the start date")
    if (end - start).days > 366:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose a period of at most one year")
    target = targets(db, [employee_id], start, end).get(employee_id)
    actual = actuals(db, [employee_id], start, end)[employee_id]
    return {
        "start": start,
        "end": end,
        "has_target": target is not None,
        "target_deliveries": target["deliveries"] if target else 0,
        "target_collections": target["collections"] if target else 0,
        "target_amount": target["amount"] if target else ZERO,
        "actual_deliveries": actual["deliveries"],
        "actual_collections": actual["collections"],
        "actual_amount": actual["amount"],
    }
