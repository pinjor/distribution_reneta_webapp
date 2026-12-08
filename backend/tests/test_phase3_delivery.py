"""Phase 3: partial / postponed / not-delivered delivery approval and verified returns. SQLite session."""
from decimal import Decimal
from types import SimpleNamespace

from app.models import Order, OrderItem, ProductItemStock, ProductItemStockDetail, StockLedger
from app.models_platform import DeliveryAllocationOutcome, OrderBatchAllocation, ReturnVerification
from app.services import pricing_service, stock_consistency_service
from app.services.status_service import Collection, Delivery, StatusTransitionService, collection_code, delivery_code
from tests.test_delivery_approval import _approve, _ready_order


def _approve_items(client, headers, loading, memo, lines, **extra):
    return client.post(
        "/api/orders/assigned/approve-delivery",
        headers=headers,
        json={"loading_number": loading, "memos": [{"memo_number": memo, "items": lines, **extra}]},
    )


def _balances(db, detail_id, header_id, ledger_id):
    db.expire_all()
    detail = db.get(ProductItemStockDetail, detail_id)
    return (
        Decimal(str(detail.quantity)),
        Decimal(str(detail.available_quantity)),
        Decimal(str(detail.reserved_quantity)),
        Decimal(str(db.get(ProductItemStock, header_id).stock_qty)),
        Decimal(str(db.get(StockLedger, ledger_id).quantity)),
    )


def _consistent(db):
    report = stock_consistency_service.check(db)
    assert report["ok"], report["issues"]


def test_partial_delivery_issues_delivered_and_holds_the_rest(client, db_session, auth_headers):
    _depot, _product, header, detail, ledger, order, item, _alloc = _ready_order(db_session, qty="100")
    response = _approve_items(client, auth_headers, "LD-1", "10000001", [{"order_item_id": item.id, "delivered_quantity": 70}])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["orders_moved_to_collection"] == ["10000001"]
    assert body["returns_pending"] == 1

    # 70 left the depot for good; 30 is still held (reserved) until the return is counted.
    assert _balances(db_session, detail.id, header.id, ledger.id) == (
        Decimal("30"), Decimal("0"), Decimal("30"), Decimal("30"), Decimal("30"),
    )
    order = db_session.get(Order, order.id)
    assert delivery_code(order) == Delivery.PARTIALLY_DELIVERED
    assert collection_code(order) == Collection.DUE
    assert order.delivery_approved_at is not None
    assert Decimal(str(order.pending_amount)) == Decimal("700.00")  # 70 x 10, not the 1000 memo value
    assert Decimal(str(db_session.get(OrderItem, item.id).delivered_quantity)) == Decimal("70")
    statuses = sorted(
        (a.allocation_status, Decimal(str(a.allocated_qty)))
        for a in db_session.query(OrderBatchAllocation).filter(OrderBatchAllocation.order_id == order.id)
    )
    assert statuses == [("ISSUED", Decimal("70")), ("RETURN_PENDING", Decimal("30"))]
    outcome = db_session.query(DeliveryAllocationOutcome).filter(DeliveryAllocationOutcome.order_id == order.id).one()
    assert (Decimal(str(outcome.delivered_quantity)), Decimal(str(outcome.undelivered_quantity))) == (Decimal("70"), Decimal("30"))
    _consistent(db_session)

    # The returns list shows the open check; verifying puts the 30 back to available stock.
    listed = client.get("/api/delivery-returns?status=REQUESTED", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert len(rows) == 1 and rows[0]["memo_number"] == "10000001" and rows[0]["loading_number"] == "LD-1"
    verified = client.post(f"/api/delivery-returns/{rows[0]['id']}/verify", headers=auth_headers, json={})
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "VERIFIED"
    assert _balances(db_session, detail.id, header.id, ledger.id) == (
        Decimal("30"), Decimal("30"), Decimal("0"), Decimal("30"), Decimal("30"),
    )
    _consistent(db_session)

    again = client.post(f"/api/delivery-returns/{rows[0]['id']}/verify", headers=auth_headers, json={})
    assert again.status_code == 409
    # Approving the same loading again changes nothing.
    repeat = _approve_items(client, auth_headers, "LD-1", "10000001", [{"order_item_id": item.id, "delivered_quantity": 70}])
    assert repeat.status_code == 400
    assert repeat.json()["detail"] == "Delivery already approved"
    assert _balances(db_session, detail.id, header.id, ledger.id)[0] == Decimal("30")


def test_partial_without_item_quantities_is_refused(client, db_session, auth_headers):
    _depot, _product, header, detail, ledger, _order, _item, _alloc = _ready_order(db_session, qty="100")
    response = _approve(client, auth_headers, "LD-1", "10000001", 70, 30)
    assert response.status_code == 400
    assert "enter the delivered quantity for each item" in response.json()["detail"]
    too_many = _approve_items(client, auth_headers, "LD-1", "10000001", [{"order_item_id": _item.id, "delivered_quantity": 101}])
    assert too_many.status_code == 400
    assert _balances(db_session, detail.id, header.id, ledger.id) == (
        Decimal("100"), Decimal("0"), Decimal("100"), Decimal("100"), Decimal("100"),
    )


def test_postponed_keeps_reservation_and_leaves_the_loading(client, db_session, auth_headers, admin_user):
    _depot, _product, header, detail, ledger, order, _item, _alloc = _ready_order(db_session, qty="100")
    response = _approve(client, auth_headers, "LD-1", "10000001", 0, 100)
    assert response.status_code == 200, response.text
    assert response.json()["postponed_memos"] == ["10000001"]
    assert response.json()["returns_pending"] == 0

    assert _balances(db_session, detail.id, header.id, ledger.id) == (
        Decimal("100"), Decimal("0"), Decimal("100"), Decimal("100"), Decimal("100"),
    )
    order = db_session.get(Order, order.id)
    assert delivery_code(order) == Delivery.POSTPONED
    assert collection_code(order) == Collection.NOT_DUE
    assert order.delivery_approved_at is None
    assert order.loading_number is None and not order.loaded and order.assigned_to is None
    # It can go on a new loading (re-attempt) and the old loading no longer holds it.
    assert StatusTransitionService.ensure_allowed(order, "ASSIGN") == Delivery.ASSIGNED
    assert _approve(client, auth_headers, "LD-1", "10000001", 0, 100).status_code == 404
    _consistent(db_session)

    # Cancelling a postponed memo gives its stock back.
    StatusTransitionService.transition(db_session, order, "CANCEL", admin_user, force=True)
    db_session.commit()
    assert _balances(db_session, detail.id, header.id, ledger.id)[1:3] == (Decimal("100"), Decimal("0"))
    _consistent(db_session)


def test_postponed_memo_redelivered_on_a_new_loading(client, db_session, auth_headers, admin_user):
    _depot, _product, header, detail, ledger, order, _item, _alloc = _ready_order(db_session, qty="10")
    assert _approve(client, auth_headers, "LD-1", "10000001", 0, 10).status_code == 200
    order = db_session.get(Order, order.id)
    StatusTransitionService.transition(db_session, order, "ASSIGN", admin_user, force=True)
    order.loaded = True
    order.loading_number = "LD-2"
    order.assigned_to = 1
    # same van as the first loading (a real vehicle row: Postgres checks the foreign key)
    db_session.commit()
    response = _approve(client, auth_headers, "LD-2", "10000001", 10, 0)
    assert response.status_code == 200, response.text
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    assert delivery_code(order) == Delivery.DELIVERED
    assert Decimal(str(order.pending_amount)) == Decimal("100.00")
    assert _balances(db_session, detail.id, header.id, ledger.id)[0] == Decimal("90")
    _consistent(db_session)


def test_not_delivered_returns_everything_after_verification(client, db_session, auth_headers):
    _depot, _product, header, detail, ledger, order, _item, _alloc = _ready_order(db_session, qty="100")
    response = client.post(
        "/api/orders/assigned/approve-delivery",
        headers=auth_headers,
        json={"loading_number": "LD-1", "memos": [{
            "memo_number": "10000001", "delivered_quantity": 0, "returned_quantity": 100,
            "outcome": "NOT_DELIVERED", "reason": "Shop closed for good",
        }]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["not_delivered_memos"] == ["10000001"]
    order = db_session.get(Order, order.id)
    assert delivery_code(order) == Delivery.NOT_DELIVERED
    assert collection_code(order) == Collection.CANCELLED
    assert Decimal(str(order.pending_amount)) == Decimal("0")
    # Still held: nothing is back on the shelf until the depot counts it.
    assert _balances(db_session, detail.id, header.id, ledger.id)[1:3] == (Decimal("0"), Decimal("100"))

    check = db_session.query(ReturnVerification).filter(ReturnVerification.order_id == order.id).one()
    bad = client.post(f"/api/delivery-returns/{check.id}/verify", headers=auth_headers, json={"received_quantity": 101})
    assert bad.status_code == 400
    # 5 units are missing: 95 go back to available, 5 are written off.
    ok = client.post(f"/api/delivery-returns/{check.id}/verify", headers=auth_headers,
                     json={"received_quantity": 95, "remarks": "5 damaged in van"})
    assert ok.status_code == 200, ok.text
    assert _balances(db_session, detail.id, header.id, ledger.id) == (
        Decimal("95"), Decimal("95"), Decimal("0"), Decimal("95"), Decimal("95"),
    )
    _consistent(db_session)


def test_market_return_is_limited_to_what_the_memo_delivered(client, db_session, auth_headers):
    depot, product, header, detail, ledger, _order, _item, _alloc = _ready_order(db_session, qty="10")
    assert _approve(client, auth_headers, "LD-1", "10000001", 10, 0).status_code == 200

    def _return(qty, number):
        created = client.post("/api/product-receipts", headers=auth_headers, json={
            "receipt_number": number, "source_type": "RETURN", "target_depot_id": depot.id,
            "iso_number": "10000001",
            "items": [{"item_code": product.code, "item_name": product.name, "batch_number": "2024001",
                       "depot_quantity": qty, "expiry_date": "2027-01-31"}],
        })
        assert created.status_code == 201, created.text
        return client.post(f"/api/product-receipts/{created.json()['id']}/approve", headers=auth_headers)

    first = _return("4", "RET-1")
    assert first.status_code == 200, first.text
    second = _return("7", "RET-2")  # only 6 of the 10 delivered are left to return
    assert second.status_code == 400
    assert "already returned 4" in second.json()["detail"]
    assert _return("6", "RET-3").status_code == 200
    assert _balances(db_session, detail.id, header.id, ledger.id)[0] == Decimal("100")
    _consistent(db_session)


def test_due_amount_charges_paid_goods_first():
    item = SimpleNamespace(quantity=Decimal("10"), free_goods=Decimal("2"), total_quantity=Decimal("12"),
                           unit_price=Decimal("10"), trade_price=None, discount_percent=Decimal("10"),
                           selected=True, delivered_quantity=None)
    order = SimpleNamespace(items=[item])
    assert pricing_service.due_amount(order) == Decimal("90.00")      # not delivered yet: full memo
    item.delivered_quantity = Decimal("12")
    assert pricing_service.due_amount(order) == Decimal("90.00")      # free goods never charged
    item.delivered_quantity = Decimal("9")
    assert pricing_service.due_amount(order) == Decimal("81.00")      # 9 paid units, no free goods earned
    item.delivered_quantity = Decimal("0")
    assert pricing_service.due_amount(order) == Decimal("0.00")
