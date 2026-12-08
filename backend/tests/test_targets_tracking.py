"""Performance targets (web + app) and the delivery tracking map."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.core.business_date import business_today
from app.models import DeliveryLocation, Order
from app.services import collection_service, performance_service
from tests.test_delivery_approval import _approve
from tests.test_phase5 import _delivery_user, _login, _my_order


def _month() -> str:
    return business_today().strftime("%Y-%m")


def test_targets_set_on_web_and_compared_with_actuals(client, db_session, auth_headers, user_auth_headers):
    da = _delivery_user(db_session)
    order = _my_order(db_session, da)[5]

    # Only people with performance.write can set targets; only delivery persons get them.
    body = {"employee_id": da.id, "month": _month(), "target_deliveries": 20, "target_collections": 15, "target_amount": "5000"}
    assert client.put("/api/performance/targets", headers=user_auth_headers, json=body).status_code == 403
    assert client.put("/api/performance/targets", headers=auth_headers, json={**body, "target_collections": 25}).status_code == 400
    assert client.put("/api/performance/targets", headers=auth_headers, json={**body, "employee_id": 1}).status_code == 404
    saved = client.put("/api/performance/targets", headers=auth_headers, json=body)
    assert saved.status_code == 200, saved.text
    # Saving again updates the same row.
    again = client.put("/api/performance/targets", headers=auth_headers, json={**body, "target_deliveries": 22})
    assert again.json()["id"] == saved.json()["id"]

    assert _approve(client, auth_headers, "LD-1", "10000001", 10, 0).status_code == 200
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    collection_service.add_collection(db_session, order, Decimal("100"), None, collection_person_id=da.id)
    db_session.commit()

    rows = client.get(f"/api/performance/targets?month={_month()}", headers=auth_headers).json()["data"]
    row = next(r for r in rows if r["employee_id"] == da.id)
    assert row["target_deliveries"] == 22 and row["target_collections"] == 15
    assert float(row["target_amount"]) == 5000.0
    assert row["actual_deliveries"] == 1 and row["actual_collections"] == 1
    assert float(row["actual_amount"]) == 100.0

    # The delivery person sees the same in the app.
    headers = _login(client)
    mine = client.get("/api/mobile/me/performance", headers=headers).json()
    assert mine["has_target"] is True
    assert mine["target_deliveries"] == 22 and mine["actual_deliveries"] == 1
    assert float(mine["actual_amount"]) == 100.0


def test_targets_are_pro_rated_for_a_date_range(db_session):
    da = _delivery_user(db_session)
    from app.models import PerformanceTarget

    db_session.add(PerformanceTarget(
        employee_id=da.id, month=date(2026, 11, 1), target_deliveries=30, target_collections=30, target_amount=Decimal("3000"),
    ))
    db_session.commit()
    s = performance_service.summary(db_session, da.id, date(2026, 11, 1), date(2026, 11, 15))
    assert s["target_deliveries"] == 15 and s["target_amount"] == Decimal("1500.00")
    none = performance_service.summary(db_session, da.id, date(2026, 10, 1), date(2026, 10, 31))
    assert none["has_target"] is False and none["target_deliveries"] == 0


def test_app_positions_and_check_in_show_on_the_tracking_map(client, db_session, auth_headers, user_auth_headers):
    da = _delivery_user(db_session)
    order = _my_order(db_session, da)[5]
    headers = _login(client)

    first = client.post("/api/mobile/me/location", headers=headers, json={"latitude": 23.81, "longitude": 90.41, "accuracy": 12})
    assert first.json() == {"recorded": True}
    # Too soon after the last one: ignored.
    assert client.post("/api/mobile/me/location", headers=headers, json={"latitude": 23.82, "longitude": 90.42}).json() == {"recorded": False}
    assert client.post("/api/mobile/me/location", headers=headers, json={"latitude": 123, "longitude": 90}).status_code == 422

    checked = client.post(f"/api/mobile/me/memos/{order.id}/check-in", headers=headers, json={"latitude": 23.83, "longitude": 90.43})
    assert checked.status_code == 200, checked.text

    live = client.get("/api/tracking/live", headers=auth_headers).json()["data"]
    me = next(r for r in live if r["employee_id"] == da.id)
    assert me["online"] is True
    assert me["position"]["source"] == "check_in" and me["position"]["latitude"] == 23.83

    trail = client.get(f"/api/tracking/trail/{da.id}", headers=auth_headers).json()
    assert [p["source"] for p in trail["points"]] == ["app", "check_in"]
    assert trail["stops"][0]["memo_number"] == "10000001"

    # Order desk users do not see the map; the delivery person cannot see others.
    assert client.get("/api/tracking/live", headers=user_auth_headers).status_code == 403
    assert client.get("/api/tracking/live", headers=headers).status_code == 403


def test_old_positions_are_offline(client, db_session, auth_headers):
    da = _delivery_user(db_session)
    db_session.add(DeliveryLocation(
        employee_id=da.id, latitude=Decimal("23.8"), longitude=Decimal("90.4"), source="app",
        recorded_at=datetime.utcnow() - timedelta(minutes=15),
    ))
    db_session.commit()
    live = client.get("/api/tracking/live", headers=auth_headers).json()["data"]
    me = next(r for r in live if r["employee_id"] == da.id)
    assert me["position"] is not None and me["online"] is False
