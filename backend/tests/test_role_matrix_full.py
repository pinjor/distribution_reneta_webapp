"""Every protected endpoint refuses every role that lacks its permission (the whole RBAC table).

The route policy runs before the endpoint, so an unknown id or an empty body is fine:
a role without the permission must get 403 whatever the input.
"""
import re

from fastapi.routing import APIRoute

from app.auth import get_password_hash
from app.core.permissions import ASSIGNABLE_ROLES, permissions_for_role
from app.core.route_policies import AUTH, policy_for
from app.models import Employee
from main import app

PUBLIC_PREFIXES = ("/api/auth/", "/api/health")


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def _routes():
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        if route.path.startswith(PUBLIC_PREFIXES):
            continue
        for method in sorted(route.methods or ()):
            if method != "HEAD":
                yield method, route.path


def test_every_role_is_refused_where_it_lacks_the_permission(client, db_session):
    headers = {}
    for index, role in enumerate(sorted(ASSIGNABLE_ROLES)):
        email = f"matrix.{role}@test.com"
        db_session.add(Employee(
            employee_id=f"MTX-{index}", first_name=role.title(), email=email,
            hashed_password=get_password_hash("pass1234"), role=role, depot_id=None,
            is_active=True, is_blocked=False,
        ))
        db_session.commit()
        token = client.post("/api/auth/login", json={"email": email, "password": "pass1234"}).json()["access_token"]
        headers[role] = {"Authorization": f"Bearer {token}"}

    checked, leaks = 0, []
    for method, path in _routes():
        required = policy_for(method, path)
        if required is None or required is AUTH or required == AUTH:
            continue
        for role in sorted(ASSIGNABLE_ROLES):
            if required & set(permissions_for_role(role)):
                continue
            response = client.request(method, _concrete(path), headers=headers[role], json={})
            checked += 1
            if response.status_code != 403:
                leaks.append(f"{role}: {method} {path} -> {response.status_code}")
    assert checked > 500, f"only {checked} denied combinations were checked"
    assert not leaks, "Roles reached endpoints they have no permission for:\n" + "\n".join(leaks)
