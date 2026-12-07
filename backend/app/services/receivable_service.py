"""Receivables: what customers owe for approved deliveries, and credit notes for their returns.

- A memo is open while its delivery is approved and its collection is due, partly collected,
  postponed or on credit (docs/STATUS_MODEL.md). Outstanding = delivered value (pricing_service)
  minus the money recorded for it (collection_service).
- Its due date is the credit due date the delivery person agreed, otherwise the delivery
  approval date + the customer's payment days (0 = due on delivery).
- A credit note is the value of delivered goods a customer returned (Stock Return Receive).
  Open credit notes reduce what the customer owes; they are not cash and never reach a deposit.

Callers own the transaction (this service flushes, never commits).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Query, Session, selectinload

from app.core.business_date import business_today
from app.models import Customer, CustomerCreditNote, Employee, Order, Product
from app.services import numbering_service as numbering
from app.services import pricing_service as pricing
from app.services.status_service import OPEN_COLLECTION_CODES, collection_code, collection_filter_values

ZERO = Decimal("0")
CN_OPEN = "OPEN"
CN_ADJUSTED = "ADJUSTED"


def open_memo_query(db: Session) -> Query:
    """Approved deliveries whose collection is still open (callers add depot/customer filters)."""
    return (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(
            Order.delivery_approved_at.isnot(None),
            Order.collection_status.in_(collection_filter_values(*OPEN_COLLECTION_CODES)),
        )
    )


def due_date_of(order: Order, payment_days: Optional[int]) -> date:
    if order.credit_due_date:
        return order.credit_due_date
    approved = order.delivery_approved_at.date() if order.delivery_approved_at else order.delivery_date
    return approved + timedelta(days=max(int(payment_days or 0), 0))


def memo_rows(db: Session, orders: Iterable[Order], today: Optional[date] = None) -> list[dict]:
    """One row per open memo with a positive balance."""
    today = today or business_today()
    orders = [o for o in orders if collection_code(o) in OPEN_COLLECTION_CODES]
    codes = {o.customer_code for o in orders if o.customer_code}
    terms = {
        c.code: c.payment_days
        for c in db.query(Customer.code, Customer.payment_days).filter(Customer.code.in_(codes or {""})).all()
    }
    rows = []
    for order in orders:
        due = pricing.due_amount(order)
        paid = pricing.to_decimal(order.collected_amount)
        outstanding = pricing.money(due - paid)
        if outstanding <= ZERO:
            continue
        due_on = due_date_of(order, terms.get(order.customer_code))
        overdue_days = max((today - due_on).days, 0)
        rows.append({
            "order": order,
            "order_id": order.id,
            "memo_number": order.memo_number,
            "customer_code": order.customer_code,
            "customer_name": order.customer_name,
            "route_code": order.route_code,
            "delivery_date": order.delivery_date,
            "due_date": due_on,
            "delivered_value": pricing.money(due),
            "collected": pricing.money(paid),
            "outstanding": outstanding,
            "overdue_days": overdue_days,
            "is_credit": collection_code(order) == "CREDIT",
            "collection_status": collection_code(order),
        })
    return rows


def credit_note_balances(db: Session, customer_codes: Optional[Iterable[str]] = None) -> dict[str, Decimal]:
    query = db.query(CustomerCreditNote.customer_code, func.coalesce(func.sum(CustomerCreditNote.amount), 0)).filter(
        CustomerCreditNote.status == CN_OPEN,
    )
    if customer_codes is not None:
        query = query.filter(CustomerCreditNote.customer_code.in_(set(customer_codes) or {""}))
    return {code: pricing.money(pricing.to_decimal(total)) for code, total in query.group_by(CustomerCreditNote.customer_code).all()}


def customer_summaries(db: Session, rows: list[dict], today: Optional[date] = None) -> list[dict]:
    """Group memo rows per customer and net the open credit notes."""
    today = today or business_today()
    groups: dict[str, dict] = {}
    for row in rows:
        key = row["customer_code"] or row["customer_name"] or "?"
        g = groups.setdefault(key, {
            "customer_code": row["customer_code"],
            "customer_name": row["customer_name"],
            "open_memos": 0,
            "outstanding": ZERO,
            "overdue_amount": ZERO,
            "credit_amount": ZERO,
            "max_overdue_days": 0,
            "next_due_date": None,
            "oldest_delivery_date": None,
        })
        g["open_memos"] += 1
        g["outstanding"] += row["outstanding"]
        if row["overdue_days"] > 0:
            g["overdue_amount"] += row["outstanding"]
        if row["is_credit"]:
            g["credit_amount"] += row["outstanding"]
        g["max_overdue_days"] = max(g["max_overdue_days"], row["overdue_days"])
        if g["next_due_date"] is None or row["due_date"] < g["next_due_date"]:
            g["next_due_date"] = row["due_date"]
        if row["delivery_date"] and (g["oldest_delivery_date"] is None or row["delivery_date"] < g["oldest_delivery_date"]):
            g["oldest_delivery_date"] = row["delivery_date"]

    codes = [g["customer_code"] for g in groups.values() if g["customer_code"]]
    customers = {c.code: c for c in db.query(Customer).filter(Customer.code.in_(codes or [""])).all()}
    credits = credit_note_balances(db, codes)
    result = []
    for g in groups.values():
        customer = customers.get(g["customer_code"])
        credit_note = credits.get(g["customer_code"], ZERO)
        result.append({
            **g,
            "customer_id": customer.id if customer else None,
            "phone": customer.phone if customer else None,
            "address": customer.address if customer else None,
            "credit_limit": pricing.money(pricing.to_decimal(customer.credit_limit)) if customer else ZERO,
            "payment_days": customer.payment_days if customer else None,
            "outstanding": pricing.money(g["outstanding"]),
            "overdue_amount": pricing.money(g["overdue_amount"]),
            "credit_amount": pricing.money(g["credit_amount"]),
            "credit_note_balance": credit_note,
            "net_outstanding": pricing.money(g["outstanding"] - credit_note),
        })
    result.sort(key=lambda r: (r["overdue_amount"], r["outstanding"]), reverse=True)
    return result


def _value_of_return(order: Order, product: Product, quantity: Decimal, returned_before: Decimal) -> Decimal:
    """Charged value of ``quantity`` goods of one product coming back from a delivered memo.

    Paid goods are delivered first and free goods last (pricing_service.delivered_paid_quantity),
    so returned goods come off the free part first: the customer is credited only for paid goods
    they no longer keep.
    """
    lines = [
        item for item in pricing.billable_items(order.items)
        if item.product_code in {product.code, product.old_code, product.new_code}
    ]
    value = ZERO
    skip = returned_before
    left = quantity
    for item in lines:
        delivered = pricing.to_decimal(item.delivered_quantity) if item.delivered_quantity is not None else pricing.total_quantity_of(item)
        paid = pricing.paid_quantity_of(item)
        kept = delivered
        taken = min(skip, kept)
        kept -= taken
        skip -= taken
        back = min(left, kept)
        if back <= 0:
            continue
        before = min(kept, paid)
        after = min(kept - back, paid)
        value += pricing.line_amount(item, before) - pricing.line_amount(item, after)
        left -= back
        if left <= 0:
            break
    return pricing.money(value)


def create_return_credit_note(
    db: Session,
    *,
    receipt,
    order: Order,
    postings: list[tuple],
    returned_before: dict,
    user: Optional[Employee],
) -> Optional[CustomerCreditNote]:
    """Credit note for an approved customer return. ``postings`` are (product_id, depot_id, batch, qty, expiry);
    ``returned_before`` maps (product_id, batch) to quantities returned on earlier receipts of the memo."""
    if db.query(CustomerCreditNote).filter(CustomerCreditNote.receipt_id == receipt.id).first():
        return None
    by_product: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for product_id, _depot, _batch, quantity, _expiry in postings:
        by_product[product_id] += pricing.to_decimal(quantity)
    before_by_product: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for (product_id, _batch), quantity in (returned_before or {}).items():
        before_by_product[product_id] += pricing.to_decimal(quantity)

    total = ZERO
    for product_id, quantity in by_product.items():
        product = db.query(Product).filter(Product.id == product_id).first()
        if product is None:
            continue
        total += _value_of_return(order, product, quantity, before_by_product[product_id])
    total = pricing.money(total)
    if total <= ZERO:
        return None
    note = CustomerCreditNote(
        credit_note_number=numbering.next_credit_note_number(db),
        credit_note_date=business_today(),
        customer_code=order.customer_code or order.customer_id,
        customer_name=order.customer_name,
        order_id=order.id,
        memo_number=order.memo_number,
        receipt_id=receipt.id,
        amount=total,
        status=CN_OPEN,
        reason=f"Return {receipt.receipt_number} of memo {order.memo_number}",
        created_by=user.id if user else None,
    )
    db.add(note)
    db.flush()
    return note


def customer_filter(query: Query, search: Optional[str]) -> Query:
    if not search:
        return query
    like = f"%{search.strip()}%"
    return query.filter(or_(Order.customer_code.ilike(like), Order.customer_name.ilike(like), Order.memo_number.ilike(like)))
