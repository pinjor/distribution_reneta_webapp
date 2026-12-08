"""Cash collection against delivered memos.

One place records money received for an order, so the amounts always agree:
- ``order.collected_amount`` is the running total and never exceeds the amount due;
- ``order.pending_amount`` is always ``due - collected``;
- every change writes a ``CollectionTransaction`` row (the delta), which deposits link to;
- the collection status follows the amounts (docs/STATUS_MODEL.md).

Callers own the transaction (this service flushes, never commits).
"""
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.models import CollectionTransaction, CollectionTypeEnum, Employee, Order
from app.services import pricing_service as pricing
from app.services.status_service import (
    Collection,
    StatusTransitionService,
    collection_code,
    collection_from_amounts,
)

# collection_transactions.collection_type (enum) for each collection status
_TRANSACTION_TYPE = {
    Collection.COLLECTED: CollectionTypeEnum.FULLY_COLLECTED,
    Collection.PARTIALLY_COLLECTED: CollectionTypeEnum.PARTIAL_COLLECTION,
    Collection.POSTPONED: CollectionTypeEnum.POSTPONED,
    Collection.DUE: CollectionTypeEnum.POSTPONED,
    Collection.CREDIT: CollectionTypeEnum.POSTPONED,
}

# Legacy orders.collection_type text, kept in step with the status (read by older screens).
LEGACY_COLLECTION_TYPE = {
    Collection.COLLECTED: "Full",
    Collection.PARTIALLY_COLLECTED: "Partial",
    Collection.POSTPONED: "Postponed",
    Collection.DUE: "Postponed",
    Collection.CREDIT: "Credit",
}


def amount_due(order: Order) -> Decimal:
    """What the customer owes in money for this memo: delivered goods (free goods not charged)
    less credit notes applied to it."""
    return pricing.cash_due(order)


def deposited_amount(db: Session, order_id: int) -> Decimal:
    """Collected money for this order that is already part of a deposit."""
    value = db.query(func.coalesce(func.sum(CollectionTransaction.collected_amount), 0)).filter(
        CollectionTransaction.order_id == order_id,
        CollectionTransaction.deposit_id.isnot(None),
    ).scalar()
    return pricing.to_decimal(value)


def recorded_amount(db: Session, order_id: int) -> Decimal:
    value = db.query(func.coalesce(func.sum(CollectionTransaction.collected_amount), 0)).filter(
        CollectionTransaction.order_id == order_id,
    ).scalar()
    return pricing.to_decimal(value)


def _memo_ref(order: Order) -> str:
    return order.memo_number or order.order_number or str(order.id)


def set_collected_total(
    db: Session,
    order: Order,
    collected_total,
    user: Optional[Employee],
    *,
    postponed: bool = False,
    credit: bool = False,
    reason: Optional[str] = None,
    remarks: Optional[str] = None,
    collection_person_id: Optional[int] = None,
    collection_date: Optional[date] = None,
    source_system: str = "DMS_WEB",
) -> Optional[CollectionTransaction]:
    """Record that ``collected_total`` has been received for this memo in total.

    Returns the transaction written for the change (None when nothing changed).
    """
    if not order.delivery_approved_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Memo {_memo_ref(order)}: delivery must be approved before recording a collection",
        )
    due = amount_due(order)
    new_total = pricing.money(pricing.to_decimal(collected_total))
    if new_total < 0 or new_total > due:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Collected amount for memo {_memo_ref(order)} must be between 0 and {due} (memo total); got {new_total}",
        )
    already_deposited = deposited_amount(db, order.id)
    if new_total < already_deposited:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Memo {_memo_ref(order)}: {already_deposited} is already deposited; the collection cannot be lower",
        )

    # Older rows recorded money on the order without a transaction; count it as recorded once.
    recorded = recorded_amount(db, order.id)
    previous = pricing.to_decimal(order.collected_amount)
    baseline = recorded if recorded != 0 else previous
    delta = new_total - baseline

    settled_by_credit_note = due <= 0 and pricing.to_decimal(order.credit_note_amount) > 0
    if settled_by_credit_note:
        code = Collection.COLLECTED  # credit notes cover the whole memo
    elif credit and new_total < due:
        code = Collection.CREDIT
    else:
        code = collection_from_amounts(due, new_total, postponed=postponed)
    order.collected_amount = new_total
    order.pending_amount = due - new_total
    StatusTransitionService.change_collection(
        db, order, code, user, reason=reason, source_system=source_system,
    )
    order.collection_type = LEGACY_COLLECTION_TYPE.get(code, order.collection_type)

    transaction = None
    if delta != 0 or (recorded == 0 and previous == 0 and code in (Collection.POSTPONED, Collection.CREDIT)):
        transaction = CollectionTransaction(
            order_id=order.id,
            collection_person_id=collection_person_id or order.assigned_to or (user.id if user else None),
            collection_date=collection_date or business_today(),
            collection_type=_TRANSACTION_TYPE.get(code, CollectionTypeEnum.POSTPONED),
            collected_amount=delta,
            pending_amount=due - new_total,
            total_amount=due,
            remarks=remarks or reason,
        )
        if transaction.collection_person_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Collection person is required")
        db.add(transaction)
    db.flush()
    return transaction


def add_collection(
    db: Session,
    order: Order,
    amount,
    user: Optional[Employee],
    **kwargs,
) -> Optional[CollectionTransaction]:
    """Record an additional payment (collections add up, they never overwrite)."""
    amount = pricing.money(pricing.to_decimal(amount))
    if amount < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Collected amount cannot be negative")
    current = pricing.to_decimal(order.collected_amount)
    return set_collected_total(db, order, current + amount, user, **kwargs)


def approve(order: Order, user: Employee) -> None:
    """The depot confirms the collection recorded for this memo."""
    from datetime import datetime

    order.collection_approved = True
    order.collection_approved_at = datetime.utcnow()
    order.collection_approved_by = user.id if user else None


def current_code(order: Order) -> str:
    return collection_code(order)
