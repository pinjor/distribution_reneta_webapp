"""Phase 4 WEB-01: sample/gift and export deliveries issue stock with no sale. SQLite session."""
from datetime import date, timedelta
from decimal import Decimal

from app.auth import get_password_hash
from app.models import (
    Depot, Employee, Product, ProductItemStock, ProductItemStockDetail, StockLedger, StockOutDelivery,
)
from app.services import stock_consistency_service


def _stock(db, *, batches, depot_code="107", product_code="M04000123"):
    """One product in one depot with the given batches: [(batch_no, qty, expiry_date)]."""
    depot = Depot(name=f"Depot {depot_code}", code=depot_code)
    product = Product(name="Omeprazole", code=product_code, sku=f"SKU-{product_code}", is_active=True, base_price=10)
    db.add_all([depot, product])
    db.flush()
    total = sum(Decimal(str(q)) for _, q, _ in batches)
    header = ProductItemStock(
        product_id=product.id, product_code=product.code, sku_code=product.sku, depot_id=depot.id,
        stock_qty=total, gross_stock_receive=total, issue=Decimal("0"),
    )
    db.add(header)
    db.flush()
    for batch_no, qty, expiry in batches:
        qty = Decimal(str(qty))
        db.add(ProductItemStockDetail(
            item_code=header.id, batch_no=batch_no, quantity=qty, available_quantity=qty,
            reserved_quantity=Decimal("0"), status="Unrestricted", expiry_date=expiry,
        ))
        db.add(StockLedger(
            product_id=product.id, depot_id=depot.id, batch=batch_no, quantity=qty,
            available_quantity=qty, reserved_quantity=Decimal("0"),
        ))
    db.commit()
    return depot, product, header


def _sample(client, headers, depot, product, qty, **extra):
    body = {
        "delivery_type": "sample_gift",
        "delivery_date": str(date.today()),
        "depot_id": depot.id,
        "recipient_name": "Dr. Rahman",
        "recipient_type": "Doctor",
        "items": [{"product_id": product.id, "quantity": qty, **extra}],
    }
    return client.post("/api/stock-out", headers=headers, json=body)


def _detail(db, header, batch_no):
    db.expire_all()
    return db.query(ProductItemStockDetail).filter(
        ProductItemStockDetail.item_code == header.id, ProductItemStockDetail.batch_no == batch_no
    ).one()


def _consistent(db):
    report = stock_consistency_service.check(db)
    assert report["ok"], report["issues"]


def test_sample_gift_approval_issues_earliest_expiry_first_and_splits(client, db_session, auth_headers):
    soon = date.today() + timedelta(days=60)
    later = date.today() + timedelta(days=400)
    depot, product, header = _stock(db_session, batches=[("B-LATE", 50, later), ("B-SOON", 10, soon)])

    created = _sample(client, auth_headers, depot, product, 25)
    assert created.status_code == 201, created.text
    doc = created.json()
    assert doc["status"] == "Pending"
    assert doc["delivery_number"].startswith("SG-")
    # Creating moves no stock.
    assert Decimal(str(_detail(db_session, header, "B-SOON").available_quantity)) == Decimal("10")

    approved = client.post(f"/api/stock-out/{doc['id']}/approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "Dispatched"
    lines = sorted((i["batch_number"], Decimal(str(i["quantity"]))) for i in body["items"])
    assert lines == [("B-LATE", Decimal("15")), ("B-SOON", Decimal("10"))]
    assert Decimal(str(body["total_quantity"])) == Decimal("25")

    soon_row = _detail(db_session, header, "B-SOON")
    late_row = _detail(db_session, header, "B-LATE")
    assert Decimal(str(soon_row.quantity)) == 0 and Decimal(str(soon_row.available_quantity)) == 0
    assert Decimal(str(late_row.quantity)) == Decimal("35")
    db_session.refresh(header)
    assert Decimal(str(header.stock_qty)) == Decimal("35")
    assert Decimal(str(header.issue)) == Decimal("25")
    _consistent(db_session)

    again = client.post(f"/api/stock-out/{doc['id']}/approve", headers=auth_headers)
    assert again.status_code == 400
    assert Decimal(str(_detail(db_session, header, "B-LATE").quantity)) == Decimal("35")

    delivered = client.post(f"/api/stock-out/{doc['id']}/deliver", headers=auth_headers)
    assert delivered.status_code == 200 and delivered.json()["status"] == "Delivered"


def test_expired_batches_are_never_issued_and_shortfall_moves_nothing(client, db_session, auth_headers):
    expired = date.today() - timedelta(days=1)
    good = date.today() + timedelta(days=300)
    depot, product, header = _stock(db_session, batches=[("B-OLD", 100, expired), ("B-OK", 5, good)])

    doc = _sample(client, auth_headers, depot, product, 8).json()
    response = client.post(f"/api/stock-out/{doc['id']}/approve", headers=auth_headers)
    assert response.status_code == 400
    assert "short by 3" in response.json()["detail"]
    assert Decimal(str(_detail(db_session, header, "B-OK").quantity)) == Decimal("5")
    assert Decimal(str(_detail(db_session, header, "B-OLD").quantity)) == Decimal("100")
    assert db_session.get(StockOutDelivery, doc["id"]).status == "Pending"

    named = _sample(client, auth_headers, depot, product, 1, batch_number="B-OLD").json()
    response = client.post(f"/api/stock-out/{named['id']}/approve", headers=auth_headers)
    assert response.status_code == 400
    assert "expires" in response.json()["detail"]
    _consistent(db_session)


def test_export_uses_the_named_batch_and_values_lines(client, db_session, auth_headers):
    good = date.today() + timedelta(days=300)
    depot, product, header = _stock(db_session, batches=[("B-A", 40, good), ("B-B", 40, good + timedelta(days=30))])
    body = {
        "delivery_type": "EXPORT",
        "delivery_date": str(date.today()),
        "depot_id": depot.id,
        "destination_country": "Nepal",
        "port_of_loading": "Benapole",
        "port_of_discharge": "Birgunj",
        "items": [{"product_id": product.id, "quantity": 12, "batch_number": "B-B", "unit_price": 2.5}],
    }
    created = client.post("/api/stock-out", headers=auth_headers, json=body)
    assert created.status_code == 201, created.text
    doc = created.json()
    assert doc["delivery_number"].startswith("EX-")
    assert Decimal(str(doc["total_value"])) == Decimal("30.00")

    approved = client.post(f"/api/stock-out/{doc['id']}/approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "Shipped"
    assert Decimal(str(_detail(db_session, header, "B-B").quantity)) == Decimal("28")
    assert Decimal(str(_detail(db_session, header, "B-A").quantity)) == Decimal("40")
    _consistent(db_session)

    missing = dict(body, port_of_discharge="")
    assert client.post("/api/stock-out", headers=auth_headers, json=missing).status_code == 400


def test_cancel_needs_reason_and_only_pending(client, db_session, auth_headers):
    depot, product, _header = _stock(db_session, batches=[("B1", 10, date.today() + timedelta(days=200))])
    doc = _sample(client, auth_headers, depot, product, 2).json()
    assert client.post(f"/api/stock-out/{doc['id']}/cancel", headers=auth_headers, json={"reason": " "}).status_code == 400
    cancelled = client.post(f"/api/stock-out/{doc['id']}/cancel", headers=auth_headers, json={"reason": "Doctor left"})
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "Cancelled"
    assert client.post(f"/api/stock-out/{doc['id']}/approve", headers=auth_headers).status_code == 400

    approved_doc = _sample(client, auth_headers, depot, product, 2).json()
    client.post(f"/api/stock-out/{approved_doc['id']}/approve", headers=auth_headers)
    late = client.post(f"/api/stock-out/{approved_doc['id']}/cancel", headers=auth_headers, json={"reason": "x"})
    assert late.status_code == 400


def test_list_is_depot_scoped_and_typed(client, db_session, auth_headers):
    depot, product, _ = _stock(db_session, batches=[("B1", 10, date.today() + timedelta(days=200))])
    other, other_product, _ = _stock(
        db_session, batches=[("B2", 10, date.today() + timedelta(days=200))], depot_code="108", product_code="M04000999",
    )
    mine = _sample(client, auth_headers, depot, product, 1).json()
    theirs = _sample(client, auth_headers, other, other_product, 1).json()

    clerk = Employee(
        employee_id="WH001", first_name="Ware", last_name="House", email="wh@test.com",
        hashed_password=get_password_hash("wh123"), role="warehouse", is_active=True, is_blocked=False,
        depot_id=depot.id,
    )
    db_session.add(clerk)
    db_session.commit()
    token = client.post("/api/auth/login", json={"email": "wh@test.com", "password": "wh123", "remember_me": False}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    listed = client.get("/api/stock-out", headers=headers, params={"delivery_type": "SAMPLE_GIFT"})
    assert listed.status_code == 200, listed.text
    ids = [row["id"] for row in listed.json()["data"]]
    assert mine["id"] in ids and theirs["id"] not in ids
    assert client.get(f"/api/stock-out/{theirs['id']}", headers=headers).status_code == 404
    assert client.get("/api/stock-out", headers=headers, params={"delivery_type": "EXPORT"}).json()["total"] == 0

    # Warehouse can create (for its own depot only) but cannot approve.
    assert _sample(client, headers, other, other_product, 1).status_code == 403
    own = _sample(client, headers, depot, product, 1)
    assert own.status_code == 201, own.text
    assert client.post(f"/api/stock-out/{own.json()['id']}/approve", headers=headers).status_code == 403
