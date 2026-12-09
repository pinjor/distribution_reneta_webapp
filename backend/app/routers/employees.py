from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.auth import find_user_by_identifier, get_password_hash, normalize_phone
from app.database import get_db
from app.models import Employee
from app.schemas import EmployeeCreate, Employee as EmployeeSchema, EmployeeUpdate
from app.core.deps import require_auth, require_permission
from app.core.depot_scope import apply_depot_id_filter, assign_depot_for_write, hide_foreign_depot
from app.schemas import EmployeeCreate, Employee as EmployeeSchema, EmployeeUpdate, SetPasswordRequest
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_id_filter, is_admin
from app.core.permissions import ASSIGNABLE_ROLES
from app.services.audit_service import AuditService
from app.services.master_code_service import assign_code

router = APIRouter()

# Login roles shown in the admin user form (keep in sync with app/core/permissions.py and docs/SRS.md).
ROLE_LABELS = {
    "admin": "Administrator",
    "manager": "Depot Manager",
    "user": "Order Entry",
    "warehouse": "Warehouse",
    "transport": "Transport",
    "billing": "Billing / Collection",
    "finance": "Finance",
    "delivery": "Delivery Person (mobile app)",
}


def _get_scoped_employee(db: Session, employee_id: int, user: Employee) -> Employee:
    query = apply_depot_id_filter(db.query(Employee), user, Employee.depot_id)
    employee = query.filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    hide_foreign_depot(user, employee.depot_id)
    return employee


def _check_role(role: Optional[str]) -> Optional[str]:
    if role is None:
        return None
    role_key = role.strip().lower()
    if role_key not in ASSIGNABLE_ROLES:
        raise HTTPException(status_code=400, detail=f"Unknown role: {role}")
    return role_key


def _check_unique_contacts(db: Session, email: Optional[str], phone: Optional[str], exclude_id: Optional[int] = None) -> None:
    if email:
        other = find_user_by_identifier(db, email)
        if other and other.id != exclude_id:
            raise HTTPException(status_code=400, detail="Email already registered")
    if phone:
        other = find_user_by_identifier(db, phone)
        if other and other.id != exclude_id:
            raise HTTPException(status_code=400, detail="Phone number already registered")


def _check_password(password: str) -> None:
    from app.core.config import get_settings

    min_len = get_settings().min_password_length
    if not password or len(password) < min_len:
        raise HTTPException(status_code=400, detail=f"Password must be at least {min_len} characters long")


@router.get("/roles")
def list_login_roles(user: Employee = Depends(require_auth)):
    """Login roles an admin can assign to a user."""
    return [{"code": code, "name": ROLE_LABELS.get(code, code.title())} for code in ASSIGNABLE_ROLES]


@router.get("/", response_model=List[EmployeeSchema])
def get_employees(
    skip: int = 0,
    limit: int = 10000,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    query = apply_depot_id_filter(db.query(Employee), user, Employee.depot_id)
    employees = query.order_by(Employee.id).offset(skip).limit(limit).all()
    return employees

@router.get("/{employee_id:int}", response_model=EmployeeSchema)
def get_employee(employee_id: int, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    return _get_scoped_employee(db, employee_id, user)

@router.post("/", response_model=EmployeeSchema)
def create_employee(employee: EmployeeCreate, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    data = employee.model_dump(exclude={"password"})
    data["role"] = _check_role(data.get("role")) or "user"
    data["phone"] = normalize_phone(data.get("phone"))
    data["email"] = (data.get("email") or "").strip() or None
    if data["role"] == "admin" and not is_admin(user):
        raise HTTPException(status_code=403, detail="Only an administrator can create another administrator")
    data["depot_id"] = assign_depot_for_write(user, data.get("depot_id"))
    _check_unique_contacts(db, data["email"], data["phone"])
    data["employee_id"] = assign_code(db, Employee.employee_id, "EMP", data.get("employee_id"), "Employee")
    if data.get("is_blocked") is None:
        data["is_blocked"] = False

    db_employee = Employee(**data)
    if employee.password:
        _check_password(employee.password)
        db_employee.hashed_password = get_password_hash(employee.password)
    db.add(db_employee)
    db.flush()
    AuditService.log_action(
        db, entity_type="employee", entity_id=str(db_employee.id), action="CREATE",
        user=user, new_value={"employee_id": db_employee.employee_id, "role": db_employee.role},
    )
    db.commit()
    db.refresh(db_employee)
    return db_employee

@router.put("/{employee_id:int}", response_model=EmployeeSchema)
def update_employee(
    employee_id: int,
    employee: EmployeeUpdate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    db_employee = _get_scoped_employee(db, employee_id, user)

    update_data = employee.model_dump(exclude_unset=True)
    if "depot_id" in update_data:
        update_data["depot_id"] = assign_depot_for_write(user, update_data.get("depot_id"))
    if "role" in update_data:
        if update_data["role"] is None:
            update_data.pop("role")
        else:
            update_data["role"] = _check_role(update_data["role"])
            if update_data["role"] != (db_employee.role or "user") and not is_admin(user):
                raise HTTPException(status_code=403, detail="Only an administrator can change a user's role")
    if "phone" in update_data:
        update_data["phone"] = normalize_phone(update_data["phone"])
    if "email" in update_data:
        update_data["email"] = (update_data["email"] or "").strip() or None
    _check_unique_contacts(db, update_data.get("email"), update_data.get("phone"), exclude_id=db_employee.id)

    if db_employee.id == user.id:
        # Guard against an admin locking themselves out.
        if update_data.get("is_active") is False or update_data.get("is_blocked") is True:
            raise HTTPException(status_code=400, detail="You cannot deactivate or block your own account")
        if "role" in update_data and update_data["role"] != (db_employee.role or "user"):
            raise HTTPException(status_code=400, detail="You cannot change your own role")
    if update_data.get("is_blocked") is None:
        update_data.pop("is_blocked", None)

    old = {"role": db_employee.role, "is_active": db_employee.is_active, "is_blocked": db_employee.is_blocked,
           "depot_id": db_employee.depot_id}
    for field, value in update_data.items():
        setattr(db_employee, field, value)

    AuditService.log_action(
        db, entity_type="employee", entity_id=str(db_employee.id), action="UPDATE", user=user,
        old_value=old,
        new_value={"role": db_employee.role, "is_active": db_employee.is_active,
                   "is_blocked": db_employee.is_blocked, "depot_id": db_employee.depot_id},
    )
    db.commit()
    db.refresh(db_employee)
    return db_employee


@router.post("/{employee_id:int}/set-password")
def set_employee_password(
    employee_id: int,
    payload: SetPasswordRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Admin sets or resets a user's login password."""
    db_employee = _get_scoped_employee(db, employee_id, user)
    if (db_employee.role or "").lower() == "admin" and not is_admin(user):
        raise HTTPException(status_code=403, detail="Only an administrator can reset an administrator's password")
    _check_password(payload.new_password)
    db_employee.hashed_password = get_password_hash(payload.new_password)
    AuditService.log_action(
        db, entity_type="employee", entity_id=str(db_employee.id), action="SET_PASSWORD", user=user,
    )
    db.commit()
    return {"message": "Password updated"}


@router.delete("/{employee_id:int}")
def delete_employee(employee_id: int, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    """Deactivate (soft delete): employees are referenced by orders, collections and audit history."""
    db_employee = _get_scoped_employee(db, employee_id, user)
    if db_employee.id == user.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")
    db_employee.is_active = False
    AuditService.log_action(
        db, entity_type="employee", entity_id=str(db_employee.id), action="DEACTIVATE", user=user,
    )
    db.commit()
    return {"message": "Employee deactivated successfully"}
