"""One-time staging bootstrap after the switch to the v1 schema (run by .github/workflows/deploy.yml).

The deploy moves the old tables into the schema ``legacy_before_v1`` (nothing is dropped) and the
API builds the v1 tables. This script then:

1. copies the old staging users into the new ``employees`` table (email, name, phone, role and the
   existing password *hash*), so existing logins keep working. Depots are left empty because the
   old depot rows are not carried over; an administrator sets them on the web;
2. makes sure an administrator exists, using a bcrypt hash read from a file (the password itself is
   never in the repository).

It is safe to run on every deploy: users that already exist are left alone.

    python -m db.bootstrap_staging --admin-email v1.admin@renata.staging --admin-hash-file db/staging_admin.bcrypt
"""
import argparse
import sys

from sqlalchemy import text

from app.core.permissions import ASSIGNABLE_ROLES
from app.database import SessionLocal
from app.models import Employee
from app.services.master_code_service import assign_code

LEGACY_SCHEMA = "legacy_before_v1"
WANTED = ("email", "first_name", "last_name", "phone", "hashed_password", "role", "is_active", "designation")


def _legacy_columns(db) -> set[str]:
    rows = db.execute(
        text("SELECT column_name FROM information_schema.columns WHERE table_schema = :s AND table_name = 'employees'"),
        {"s": LEGACY_SCHEMA},
    ).all()
    return {r[0] for r in rows}


def copy_legacy_users(db) -> int:
    columns = _legacy_columns(db)
    if not {"email", "hashed_password"} <= columns:
        print("No old users to copy.")
        return 0
    picked = [c for c in WANTED if c in columns]
    rows = db.execute(
        text(f"SELECT {', '.join(picked)} FROM {LEGACY_SCHEMA}.employees "
             "WHERE email IS NOT NULL AND hashed_password IS NOT NULL ORDER BY id")
    ).mappings().all()
    copied = 0
    for row in rows:
        email = (row["email"] or "").strip().lower()
        if not email or db.query(Employee).filter(Employee.email == email).first():
            continue
        role = (row.get("role") or "user").strip().lower()
        if role not in ASSIGNABLE_ROLES:
            role = "user"
        db.add(Employee(
            employee_id=assign_code(db, Employee.employee_id, "EMP", None, "Employee"),
            first_name=(row.get("first_name") or email.split("@")[0]).strip()[:100],
            last_name=(row.get("last_name") or None),
            email=email,
            phone=(row.get("phone") or None),
            hashed_password=row["hashed_password"],
            role=role,
            designation=row.get("designation"),
            is_active=bool(row["is_active"]) if row.get("is_active") is not None else True,
            is_blocked=False,
        ))
        db.flush()
        copied += 1
    return copied


def ensure_admin(db, email: str, password_hash: str) -> bool:
    if db.query(Employee).filter(Employee.email == email).first():
        return False
    db.add(Employee(
        employee_id=assign_code(db, Employee.employee_id, "EMP", None, "Employee"),
        first_name="V1",
        last_name="Admin",
        email=email,
        role="admin",
        designation="System Administrator",
        is_active=True,
        is_blocked=False,
        hashed_password=password_hash,
    ))
    db.flush()
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Staging bootstrap after the v1 schema switch.")
    parser.add_argument("--admin-email", required=True)
    parser.add_argument("--admin-hash-file", required=True)
    args = parser.parse_args()

    with open(args.admin_hash_file, encoding="utf-8") as fh:
        password_hash = fh.read().strip()
    if not password_hash.startswith("$2"):
        print("The admin hash file does not hold a bcrypt hash.", file=sys.stderr)
        return 1

    db = SessionLocal()
    try:
        has_legacy = db.execute(
            text("SELECT 1 FROM information_schema.schemata WHERE schema_name = :s"), {"s": LEGACY_SCHEMA}
        ).first()
        copied = copy_legacy_users(db) if has_legacy else 0
        created = ensure_admin(db, args.admin_email.strip().lower(), password_hash)
        db.commit()
        print(f"Bootstrap done: {copied} old user(s) copied; administrator {'created' if created else 'already there'}.")
        return 0
    except Exception as exc:  # report and leave the database unchanged
        db.rollback()
        print(f"Bootstrap failed: {type(exc).__name__}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
