from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from sqlalchemy import func
from app.database import get_db
from app.auth import (
    authenticate_user, create_access_token, find_user_by_identifier, get_password_hash,
    normalize_phone, verify_password,
)
from app.core.config import get_settings
from app.core.deps import get_client_ip, get_current_user, get_user_agent, require_auth, require_permission
from app.core.permissions import ASSIGNABLE_ROLES
from app.models import Employee, Depot
from app.models_platform import LoginAudit
from app.schemas import ChangePasswordRequest, LoginRequest, SignupRequest, Token, UserProfileResponse, UserResponse
from app.services.audit_service import AuditService

router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def build_user_profile(user: Employee, db: Session) -> dict:
    depot_data = None
    if user.depot_id:
        depot = db.query(Depot).filter(Depot.id == user.depot_id).first()
        if depot:
            depot_data = {
                "id": depot.id,
                "name": depot.name,
                "code": depot.code,
                "address": depot.address,
                "city": depot.city,
                "state": depot.state,
                "phone": depot.phone,
                "email": depot.email,
            }
    return {
        "id": user.id,
        "employee_id": user.employee_id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "role": user.role,
        "department": user.department,
        "designation": user.designation,
        "phone": user.phone,
        "depot_id": user.depot_id,
        "depot": depot_data,
        "photo_url": getattr(user, "photo_url", None),
    }


def check_password_policy(password: str) -> None:
    """Raise 400 if the password does not meet the minimum policy."""
    min_len = get_settings().min_password_length
    if not password or len(password) < min_len:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password must be at least {min_len} characters long",
        )


def _recent_failures(db: Session, identifier: str, ip: str | None) -> int:
    """Failed logins for this identifier (or from this IP) inside the throttle window."""
    settings = get_settings()
    since = datetime.utcnow() - timedelta(minutes=settings.login_failure_window_minutes)
    last_success = (
        db.query(func.max(LoginAudit.created_at))
        .filter(LoginAudit.email == identifier, LoginAudit.success == True)  # noqa: E712
        .scalar()
    )
    if last_success and last_success > since:
        since = last_success
    by_identifier = (
        db.query(func.count(LoginAudit.id))
        .filter(LoginAudit.email == identifier, LoginAudit.success == False, LoginAudit.created_at >= since)  # noqa: E712
        .scalar()
    ) or 0
    by_ip = 0
    if ip:
        by_ip = (
            db.query(func.count(LoginAudit.id))
            .filter(LoginAudit.ip_address == ip, LoginAudit.success == False, LoginAudit.created_at >= since)  # noqa: E712
            .scalar()
        ) or 0
    # Per-IP limit is looser so one office behind NAT is not locked out by one person.
    return max(by_identifier, by_ip // 4)


@router.post("/login", response_model=Token)
async def login(login_data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    identifier = login_data.identifier
    ip = get_client_ip(request)
    ua = get_user_agent(request)

    if not identifier:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email or phone number is required")

    if _recent_failures(db, identifier, ip) >= settings.login_max_failures:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {settings.login_failure_window_minutes} minutes.",
        )

    user = authenticate_user(db, identifier, login_data.password)

    if not user:
        db.add(LoginAudit(
            email=identifier, success=False,
            failure_reason="invalid_credentials", ip_address=ip, user_agent=ua,
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email/phone or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        db.add(LoginAudit(user_id=user.id, email=identifier, success=False, failure_reason="inactive", ip_address=ip))
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive")

    if getattr(user, "is_blocked", False):
        db.add(LoginAudit(user_id=user.id, email=identifier, success=False, failure_reason="blocked", ip_address=ip))
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is blocked")

    expires_delta = timedelta(days=30) if login_data.remember_me else timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(data={"sub": user.email or str(user.id), "id": user.id}, expires_delta=expires_delta)

    db.add(LoginAudit(user_id=user.id, email=identifier, success=True, ip_address=ip, user_agent=ua))
    AuditService.log_action(
        db, entity_type="user", entity_id=str(user.id), action="LOGIN",
        user=user, ip_address=ip, user_agent=ua,
    )
    db.commit()

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": build_user_profile(user, db),
    }


@router.post("/signup", response_model=UserResponse)
async def signup(
    signup_data: SignupRequest,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_permission("admin.users")),
):
    """Create a login account. Admin only: there is no public self-registration."""
    role = (signup_data.role or "user").strip().lower()
    if role not in ASSIGNABLE_ROLES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown role: {signup_data.role}")
    if not signup_data.email and not signup_data.phone:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email or phone number is required")
    check_password_policy(signup_data.password)
    if signup_data.email and find_user_by_identifier(db, signup_data.email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")
    phone = normalize_phone(signup_data.phone)
    if phone and find_user_by_identifier(db, phone):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Phone number already registered")
    existing_emp = db.query(Employee).filter(Employee.employee_id == signup_data.employee_id).first()
    if existing_emp:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Employee ID already exists")

    new_employee = Employee(
        employee_id=signup_data.employee_id,
        first_name=signup_data.first_name,
        last_name=signup_data.last_name,
        email=signup_data.email,
        phone=phone,
        hashed_password=get_password_hash(signup_data.password),
        department=signup_data.department,
        designation=signup_data.designation,
        depot_id=signup_data.depot_id,
        role=role,
        is_active=True,
        is_blocked=False,
    )
    db.add(new_employee)
    db.flush()
    AuditService.log_action(
        db, entity_type="user", entity_id=str(new_employee.id), action="CREATE",
        user=current_user, new_value={"role": role, "employee_id": new_employee.employee_id},
    )
    db.commit()
    db.refresh(new_employee)
    return new_employee


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: Employee = Depends(require_auth),
    db: Session = Depends(get_db),
):
    if not current_user.hashed_password or not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    check_password_policy(payload.new_password)
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must be different")
    current_user.hashed_password = get_password_hash(payload.new_password)
    AuditService.log_action(
        db, entity_type="user", entity_id=str(current_user.id), action="CHANGE_PASSWORD",
        user=current_user, ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Password changed"}


@router.get("/me", response_model=UserProfileResponse)
async def get_current_user_info(
    current_user: Employee = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_user_profile(current_user, db)


@router.get("/permissions")
async def get_my_permissions(current_user: Employee = Depends(require_auth)):
    from app.core.permissions import permissions_for_role
    return {"role": current_user.role, "permissions": sorted(permissions_for_role(current_user.role or "user"))}


@router.post("/refresh")
async def refresh_token(current_user: Employee = Depends(get_current_user)):
    settings = get_settings()
    access_token = create_access_token(
        data={"sub": current_user.email or str(current_user.id), "id": current_user.id},
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/logout")
async def logout(request: Request, current_user: Employee = Depends(require_auth), db: Session = Depends(get_db)):
    AuditService.log_action(
        db, entity_type="user", entity_id=str(current_user.id), action="LOGOUT",
        user=current_user, ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Logged out"}
