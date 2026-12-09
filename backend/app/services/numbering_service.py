"""Collision-free business document numbers.

Every number comes from a row in ``number_sequences`` that is locked while it is
incremented (``SELECT ... FOR UPDATE`` on PostgreSQL), so concurrent requests never get
the same number. A sequence that does not exist yet is seeded from the highest number
already stored, so switching to this service continues existing series.

Formats (unchanged from the screens and printed documents):
    memo        YYNNNNNN          8 digits, e.g. 26000123 (per year)
    loading     YYYYMMDD-NNNN     per business day
    trip        TRP-YYYYMM-NNNN   per month
    deposit     DEP-YYYYMMDD-NNNN per business day
    adjustment  ADJYYYYMMDD-NNNN  per business day
    transfer    DT-YYYYMMDD-NNNN  per business day
    receipt     RCV-YYYYMMDD-NNNN per business day
    sample/gift SG-YYYYMMDD-NNNN  per business day
    export      EX-YYYYMMDD-NNNN  per business day
    reconciliation REC-YYYYMMDD-NNNN per business day
    credit note CN-YYYYMMDD-NNNN  per business day
"""
from __future__ import annotations

import re
from datetime import date
from typing import Callable, Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.models_platform import NumberSequence


def max_numeric_suffix(db: Session, column, prefix: str) -> int:
    """Highest trailing number among values of ``column`` that start with ``prefix`` (0 if none)."""
    values = db.query(column).filter(column.like(f"{prefix}%")).all()
    best = 0
    for (value,) in values:
        match = re.search(r"(\d+)$", str(value or "")[len(prefix):])
        if match:
            best = max(best, int(match.group(1)))
    return best


def next_value(db: Session, key: str, seed: Optional[Callable[[], int]] = None) -> int:
    """Take the next number of sequence ``key``. Must run inside the caller's transaction."""
    row = (
        db.query(NumberSequence)
        .filter(NumberSequence.key == key)
        .with_for_update()
        .first()
    )
    if row is None:
        start = int(seed()) if seed else 0
        try:
            with db.begin_nested():
                db.add(NumberSequence(key=key, last_value=start))
                db.flush()
        except IntegrityError:
            pass  # another request created it first; lock and use theirs
        row = (
            db.query(NumberSequence)
            .filter(NumberSequence.key == key)
            .with_for_update()
            .one()
        )
    row.last_value = int(row.last_value or 0) + 1
    db.flush()
    return row.last_value


# ----------------------------------------------------------------- per-document helpers
def next_memo_number(db: Session, today: Optional[date] = None) -> str:
    from app.models import Order

    yy = (today or business_today()).year % 100
    prefix = f"{yy:02d}"

    def seed() -> int:
        # Continue after the highest sequential memo of this year (8 digits starting with YY).
        best = db.query(func.max(Order.memo_number)).filter(
            Order.memo_number.like(f"{prefix}______")
        ).scalar()
        return int(best[2:]) if best and best.isdigit() and len(best) == 8 else 0

    for _ in range(50):
        number = f"{prefix}{next_value(db, f'memo-{prefix}', seed):06d}"
        # Older random memo numbers may already use a value in this range; skip them.
        if not db.query(Order.id).filter(Order.memo_number == number).first():
            return number
    raise RuntimeError("Could not allocate a free memo number")


def next_loading_number(db: Session, today: Optional[date] = None, suffix: str = "") -> str:
    from app.models import Order

    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"{day}-"
    seq = next_value(db, f"loading-{day}", lambda: _max_loading_seq(db, Order.loading_number, prefix))
    return f"{prefix}{seq:04d}{suffix}"


def _max_loading_seq(db: Session, column, prefix: str) -> int:
    best = 0
    for (value,) in db.query(column).filter(column.like(f"{prefix}%")).distinct().all():
        match = re.match(r"(\d{4})", str(value or "")[len(prefix):])
        if match:
            best = max(best, int(match.group(1)))
    return best


def next_trip_number(db: Session, today: Optional[date] = None) -> str:
    from app.models import Trip

    month = (today or business_today()).strftime("%Y%m")
    prefix = f"TRP-{month}-"
    seq = next_value(db, f"trip-{month}", lambda: max_numeric_suffix(db, Trip.trip_number, prefix))
    return f"{prefix}{seq:04d}"


def next_deposit_number(db: Session, today: Optional[date] = None) -> str:
    from app.models import CollectionDeposit

    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"DEP-{day}-"
    seq = next_value(db, f"deposit-{day}", lambda: max_numeric_suffix(db, CollectionDeposit.deposit_number, prefix))
    return f"{prefix}{seq:04d}"


def next_adjustment_number(db: Session, today: Optional[date] = None) -> str:
    from app.models import StockAdjustment

    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"ADJ{day}-"
    seq = next_value(db, f"adjustment-{day}", lambda: max_numeric_suffix(db, StockAdjustment.adjustment_number, prefix))
    return f"{prefix}{seq:04d}"


def next_transfer_number(db: Session, today: Optional[date] = None) -> str:
    from app.models import DepotTransfer

    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"DT-{day}-"
    seq = next_value(db, f"transfer-{day}", lambda: max_numeric_suffix(db, DepotTransfer.transfer_number, prefix))
    return f"{prefix}{seq:04d}"


def next_receipt_number(db: Session, today: Optional[date] = None) -> str:
    """RCV-YYYYMMDD-NNNN per business day (older receipts used a timestamp suffix)."""
    from app.models import ProductReceipt

    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"RCV-{day}-"

    def seed() -> int:
        # Only short counters continue the series; old timestamp numbers (9+ digits) are ignored.
        values = db.query(ProductReceipt.receipt_number).filter(ProductReceipt.receipt_number.like(f"{prefix}%")).all()
        return max((int(v[len(prefix):]) for (v,) in values if v and v[len(prefix):].isdigit() and len(v) - len(prefix) <= 6), default=0)

    seq = next_value(db, f"receipt-{day}", seed)
    return f"{prefix}{seq:04d}"


def next_stock_out_number(db: Session, delivery_type: str, today: Optional[date] = None) -> str:
    """SG-YYYYMMDD-NNNN (sample/gift) or EX-YYYYMMDD-NNNN (export)."""
    from app.models import StockOutDelivery

    code = "EX" if delivery_type == "EXPORT" else "SG"
    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"{code}-{day}-"
    seq = next_value(
        db, f"stockout-{code}-{day}",
        lambda: max_numeric_suffix(db, StockOutDelivery.delivery_number, prefix),
    )
    return f"{prefix}{seq:04d}"


def next_reconciliation_number(db: Session, today: Optional[date] = None) -> str:
    from app.models_platform import ReconciliationRun

    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"REC-{day}-"
    seq = next_value(db, f"reconciliation-{day}", lambda: max_numeric_suffix(db, ReconciliationRun.reconciliation_no, prefix))
    return f"{prefix}{seq:04d}"


def next_credit_note_number(db: Session, today: Optional[date] = None) -> str:
    """CN-YYYYMMDD-NNNN per business day."""
    from app.models import CustomerCreditNote
    day = (today or business_today()).strftime("%Y%m%d")
    prefix = f"CN-{day}-"
    seq = next_value(db, f"credit-note-{day}", lambda: max_numeric_suffix(db, CustomerCreditNote.credit_note_number, prefix))
    return f"{prefix}{seq:04d}"
