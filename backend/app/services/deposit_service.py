"""Deposits of collected cash (web Collection Deposits and the delivery app).

A deposit covers all of a collection person's undeposited collection transactions:
total collection = amount deposited (bank/mobile money) + cash still to hand in at the depot.
The transactions are linked to the deposit, so they are never deposited twice.

Callers own the transaction (this service flushes, never commits).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app import models
from app.services import numbering_service as numbering
from app.services import pricing_service as pricing


def undeposited_transactions(db: Session, collection_person_id: int, lock: bool = False):
    query = db.query(models.CollectionTransaction).filter(
        models.CollectionTransaction.collection_person_id == collection_person_id,
        models.CollectionTransaction.deposit_id.is_(None),
    ).order_by(models.CollectionTransaction.id)
    if lock:
        query = query.with_for_update()
    return query.all()


def undeposited_amount(db: Session, collection_person_id: int) -> Decimal:
    rows = undeposited_transactions(db, collection_person_id)
    return pricing.money(sum((pricing.to_decimal(t.collected_amount) for t in rows), Decimal("0")))


def check_amounts(deposit_amount, total_amount) -> Decimal:
    """Deposit + remaining cash = total collection. Returns the remaining cash."""
    deposit_amount = pricing.money(pricing.to_decimal(deposit_amount))
    total_amount = pricing.money(pricing.to_decimal(total_amount))
    if deposit_amount < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Deposit amount cannot be negative")
    if deposit_amount > total_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Deposit amount ({deposit_amount}) cannot exceed the total collection ({total_amount})",
        )
    return total_amount - deposit_amount


def create_deposit(
    db: Session,
    *,
    person: models.Employee,
    deposit_date: date,
    deposit_method,
    deposit_amount,
    transaction_number: str,
    total_collection_amount=None,
    attachment_url: Optional[str] = None,
    notes: Optional[str] = None,
) -> models.CollectionDeposit:
    """Deposit all of ``person``'s undeposited cash. ``total_collection_amount`` (when given) must match it."""
    if not (transaction_number or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Transaction number is required")
    transactions = undeposited_transactions(db, person.id, lock=True)
    undeposited = pricing.money(sum((pricing.to_decimal(t.collected_amount) for t in transactions), Decimal("0")))
    if undeposited <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This person has no collected cash waiting to be deposited",
        )
    total_amount = undeposited if total_collection_amount is None else pricing.money(pricing.to_decimal(total_collection_amount))
    if total_amount != undeposited:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Total collection must be {undeposited} (all undeposited collections of this person); got {total_amount}",
        )
    remaining_amount = check_amounts(deposit_amount, total_amount)

    deposit = models.CollectionDeposit(
        deposit_number=numbering.next_deposit_number(db),
        deposit_date=deposit_date,
        collection_person_id=person.id,
        deposit_method=deposit_method,
        deposit_amount=pricing.money(pricing.to_decimal(deposit_amount)),
        transaction_number=transaction_number.strip(),
        attachment_url=attachment_url,
        remaining_amount=remaining_amount,
        total_collection_amount=total_amount,
        notes=notes,
        approved=False,
        rejected=False,
    )
    db.add(deposit)
    db.flush()
    for transaction in transactions:
        transaction.deposit_id = deposit.id
    db.flush()
    return deposit
