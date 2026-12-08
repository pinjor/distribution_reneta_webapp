"""Single source of truth for order money (docs/SRS.md BR-PRICE).

Business rule (owner decision, 2026-12-06):
    line amount = paid quantity x unit price x (1 - discount% / 100)

- ``OrderItem.quantity`` is the paid quantity. ``free_goods`` are delivered on top
  (``total_quantity = quantity + free_goods``) and are never charged.
- The unit price is ``unit_price``, falling back to ``trade_price``.
- The discount is clamped to 0-100 %.
- No VAT is added.
- Lines with ``selected = False`` are not part of the memo (not validated, reserved or charged).
- Everything is ``Decimal``; amounts are rounded half-up to 2 decimals per line,
  and the order total is the sum of rounded lines (what the memo prints).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable, Optional

CENT = Decimal("0.01")
ZERO = Decimal("0")
HUNDRED = Decimal("100")


def to_decimal(value: Any, default: Decimal = ZERO) -> Decimal:
    """Convert DB/JSON values (Decimal, int, float, str, None) to Decimal without float noise."""
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


def money(value: Any) -> Decimal:
    """Round to 2 decimals, half-up (Bangladesh Taka paisa)."""
    return to_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def unit_price_of(item: Any) -> Decimal:
    price = to_decimal(getattr(item, "unit_price", None))
    if price <= ZERO:
        price = to_decimal(getattr(item, "trade_price", None))
    return max(price, ZERO)


def discount_of(item: Any) -> Decimal:
    discount = to_decimal(getattr(item, "discount_percent", None))
    return min(max(discount, ZERO), HUNDRED)


def paid_quantity_of(item: Any) -> Decimal:
    """Charged quantity of a line. Older rows may only have total_quantity; free goods are removed from it."""
    qty = getattr(item, "quantity", None)
    if qty is not None:
        return max(to_decimal(qty), ZERO)
    total = to_decimal(getattr(item, "total_quantity", None))
    free = to_decimal(getattr(item, "free_goods", None))
    return max(total - free, ZERO)


def total_quantity_of(item: Any) -> Decimal:
    """Physical quantity to pick/deliver (paid + free goods)."""
    total = getattr(item, "total_quantity", None)
    if total is not None:
        return to_decimal(total)
    return paid_quantity_of(item) + to_decimal(getattr(item, "free_goods", None))


def net_unit_price(item: Any) -> Decimal:
    """Unit price after the line discount (not rounded; for display use money())."""
    return unit_price_of(item) * (HUNDRED - discount_of(item)) / HUNDRED


def line_amount(item: Any, paid_quantity: Optional[Any] = None) -> Decimal:
    """Amount charged for a line. Pass ``paid_quantity`` to price a partial delivery."""
    qty = paid_quantity_of(item) if paid_quantity is None else max(to_decimal(paid_quantity), ZERO)
    return money(qty * net_unit_price(item))


def line_gross_amount(item: Any) -> Decimal:
    """Before discount (for invoices that show the discount separately)."""
    return money(paid_quantity_of(item) * unit_price_of(item))


def billable_items(items: Iterable[Any]) -> list:
    """Lines that belong to the memo (unselected lines are dropped)."""
    return [item for item in (items or []) if getattr(item, "selected", True) is not False]


def items_amount(items: Iterable[Any]) -> Decimal:
    return sum((line_amount(item) for item in billable_items(items)), ZERO)


def items_gross_amount(items: Iterable[Any]) -> Decimal:
    return sum((line_gross_amount(item) for item in billable_items(items)), ZERO)


def order_amount(order: Any) -> Decimal:
    """Total payable for an order (sum of its memo lines)."""
    return items_amount(getattr(order, "items", None) or [])


def delivered_paid_quantity(item: Any) -> Decimal:
    """Charged part of what was delivered on a line.

    ``OrderItem.delivered_quantity`` is set when the depot approves the delivery (None before).
    Paid goods are delivered first and free goods last, so a short delivery is charged
    ``min(delivered, paid quantity)``: free goods are only earned once the paid quantity is delivered.
    """
    delivered = getattr(item, "delivered_quantity", None)
    if delivered is None:
        return paid_quantity_of(item)
    return min(max(to_decimal(delivered), ZERO), paid_quantity_of(item))


def due_amount(order: Any) -> Decimal:
    """What the customer owes for the goods actually delivered (the memo amount if delivery is full)."""
    return sum(
        (line_amount(item, delivered_paid_quantity(item)) for item in billable_items(getattr(order, "items", None) or [])),
        ZERO,
    )


def cash_due(order: Any) -> Decimal:
    """Money owed for this memo: the delivered value less customer credit notes applied to it.

    Use this for collections, balances and cash checks; use [due_amount] for sales value.
    """
    applied = to_decimal(getattr(order, "credit_note_amount", None))
    return max(due_amount(order) - applied, ZERO)


def order_quantity(order: Any) -> Decimal:
    """Total physical quantity (paid + free) for loading/packing lists."""
    return sum((total_quantity_of(item) for item in billable_items(getattr(order, "items", None) or [])), ZERO)


def amount_for_delivered(order: Any, delivered_by_item: dict) -> Decimal:
    """Amount due if each line's delivered quantity (paid + free) were ``delivered_by_item[item.id]``.

    Same rule as ``due_amount`` (paid goods first, free goods last); used to value the delivery
    person's field report before the depot approves it.
    """
    total = ZERO
    for item in billable_items(getattr(order, "items", None) or []):
        delivered = max(to_decimal(delivered_by_item.get(item.id)), ZERO)
        total += line_amount(item, min(delivered, paid_quantity_of(item)))
    return total
