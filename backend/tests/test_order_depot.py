"""Which depot a new order belongs to (orders._resolve_order_depot)."""
import pytest
from fastapi import HTTPException

from app.models import Depot, Employee, Route
from app.routers.orders import _resolve_order_depot


def _setup(db):
    dhaka = Depot(name="Dhaka", code="DEP-D", city="Dhaka")
    ctg = Depot(name="Chattogram", code="DEP-C", city="Chattogram")
    db.add_all([dhaka, ctg])
    db.flush()
    db.add_all([Route(route_id="DHK-01", name="Dhaka South", depot_id=dhaka.id), Route(route_id="CTG-01", name="Ctg City", depot_id=ctg.id)])
    db.flush()
    return dhaka, ctg


def test_admin_without_depot_gets_the_route_depot(db_session, admin_user):
    dhaka, ctg = _setup(db_session)
    assert admin_user.depot_id is None
    assert _resolve_order_depot(db_session, admin_user, None, "CTG-01").id == ctg.id
    assert _resolve_order_depot(db_session, admin_user, None, "DHK-01").id == dhaka.id


def test_a_chosen_depot_wins_over_the_route(db_session, admin_user):
    dhaka, _ = _setup(db_session)
    assert _resolve_order_depot(db_session, admin_user, "DEP-D", "CTG-01").id == dhaka.id


def test_no_depot_and_unknown_route_is_refused(db_session, admin_user):
    _setup(db_session)
    with pytest.raises(HTTPException) as err:
        _resolve_order_depot(db_session, admin_user, None, "NOPE")
    assert err.value.status_code == 400


def test_depot_user_keeps_own_depot(db_session):
    dhaka, _ = _setup(db_session)
    user = Employee(employee_id="EMP-X", email="x@test.com", first_name="X", role="user", depot_id=dhaka.id, is_active=True)
    db_session.add(user)
    db_session.flush()
    assert _resolve_order_depot(db_session, user, None, "CTG-01").id == dhaka.id


# --- Lines without a batch ("Auto"): validation fills them from the depot's earliest-expiry stock.
from datetime import date, timedelta
from decimal import Decimal

from app.models import Product, ProductItemStock, ProductItemStockDetail
from app.routers.orders import _check_auto_batch_stock


def _stock(db, depot, product, batch, qty, expiry, status="Unrestricted"):
    header = db.query(ProductItemStock).filter_by(product_id=product.id, depot_id=depot.id).first()
    if not header:
        header = ProductItemStock(product_id=product.id, product_code=product.code, sku_code=product.sku, depot_id=depot.id, stock_qty=Decimal("0"))
        db.add(header)
        db.flush()
    db.add(ProductItemStockDetail(item_code=header.id, batch_no=batch, quantity=Decimal(qty), available_quantity=Decimal(qty),
                                  reserved_quantity=Decimal("0"), status=status, expiry_date=expiry))
    db.flush()


def test_auto_batch_counts_unexpired_sellable_stock_of_the_depot_only(db_session):
    dhaka, ctg = _setup(db_session)
    product = Product(name="Napa", code="0500109", sku="SKU-0500109", is_active=True, base_price=1)
    db_session.add(product)
    db_session.flush()
    today = date.today()
    _stock(db_session, dhaka, product, "1001", "30", today + timedelta(days=100))
    _stock(db_session, dhaka, product, "1002", "20", today + timedelta(days=300))
    _stock(db_session, dhaka, product, "1003", "500", today - timedelta(days=1))           # expired
    _stock(db_session, dhaka, product, "1004", "500", today + timedelta(days=100), "Blocked")  # not sellable
    _stock(db_session, ctg, product, "2001", "500", today + timedelta(days=100))           # other depot

    _check_auto_batch_stock(db_session, dhaka, "0500109", Decimal("50"), today)  # 30 + 20 across batches: fine
    with pytest.raises(HTTPException) as err:
        _check_auto_batch_stock(db_session, dhaka, "0500109", Decimal("51"), today)
    assert err.value.status_code == 400
    assert "Only 50" in err.value.detail
