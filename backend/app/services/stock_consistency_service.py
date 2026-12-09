"""Cross-check the three stock records against each other.

For every batch: on hand = available + reserved, none negative.
For every product/depot: header stock_qty = sum of its batches' on-hand quantity.
For every product/depot/batch: the stock ledger quantity = the batch's on-hand quantity.
Reservations: a batch's reserved quantity = the RESERVED order allocations pointing at it, plus
undelivered goods held for a return check (RETURN_PENDING allocations).

Read-only. Used by the consistency endpoint and by tests.
"""
from collections import defaultdict
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import ProductItemStock, ProductItemStockDetail, StockLedger
from app.models_platform import OrderBatchAllocation


def _d(value) -> Decimal:
    return Decimal(str(value or 0))


def check(db: Session, depot_id: Optional[int] = None, limit: int = 500) -> dict:
    headers_q = db.query(ProductItemStock)
    if depot_id:
        headers_q = headers_q.filter(ProductItemStock.depot_id == depot_id)
    headers = {h.id: h for h in headers_q.all()}

    details = db.query(ProductItemStockDetail).filter(
        ProductItemStockDetail.item_code.in_(list(headers.keys()) or [0])
    ).all()

    reserved_by_detail = dict(
        db.query(OrderBatchAllocation.stock_source_id, func.coalesce(func.sum(OrderBatchAllocation.allocated_qty), 0))
        .filter(OrderBatchAllocation.allocation_status.in_(("RESERVED", "RETURN_PENDING")))
        .group_by(OrderBatchAllocation.stock_source_id)
        .all()
    )

    ledger_q = db.query(StockLedger)
    if depot_id:
        ledger_q = ledger_q.filter(StockLedger.depot_id == depot_id)
    ledger = defaultdict(lambda: Decimal("0"))
    for row in ledger_q.all():
        ledger[(row.product_id, row.depot_id, (row.batch or "").strip())] += _d(row.quantity)

    issues: list[dict] = []
    header_sum = defaultdict(lambda: Decimal("0"))
    seen_keys = set()

    for detail in details:
        header = headers[detail.item_code]
        on_hand, available, reserved = _d(detail.quantity), _d(detail.available_quantity), _d(detail.reserved_quantity)
        ref = {"product_id": header.product_id, "depot_id": header.depot_id, "batch_no": detail.batch_no}
        header_sum[header.id] += on_hand
        if on_hand != available + reserved or min(on_hand, available, reserved) < 0:
            issues.append({**ref, "issue": "BATCH_BALANCE",
                           "detail": f"on hand {on_hand} != available {available} + reserved {reserved}"})
        allocated = _d(reserved_by_detail.get(detail.id))
        if allocated != reserved:
            issues.append({**ref, "issue": "RESERVATION_MISMATCH",
                           "detail": f"reserved {reserved} but open order allocations and pending returns total {allocated}"})
        key = (header.product_id, header.depot_id, (detail.batch_no or "").strip())
        seen_keys.add(key)
        if ledger.get(key, Decimal("0")) != on_hand:
            issues.append({**ref, "issue": "LEDGER_MISMATCH",
                           "detail": f"ledger {ledger.get(key, Decimal('0'))} != batch on hand {on_hand}"})

    for header in headers.values():
        if _d(header.stock_qty) != header_sum[header.id]:
            issues.append({"product_id": header.product_id, "depot_id": header.depot_id, "batch_no": None,
                           "issue": "HEADER_MISMATCH",
                           "detail": f"header stock {_d(header.stock_qty)} != sum of batches {header_sum[header.id]}"})

    for key, qty in ledger.items():
        if key not in seen_keys and qty != 0:
            issues.append({"product_id": key[0], "depot_id": key[1], "batch_no": key[2],
                           "issue": "LEDGER_WITHOUT_BATCH", "detail": f"ledger {qty} has no batch record"})

    return {
        "ok": not issues,
        "checked_batches": len(details),
        "checked_headers": len(headers),
        "issue_count": len(issues),
        "issues": [{**i, "detail": str(i["detail"])} for i in issues[:limit]],
    }
