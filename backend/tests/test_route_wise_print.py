"""Print Memos & Assign: reprinting a memo, and the "loaded today" count. SQLite session."""
from app.core.business_date import business_today
from app.models import Order
from app.services.status_service import Delivery
from tests.test_delivery_approval import _ready_order


def _printed_memo(db):
    _depot, _product, _header, _detail, _ledger, order, _item, _alloc = _ready_order(db)
    order = db.get(Order, order.id)
    order.loaded = False
    order.loading_number = None
    order.assigned_to = None
    order.validated = True
    order.printed = True
    order.delivery_status = Delivery.MEMO_PRINTED
    db.commit()
    return order


def test_a_printed_memo_is_not_printed_again_without_reprint(client, db_session, auth_headers):
    order = _printed_memo(db_session)
    response = client.post("/api/orders/route-wise/print", json={"order_ids": [order.id]}, headers=auth_headers)
    assert response.status_code == 404


def test_reprint_gives_a_fresh_copy_of_a_printed_memo(client, db_session, auth_headers):
    order = _printed_memo(db_session)
    response = client.post(
        "/api/orders/route-wise/print", json={"order_ids": [order.id], "reprint": True}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    db_session.expire_all()
    assert db_session.get(Order, order.id).printed is True


def test_reprint_refuses_a_memo_never_printed(client, db_session, auth_headers):
    order = _printed_memo(db_session)
    order.printed = False
    order.delivery_status = Delivery.VALIDATED
    db_session.commit()
    response = client.post(
        "/api/orders/route-wise/print", json={"order_ids": [order.id], "reprint": True}, headers=auth_headers
    )
    assert response.status_code == 404
    assert "Print them first" in response.json()["detail"]


def test_route_stats_count_memos_loaded_today(client, db_session, auth_headers):
    from app.models import Route

    _depot, _product, _header, _detail, _ledger, order, _item, _alloc = _ready_order(db_session)
    db_session.add(Route(route_id="R1", name="Route one", status="Active"))
    order = db_session.get(Order, order.id)
    order.route_code = "R1"
    order.validated = True
    order.loading_date = business_today()
    db_session.commit()
    response = client.get("/api/orders/route-wise/all", headers=auth_headers)
    assert response.status_code == 200, response.text
    stats = next(r["stats"] for r in response.json() if r["route_code"] == "R1")
    assert stats["loaded_today"] == 1
    assert stats["loaded"] == 1


def _cash_memo(db, order, loading, approved):
    from datetime import datetime

    from app.services.status_service import Collection

    order.loading_number = loading
    order.collection_status = Collection.COLLECTED if approved else Collection.DUE
    order.collection_source = "Web"
    order.collection_approved = approved
    order.collected_amount = 100 if approved else 0
    order.delivery_approved_at = datetime.utcnow()
    order.loading_date = business_today()
    db.commit()
    return order


def test_cash_still_due_splits_loadings_to_collect_and_done(client, db_session, auth_headers):
    _d, _p, _h, _det, _l, first, _i, _a = _ready_order(db_session)
    second = Order(
        order_number="ORD-2", memo_number="10000002", depot_code=first.depot_code, customer_id="C1",
        customer_name="Chemist", pso_id="P1", pso_name="PSO", delivery_date=first.delivery_date,
        status=first.status, loaded=True,
    )
    db_session.add(second)
    db_session.flush()
    _cash_memo(db_session, db_session.get(Order, first.id), "LD-OPEN", approved=False)
    _cash_memo(db_session, second, "LD-DONE", approved=True)

    open_rows = client.get("/api/orders/remaining-cash-list?scope=open", headers=auth_headers).json()
    assert [r["loading_number"] for r in open_rows] == ["LD-OPEN"]
    # Nothing recorded yet: the full amount is proposed, but recorded stays 0
    assert open_rows[0]["recorded_amount"] == 0
    assert open_rows[0]["collected_amount"] == open_rows[0]["total_amount"]

    done_rows = client.get("/api/orders/remaining-cash-list?scope=done", headers=auth_headers).json()
    assert [r["loading_number"] for r in done_rows] == ["LD-DONE"]

    every = client.get("/api/orders/remaining-cash-list", headers=auth_headers).json()
    assert {r["loading_number"] for r in every} == {"LD-OPEN", "LD-DONE"}
    assert client.get("/api/orders/remaining-cash-list?scope=x", headers=auth_headers).status_code == 422


def test_tracker_shows_details_history_and_next_step(client, db_session, auth_headers):
    _d, _p, _h, _det, _l, order, _i, _a = _ready_order(db_session)
    order = db_session.get(Order, order.id)
    order.validated = True
    order.printed = True
    order.delivery_status = Delivery.ASSIGNED
    db_session.commit()
    response = client.get(f"/api/order-deliveries/tracking/{order.memo_number}", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["current_stage"] == "delivery"
    assert body["details"]["customer_name"] == "Chemist"
    assert body["details"]["loading_number"] == "LD-1"
    assert body["details"]["order_amount"] == 100.0
    assert body["history"][0]["text"] == "Order created"
    assert "Out for delivery" in body["next_action"]["text"]
