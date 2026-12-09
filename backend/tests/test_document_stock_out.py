"""Sample/Gift and Export documents: Draft -> Submitted -> Approved (stock out) -> Delivered."""
from datetime import date, timedelta
from decimal import Decimal

from app.auth import get_password_hash
from app.models import DocumentStockAllocation, Employee
from tests.test_stock_out import _consistent, _detail, _stock


def _manager(db, email, depot_id, employee_id):
    user = Employee(
        employee_id=employee_id, first_name="Depot", last_name="Manager", email=email,
        hashed_password=get_password_hash("pass1234"), role="manager", depot_id=depot_id,
        is_active=True, is_blocked=False,
    )
    db.add(user)
    db.commit()
    return user


def _login(client, email, password="pass1234"):
    token = client.post("/api/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _sample_body(depot, product, qty):
    return {
        "document_kind": "sample",
        "delivery_date": str(date.today()),
        "depot_id": depot.id,
        "recipient_name": "Dr. Rahman",
        "recipient_type": "Doctor",
        "items": [{"product_id": product.id, "quantity": str(qty)}],
    }


def _export_body(depot, product, qty, batch=None):
    line = {"product_id": product.id, "quantity": str(qty), "unit_price": "2.50"}
    if batch:
        line["batch_number"] = batch
    return {
        "delivery_date": str(date.today()),
        "depot_id": depot.id,
        "destination_country": "Malaysia",
        "port_of_loading": "Chattogram",
        "port_of_discharge": "Port Klang",
        "items": [line],
    }


def test_sample_gift_approval_issues_stock_earliest_expiry_first(client, db_session, auth_headers):
    soon = date.today() + timedelta(days=60)
    later = date.today() + timedelta(days=400)
    depot, product, header = _stock(db_session, batches=[("2001", 50, later), ("2002", 10, soon)])

    created = client.post("/api/sample-gift-deliveries", headers=auth_headers, json=_sample_body(depot, product, 25))
    assert created.status_code == 201, created.text
    doc_id = created.json()["id"]
    assert created.json()["status"] == "Draft"

    # Approving a draft is refused: it must be submitted first.
    assert client.post(f"/api/sample-gift-deliveries/{doc_id}/approve", headers=auth_headers).status_code == 409

    submitted = client.post(f"/api/sample-gift-deliveries/{doc_id}/submit", headers=auth_headers)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "Submitted"
    # A submitted document can no longer be edited.
    edit = client.put(f"/api/sample-gift-deliveries/{doc_id}", headers=auth_headers, json=_sample_body(depot, product, 5))
    assert edit.status_code == 409
    # Nothing moved before approval.
    assert Decimal(str(_detail(db_session, header, "2002").available_quantity)) == Decimal("10")

    approved = client.post(f"/api/sample-gift-deliveries/{doc_id}/approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "Approved"
    issued = sorted((a["batch_number"], Decimal(str(a["quantity"]))) for a in body["allocations"])
    assert issued == [("2001", Decimal("15")), ("2002", Decimal("10"))]
    assert Decimal(str(_detail(db_session, header, "2002").available_quantity)) == 0
    assert Decimal(str(_detail(db_session, header, "2001").available_quantity)) == Decimal("35")
    _consistent(db_session)

    # Approving twice moves nothing more.
    assert client.post(f"/api/sample-gift-deliveries/{doc_id}/approve", headers=auth_headers).status_code == 409
    assert db_session.query(DocumentStockAllocation).count() == 2

    delivered = client.post(f"/api/sample-gift-deliveries/{doc_id}/deliver", headers=auth_headers)
    assert delivered.status_code == 200 and delivered.json()["status"] == "Delivered"


def test_export_uses_the_chosen_batch_and_refuses_a_shortfall(client, db_session, auth_headers):
    expiry = date.today() + timedelta(days=300)
    depot, product, header = _stock(db_session, batches=[("3001", 5, expiry), ("3002", 40, expiry + timedelta(days=30))])

    short = client.post("/api/export-deliveries", headers=auth_headers, json=_export_body(depot, product, 10, batch="3001"))
    assert short.status_code == 201, short.text
    short_id = short.json()["id"]
    client.post(f"/api/export-deliveries/{short_id}/submit", headers=auth_headers)
    refused = client.post(f"/api/export-deliveries/{short_id}/approve", headers=auth_headers)
    assert refused.status_code == 400
    assert "short by 5" in refused.json()["detail"]
    # All or nothing: still Submitted, no stock moved.
    assert client.get(f"/api/export-deliveries/{short_id}", headers=auth_headers).json()["status"] == "Submitted"
    assert Decimal(str(_detail(db_session, header, "3001").available_quantity)) == Decimal("5")

    ok = client.post("/api/export-deliveries", headers=auth_headers, json=_export_body(depot, product, 12, batch="3002"))
    ok_id = ok.json()["id"]
    client.post(f"/api/export-deliveries/{ok_id}/submit", headers=auth_headers)
    approved = client.post(f"/api/export-deliveries/{ok_id}/approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    assert [(a["batch_number"], Decimal(str(a["quantity"]))) for a in approved.json()["allocations"]] == [("3002", Decimal("12"))]
    assert Decimal(str(_detail(db_session, header, "3001").available_quantity)) == Decimal("5")
    _consistent(db_session)


def test_a_manager_cannot_approve_their_own_document(client, db_session, auth_headers):
    depot, product, _ = _stock(db_session, batches=[("4001", 30, date.today() + timedelta(days=200))])
    _manager(db_session, "mgr.one@test.com", depot.id, "MGR-1")
    _manager(db_session, "mgr.two@test.com", depot.id, "MGR-2")
    one = _login(client, "mgr.one@test.com")
    two = _login(client, "mgr.two@test.com")

    created = client.post("/api/sample-gift-deliveries", headers=one, json=_sample_body(depot, product, 3))
    assert created.status_code == 201, created.text
    doc_id = created.json()["id"]
    assert client.post(f"/api/sample-gift-deliveries/{doc_id}/submit", headers=one).status_code == 200
    own = client.post(f"/api/sample-gift-deliveries/{doc_id}/approve", headers=one)
    assert own.status_code == 403
    other = client.post(f"/api/sample-gift-deliveries/{doc_id}/approve", headers=two)
    assert other.status_code == 200, other.text


def test_reject_and_cancel_need_a_reason_and_move_no_stock(client, db_session, auth_headers):
    depot, product, header = _stock(db_session, batches=[("5001", 20, date.today() + timedelta(days=200))])

    draft = client.post("/api/sample-gift-deliveries", headers=auth_headers, json=_sample_body(depot, product, 4)).json()
    assert client.post(f"/api/sample-gift-deliveries/{draft['id']}/cancel", headers=auth_headers, json={}).status_code == 400
    cancelled = client.post(f"/api/sample-gift-deliveries/{draft['id']}/cancel", headers=auth_headers, json={"reason": "Doctor not available"})
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "Cancelled"
    assert cancelled.json()["close_reason"] == "Doctor not available"

    second = client.post("/api/sample-gift-deliveries", headers=auth_headers, json=_sample_body(depot, product, 4)).json()
    client.post(f"/api/sample-gift-deliveries/{second['id']}/submit", headers=auth_headers)
    # A submitted document is rejected, not cancelled.
    assert client.post(f"/api/sample-gift-deliveries/{second['id']}/cancel", headers=auth_headers, json={"reason": "x"}).status_code == 409
    rejected = client.post(f"/api/sample-gift-deliveries/{second['id']}/reject", headers=auth_headers, json={"reason": "Wrong product"})
    assert rejected.status_code == 200 and rejected.json()["status"] == "Rejected"
    assert Decimal(str(_detail(db_session, header, "5001").available_quantity)) == Decimal("20")
