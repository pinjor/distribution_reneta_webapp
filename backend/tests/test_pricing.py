"""Pricing rule BR-PRICE: paid qty x unit price x (1 - discount%); free goods never charged; no VAT."""
from decimal import Decimal
from types import SimpleNamespace as Item

from app.services import pricing_service as pricing


def test_free_goods_are_not_charged():
    item = Item(quantity=Decimal("10"), free_goods=Decimal("2"), total_quantity=Decimal("12"),
                unit_price=Decimal("25.50"), trade_price=Decimal("25.50"), discount_percent=Decimal("0"))
    assert pricing.line_amount(item) == Decimal("255.00")
    assert pricing.total_quantity_of(item) == Decimal("12")


def test_discount_and_rounding_half_up():
    item = Item(quantity=Decimal("3"), free_goods=0, total_quantity=Decimal("3"),
                unit_price=Decimal("33.33"), trade_price=Decimal("33.33"), discount_percent=Decimal("2.5"))
    # 3 * 33.33 * 0.975 = 97.49025 -> 97.49
    assert pricing.line_amount(item) == Decimal("97.49")


def test_unit_price_falls_back_to_trade_price_and_discount_is_clamped():
    item = Item(quantity=Decimal("2"), free_goods=0, total_quantity=None,
                unit_price=None, trade_price=Decimal("10"), discount_percent=Decimal("150"))
    assert pricing.line_amount(item) == Decimal("0.00")
    item.discount_percent = Decimal("-5")
    assert pricing.line_amount(item) == Decimal("20.00")


def test_unselected_lines_are_not_billed():
    a = Item(quantity=Decimal("1"), free_goods=0, total_quantity=1, unit_price=Decimal("100"),
             trade_price=Decimal("100"), discount_percent=0, selected=True)
    b = Item(quantity=Decimal("5"), free_goods=0, total_quantity=5, unit_price=Decimal("100"),
             trade_price=Decimal("100"), discount_percent=0, selected=False)
    order = Item(items=[a, b])
    assert pricing.order_amount(order) == Decimal("100.00")
    assert pricing.order_quantity(order) == Decimal("1")


def test_partial_delivery_amount():
    item = Item(quantity=Decimal("10"), free_goods=Decimal("1"), total_quantity=Decimal("11"),
                unit_price=Decimal("12.00"), trade_price=Decimal("12.00"), discount_percent=Decimal("10"))
    assert pricing.line_amount(item, paid_quantity=Decimal("4")) == Decimal("43.20")


def test_legacy_rows_without_quantity_use_total_minus_free():
    item = Item(quantity=None, free_goods=Decimal("2"), total_quantity=Decimal("12"),
                unit_price=Decimal("5"), trade_price=Decimal("5"), discount_percent=0)
    assert pricing.line_amount(item) == Decimal("50.00")
