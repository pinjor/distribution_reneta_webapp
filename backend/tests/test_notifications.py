"""Header notifications: live, role-scoped and depot-scoped."""
from datetime import date, timedelta

from app.auth import get_password_hash
from app.models import Depot, Employee, StockAdjustment
from tests.test_document_stock_out import _sample_body
from tests.test_stock_out import _stock


def _person(db, email, role, depot_id, employee_id):
    db.add(Employee(
        employee_id=employee_id, first_name=role.title(), email=email, hashed_password=get_password_hash("pass1234"),
        role=role, depot_id=depot_id, is_active=True, is_blocked=False,
    ))
    db.commit()


def _items(client, email):
    token = client.post("/api/auth/login", json={"email": email, "password": "pass1234"}).json()["access_token"]
    resp = client.get("/api/dashboard/notifications", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200, resp.text
    return {item["id"]: item for item in resp.json()["items"]}


def test_notifications_follow_role_and_depot(client, db_session, auth_headers):
    depot, product, _ = _stock(db_session, batches=[("6001", 10, date.today() + timedelta(days=3))])
    other = Depot(name="Other", code="OTH")
    db_session.add(other)
    db_session.flush()
    db_session.add(StockAdjustment(adjustment_number="ADJ-T-1", adjustment_date=date.today(), depot_id=depot.id,
                                   adjustment_type="Found", status="Pending"))
    db_session.commit()
    doc = client.post("/api/sample-gift-deliveries", headers=auth_headers, json=_sample_body(depot, product, 2)).json()
    client.post(f"/api/sample-gift-deliveries/{doc['id']}/submit", headers=auth_headers)

    _person(db_session, "mgr.here@test.com", "manager", depot.id, "N-MGR")
    _person(db_session, "mgr.other@test.com", "manager", other.id, "N-MGR2")
    _person(db_session, "billing.here@test.com", "billing", depot.id, "N-BIL")

    manager = _items(client, "mgr.here@test.com")
    assert manager["expiry"]["count"] == 1
    assert manager["adjustments"]["count"] == 1
    assert manager["sample-gift"]["count"] == 1
    assert manager["sample-gift"]["path"] == "/delivery/sample-gift"

    # Another depot's manager sees none of this depot's work.
    assert not {"expiry", "adjustments", "sample-gift"} & set(_items(client, "mgr.other@test.com"))

    # Billing cannot approve stock, so stock approvals are not shown to them.
    assert not {"adjustments", "sample-gift"} & set(_items(client, "billing.here@test.com"))
