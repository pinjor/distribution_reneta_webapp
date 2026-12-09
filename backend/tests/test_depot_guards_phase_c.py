"""Phase C: approvals on single records stay inside the user's depot."""
from datetime import date
from decimal import Decimal

from app.auth import get_password_hash
from app.models import CollectionDeposit, Depot, DepositMethodEnum, Employee
from app.models_platform import DayEndClosing


def _person(db, email, role, depot_id, employee_id):
    person = Employee(
        employee_id=employee_id, first_name=role.title(), email=email, hashed_password=get_password_hash("pass1234"),
        role=role, depot_id=depot_id, is_active=True, is_blocked=False,
    )
    db.add(person)
    db.commit()
    return person


def _headers(client, email):
    token = client.post("/api/auth/login", json={"email": email, "password": "pass1234"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_deposit_reject_and_day_end_approval_stay_in_depot(client, db_session):
    dhaka, ctg = Depot(name="Dhaka", code="DHK"), Depot(name="Chattogram", code="CTG")
    db_session.add_all([dhaka, ctg])
    db_session.commit()
    collector = _person(db_session, "collector.dhk@test.com", "delivery", dhaka.id, "G-DEL")
    _person(db_session, "billing.dhk@test.com", "manager", dhaka.id, "G-MGR1")
    _person(db_session, "billing.ctg@test.com", "manager", ctg.id, "G-MGR2")
    deposit = CollectionDeposit(
        deposit_number="DEP-G-1", deposit_date=date.today(), collection_person_id=collector.id,
        deposit_method=list(DepositMethodEnum)[0], deposit_amount=Decimal("10"), remaining_amount=Decimal("0"),
        total_collection_amount=Decimal("10"), transaction_number="TX-G-1", approved=False, rejected=False,
    )
    closing = DayEndClosing(depot_id=dhaka.id, closing_date=date.today(), status="PENDING")
    db_session.add_all([deposit, closing])
    db_session.commit()

    other = _headers(client, "billing.ctg@test.com")
    assert client.post(f"/api/billing/deposits/{deposit.id}/reject", headers=other).status_code == 404
    assert client.post(f"/api/reconciliation/day-end-closing/{closing.id}/approve", headers=other).status_code == 404

    own = _headers(client, "billing.dhk@test.com")
    assert client.post(f"/api/billing/deposits/{deposit.id}/reject", headers=own).status_code == 200
    assert client.post(f"/api/reconciliation/day-end-closing/{closing.id}/approve", headers=own).status_code == 200


def test_company_catalogue_is_head_office_only(client, db_session, auth_headers):
    """Products, prices, units, packaging, companies and vendors: admin only (2026-12-09)."""
    dhaka = Depot(name="Dhaka", code="DHK")
    db_session.add(dhaka)
    db_session.commit()
    _person(db_session, "mgr.cat@test.com", "manager", dhaka.id, "G-CAT")
    manager = _headers(client, "mgr.cat@test.com")
    for path, body in (
        ("/api/products/", {"name": "Napa", "code": "P-CAT-1", "sku": "P-CAT-1"}),
        ("/api/vendors/", {"name": "Vendor"}),
        ("/api/companies/", {"name": "Co", "code": "CO-CAT"}),
        ("/api/uoms/", {"name": "Box", "code": "BOX"}),
    ):
        assert client.post(path, headers=manager, json=body).status_code == 403, path
    # Reading the catalogue stays open, and depot-level data stays with the manager.
    assert client.get("/api/products/", headers=manager).status_code == 200
    route = client.post("/api/routes/", headers=manager, json={"route_id": "R-CAT", "name": "Lalbagh", "depot_id": dhaka.id})
    assert route.status_code == 201, route.text
