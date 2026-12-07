"""Create the first administrator in an empty production database (no demo data).

Run inside the API container; the password is typed, never passed on the command line:
    docker compose --env-file .env.prod -f docker-compose.prod.yml exec backend \
        python -m db.create_admin --email it@renata.example --first-name "IT" --last-name "Admin"

Every other user is then created by this administrator on the web (Master Data -> Employees).
"""
import argparse
import getpass
import sys

from app.auth import get_password_hash
from app.core.config import get_settings
from app.database import SessionLocal
from app.models import Employee
from app.services.master_code_service import assign_code


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an administrator account.")
    parser.add_argument("--email", required=True, help="Login email")
    parser.add_argument("--first-name", required=True)
    parser.add_argument("--last-name", default="")
    args = parser.parse_args()

    email = args.email.strip().lower()
    min_len = get_settings().min_password_length
    password = getpass.getpass("Password: ")
    if len(password) < min_len:
        print(f"The password must be at least {min_len} characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Repeat password: ") != password:
        print("The passwords do not match.", file=sys.stderr)
        return 1

    db = SessionLocal()
    try:
        if db.query(Employee).filter(Employee.email == email).first():
            print(f"A user with email {email} already exists. Reset its password on the web instead.", file=sys.stderr)
            return 1
        admin = Employee(
            employee_id=assign_code(db, Employee.employee_id, "EMP", None, "Employee"),
            first_name=args.first_name.strip(),
            last_name=args.last_name.strip() or None,
            email=email,
            role="admin",
            designation="System Administrator",
            is_active=True,
            is_blocked=False,
            hashed_password=get_password_hash(password),
        )
        db.add(admin)
        db.commit()
        print(f"Administrator {admin.employee_id} ({email}) created.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
