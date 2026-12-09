"""Money consistency check (read-only): the counterpart of stock_consistency_service.

Rules that must hold for collections and deposits:
1. An order's collected_amount equals the sum of its collection transactions.
2. No order has more collected (plus credit notes) than its delivered value.
3. A deposit's amounts add up: deposit_amount + remaining_amount = total_collection_amount.
4. The collections linked to a (not rejected) deposit sum to its total_collection_amount.
5. A rejected deposit holds no collections (they go back to the person's undeposited cash).
"""
from collections import defaultdict
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import CollectionDeposit, CollectionTransaction, Depot, Employee, Order
from app.services import pricing_service as pricing

TOLERANCE = Decimal("0.01")


def _d(value) -> Decimal:
    return pricing.to_decimal(value or 0)


def check(db: Session, depot_id: Optional[int] = None, limit: int = 500) -> dict:
    issues: list[dict] = []

    orders_q = db.query(Order).filter(
        (Order.delivery_approved_at.isnot(None)) | (func.coalesce(Order.collected_amount, 0) != 0)
    )
    if depot_id:
        depot = db.query(Depot).filter(Depot.id == depot_id).first()
        orders_q = orders_q.filter(Order.depot_code == (depot.code if depot else None))
    orders = orders_q.all()

    tx_sum = dict(
        db.query(CollectionTransaction.order_id, func.coalesce(func.sum(CollectionTransaction.collected_amount), 0))
        .filter(CollectionTransaction.order_id.in_([o.id for o in orders] or [0]))
        .group_by(CollectionTransaction.order_id)
        .all()
    )
    for order in orders:
        memo = order.memo_number or order.order_number or order.id
        collected = _d(order.collected_amount)
        recorded = _d(tx_sum.get(order.id))
        if abs(collected - recorded) > TOLERANCE:
            issues.append({"type": "order_collected_mismatch", "order_id": order.id, "memo": memo,
                           "collected_amount": str(collected), "transactions_total": str(recorded)})
        if order.delivery_approved_at:
            delivered = pricing.money(pricing.due_amount(order))
            if collected + _d(order.credit_note_amount) - delivered > TOLERANCE:
                issues.append({"type": "order_over_collected", "order_id": order.id, "memo": memo,
                               "delivered_value": str(delivered), "collected_amount": str(collected)})

    deposits_q = db.query(CollectionDeposit)
    if depot_id:
        deposits_q = deposits_q.join(Employee, Employee.id == CollectionDeposit.collection_person_id).filter(
            Employee.depot_id == depot_id
        )
    deposits = deposits_q.all()
    linked = defaultdict(lambda: Decimal("0"))
    for deposit_ref, amount in (
        db.query(CollectionTransaction.deposit_id, func.coalesce(func.sum(CollectionTransaction.collected_amount), 0))
        .filter(CollectionTransaction.deposit_id.in_([d.id for d in deposits] or [0]))
        .group_by(CollectionTransaction.deposit_id)
        .all()
    ):
        linked[deposit_ref] = _d(amount)
    for deposit in deposits:
        number = deposit.deposit_number
        total = _d(deposit.total_collection_amount)
        if abs(_d(deposit.deposit_amount) + _d(deposit.remaining_amount) - total) > TOLERANCE:
            issues.append({"type": "deposit_amounts_do_not_add_up", "deposit_id": deposit.id, "deposit": number,
                           "deposit_amount": str(_d(deposit.deposit_amount)),
                           "remaining_amount": str(_d(deposit.remaining_amount)), "total": str(total)})
        if deposit.rejected:
            if linked[deposit.id] != 0:
                issues.append({"type": "rejected_deposit_holds_collections", "deposit_id": deposit.id,
                               "deposit": number, "linked_total": str(linked[deposit.id])})
        elif abs(linked[deposit.id] - total) > TOLERANCE:
            issues.append({"type": "deposit_total_mismatch", "deposit_id": deposit.id, "deposit": number,
                           "total": str(total), "linked_collections": str(linked[deposit.id])})

    return {
        "ok": not issues,
        "checked_orders": len(orders),
        "checked_deposits": len(deposits),
        "issue_count": len(issues),
        "issues": issues[:limit],
    }
