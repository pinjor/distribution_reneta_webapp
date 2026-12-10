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
