"""Central RBAC table: every protected route has a policy, and roles get what docs/SRS.md says."""
import pytest
from fastapi.routing import APIRoute

from app.auth import get_password_hash
from app.core.permissions import ASSIGNABLE_ROLES, permissions_for_role
from app.core.route_policies import AUTH, policy_for
from app.models import Employee
from main import app

PUBLIC_PREFIXES = ("/api/auth/", "/api/health")


def _protected_routes():
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if not route.path.startswith("/api/") or route.path.startswith(PUBLIC_PREFIXES):
            continue
        for method in sorted(route.methods or ()):
            yield method, route.path


def test_every_protected_route_has_a_policy():
    missing = [f"{m} {p}" for m, p in _protected_routes() if policy_for(m, p) is None]
    assert not missing, "Routes without an access policy:\n" + "\n".join(missing)


def test_policies_only_use_known_permission_codes():
    from app.core.permissions import ALL_PERMISSION_CODES

    unknown = set()
    for m, p in _protected_routes():
        required = policy_for(m, p)
        if required is None or required == AUTH:
            continue
        unknown |= set(required) - ALL_PERMISSION_CODES
    assert not unknown, f"Unknown permission codes in route policies: {sorted(unknown)}"


def test_unknown_role_has_no_permissions():
    assert permissions_for_role("hacker") == set()
    assert "delivery" in ASSIGNABLE_ROLES
    assert permissions_for_role("delivery") == {"mobile.access"}


def _make_user(db, role: str, email: str, phone: str | None = None, password: str = "secret123") -> Employee:
    user = Employee(
        employee_id=f"T-{role}-{email}",
        first_name=role.title(),
        email=email,
        phone=phone,
        hashed_password=get_password_hash(password),
        role=role,
        is_active=True,
        is_blocked=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _headers(client, identifier: str, password: str = "secret123") -> dict:
    resp = client.post("/api/auth/login", json={"email": identifier, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.parametrize(
    "role,method,path,allowed",
    [
        ("delivery", "GET", "/api/orders", False),
        ("delivery", "GET", "/api/mobile/assigned-memos", True),
        ("user", "POST", "/api/employees", False),
        ("user", "GET", "/api/orders", True),
        ("transport", "POST", "/api/billing/deposits/1/approve", False),
        ("billing", "POST", "/api/companies", False),
        ("finance", "GET", "/api/audit-logs", True),
        ("warehouse", "POST", "/api/delivery-returns/1/verify", True),
        ("user", "POST", "/api/delivery-returns/1/verify", False),
        ("billing", "POST", "/api/delivery-returns/1/verify", False),
    ],
)
def test_role_matrix_samples(client, db_session, role, method, path, allowed):
    _make_user(db_session, role, f"{role}@test.com")
    headers = _headers(client, f"{role}@test.com")
    resp = client.request(method, path, headers=headers, json={})
    if allowed:
        assert resp.status_code != 403, f"{role} should reach {method} {path}: {resp.text}"
    else:
        assert resp.status_code == 403, f"{role} must not reach {method} {path}: {resp.status_code}"


def test_signup_is_admin_only(client, db_session, auth_headers, user_auth_headers):
    body = {
        "employee_id": "EMP-NEW", "first_name": "New", "email": "new@test.com",
        "password": "longenough1", "role": "delivery", "phone": "+8801711000000",
    }
    assert client.post("/api/auth/signup", json=body).status_code == 401
    assert client.post("/api/auth/signup", json=body, headers=user_auth_headers).status_code == 403
    resp = client.post("/api/auth/signup", json=body, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["role"] == "delivery"
    assert resp.json()["phone"] == "01711000000"
    # Unknown role refused
    bad = dict(body, employee_id="EMP-BAD", email="bad@test.com", phone=None, role="superuser")
    assert client.post("/api/auth/signup", json=bad, headers=auth_headers).status_code == 400


def test_login_by_phone(client, db_session):
    _make_user(db_session, "delivery", "da@test.com", phone="01712345678")
    resp = client.post("/api/auth/login", json={"phone": "+880 1712-345678", "password": "secret123"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["user"]["role"] == "delivery"


def test_login_throttled_after_repeated_failures(client, db_session):
    _make_user(db_session, "user", "slow@test.com")
    for _ in range(5):
        assert client.post("/api/auth/login", json={"email": "slow@test.com", "password": "wrong"}).status_code == 401
    resp = client.post("/api/auth/login", json={"email": "slow@test.com", "password": "secret123"})
    assert resp.status_code == 429


def test_change_password(client, db_session):
    _make_user(db_session, "user", "cp@test.com")
    headers = _headers(client, "cp@test.com")
    bad = client.post("/api/auth/change-password", headers=headers,
                      json={"current_password": "nope", "new_password": "brandnew123"})
    assert bad.status_code == 400
    short = client.post("/api/auth/change-password", headers=headers,
                        json={"current_password": "secret123", "new_password": "short"})
    assert short.status_code == 400
    ok = client.post("/api/auth/change-password", headers=headers,
                     json={"current_password": "secret123", "new_password": "brandnew123"})
    assert ok.status_code == 200
    _headers(client, "cp@test.com", "brandnew123")


def test_admin_user_management(client, db_session, auth_headers, admin_user):
    roles = client.get("/api/employees/roles", headers=auth_headers)
    assert roles.status_code == 200
    assert {r["code"] for r in roles.json()} >= {"admin", "delivery"}

    created = client.post("/api/employees", headers=auth_headers, json={
        "employee_id": "EMP-DA1", "first_name": "Rahim", "phone": "01811111111",
        "role": "delivery", "password": "delivery123",
    })
    assert created.status_code == 200, created.text
    emp_id = created.json()["id"]
    assert "password" not in created.json() and "hashed_password" not in created.json()

    dup = client.post("/api/employees", headers=auth_headers, json={
        "employee_id": "EMP-DA2", "first_name": "Karim", "phone": "+8801811111111",
    })
    assert dup.status_code == 400

    reset = client.post(f"/api/employees/{emp_id}/set-password", headers=auth_headers,
                        json={"new_password": "another123"})
    assert reset.status_code == 200
    _headers(client, "01811111111", "another123")

    # Admin cannot lock themselves out
    me = client.put(f"/api/employees/{admin_user.id}", headers=auth_headers, json={
        "employee_id": admin_user.employee_id, "first_name": "Admin", "is_active": False,
    })
    assert me.status_code == 400

    # Delete deactivates
    assert client.delete(f"/api/employees/{emp_id}", headers=auth_headers).status_code == 200
    assert client.get(f"/api/employees/{emp_id}", headers=auth_headers).json()["is_active"] is False


def test_server_errors_do_not_leak_details(client, auth_headers):
    from fastapi import HTTPException

    @app.get("/api/__boom_test")
    def _boom():
        raise HTTPException(status_code=500, detail="psycopg2 secret detail")

    try:
        resp = client.get("/api/__boom_test")
        assert resp.status_code == 500
        assert "psycopg2" not in resp.text
        assert "error_id" in resp.json()
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/__boom_test"]
