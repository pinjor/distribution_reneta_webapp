"""
Mobile App API Endpoints
Handles memo assignment, acceptance, and status tracking for mobile users
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from datetime import datetime
from decimal import Decimal

from app.database import get_db
from app import models, schemas
from app.core.deps import require_auth
from app.core.depot_scope import filter_orders, hide_order, restrict_orders
from app.models import Employee
from app.core.depot_scope import apply_depot_id_filter
from app.core.permissions import permissions_for_role
from app.services import pricing_service as pricing


def _sees_all_memos(user: models.Employee) -> bool:
    """Depot staff with order access see every assigned memo; delivery staff only their own."""
    return "orders.read" in permissions_for_role(user.role or "user")

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Mobile"])


@router.get("/assigned-memos", response_model=List[schemas.MobileAssignedMemo])
def get_assigned_memos(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: models.Employee = Depends(require_auth),
):
    """
    Get all assigned memos available for mobile app users to accept.
    
    Returns memos that:
    - Have been assigned (have loading_number, assigned_to, assigned_vehicle)
    - Are not yet accepted by any mobile user
    - Are available for all mobile app users to see and accept
    """
    try:
        # Get all assigned orders with loading numbers
        # These are orders that appear in "Assigned Order List"
        base = db.query(models.Order)
        if _sees_all_memos(current_user):
            base = apply_depot_id_filter(base, current_user, models.Order.depot_id)
        else:
            base = base.filter(models.Order.assigned_to == current_user.id)
        orders = (
            base
            .filter(
                models.Order.loading_number.isnot(None),
                models.Order.assigned_to.isnot(None),
                models.Order.assigned_vehicle.isnot(None),
                models.Order.loaded == True,  # Must be loaded/assigned
                # Only get orders not yet accepted
                (models.Order.mobile_accepted == False) | (models.Order.mobile_accepted.is_(None))
            )
            .order_by(
                models.Order.loading_number.asc(),
                models.Order.assignment_date.desc().nullslast(),
                models.Order.created_at.desc()
            )
            .offset(skip)
            .limit(limit)
            .all()
        )
        orders = filter_orders(db, current_user, orders)
        
        result = []
        for order in orders:
            employee = order.assigned_employee
            vehicle = order.assigned_vehicle_rel
            
            # Calculate total value
            total_value = pricing.order_amount(order)
            
            memo_data = {
                "id": order.id,
                "order_id": order.id,
                "memo_number": order.memo_number,
                "order_number": order.order_number or f"order-{order.id}",
                "loading_number": order.loading_number,
                "customer_name": order.customer_name or "Unknown Customer",
                "customer_code": order.customer_code,
                "route_code": order.route_code,
                "route_name": order.route_name,
                "delivery_date": order.delivery_date.isoformat() if order.delivery_date else None,
                "assigned_employee_id": employee.id if employee else None,
                "assigned_employee_name": f"{employee.first_name} {employee.last_name or ''}".strip() if employee else None,
                "assigned_vehicle_id": vehicle.id if vehicle else None,
                "assigned_vehicle_registration": vehicle.registration_number if vehicle else None,
                "assignment_date": order.assignment_date.isoformat() if order.assignment_date else None,
                "items_count": len(order.items),
                "total_value": float(total_value),
                "mobile_accepted": order.mobile_accepted or False,
                "mobile_accepted_by": order.mobile_accepted_by,
                "mobile_accepted_at": order.mobile_accepted_at.isoformat() if order.mobile_accepted_at else None,
                "area": order.area,
                "status": "Available"  # Available for acceptance
            }
            result.append(schemas.MobileAssignedMemo(**memo_data))
        
        return result
    
    except Exception as e:
        logger.exception("Mobile (older endpoint): error fetching assigned memos")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Something went wrong on the server. Please try again."
        )


@router.post("/accept-memo", response_model=schemas.MobileAcceptMemoResponse)
def accept_memo(
    payload: schemas.MobileAcceptMemoRequest,
    db: Session = Depends(get_db),
    current_user: models.Employee = Depends(require_auth),
):
    """
    Accept a memo from mobile app.
    
    When a mobile user accepts a memo:
    - Sets mobile_accepted = True
    - Records mobile_accepted_by (user_id from mobile app)
    - Records mobile_accepted_at timestamp
    - Returns success response with updated memo status
    """
    try:
        # Find the order by memo_number or order_id
        order = None
        if payload.memo_number:
            order = db.query(models.Order).filter(
                models.Order.memo_number == payload.memo_number
            ).first()
        elif payload.order_id:
            order = db.query(models.Order).filter(
                models.Order.id == payload.order_id
            ).first()
        
        if not order or (not _sees_all_memos(current_user) and order.assigned_to != current_user.id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Memo not found"
            )
        hide_order(db, current_user, order, detail="Memo not found")
        
        # Check if already accepted
        if order.mobile_accepted:
            return schemas.MobileAcceptMemoResponse(
                success=True,
                message=f"Memo {order.memo_number} was already accepted",
                memo_number=order.memo_number,
                loading_number=order.loading_number,
                accepted_at=order.mobile_accepted_at.isoformat() if order.mobile_accepted_at else None,
                accepted_by=order.mobile_accepted_by
            )
        
        # Update order with acceptance
        order.mobile_accepted = True
        order.mobile_accepted_by = str(current_user.id)
        order.mobile_accepted_at = datetime.utcnow()
        order.updated_at = datetime.utcnow()
        
        db.commit()
        db.refresh(order)
        
        return schemas.MobileAcceptMemoResponse(
            success=True,
            message=f"Memo {order.memo_number} accepted successfully",
            memo_number=order.memo_number,
            loading_number=order.loading_number,
            accepted_at=order.mobile_accepted_at.isoformat(),
            accepted_by=order.mobile_accepted_by
        )
    
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.exception("Mobile (older endpoint): error accepting memo")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Something went wrong on the server. Please try again."
        )


@router.get("/loading-number/{loading_number}/status", response_model=schemas.MobileLoadingNumberStatus)
def get_loading_number_status(
    loading_number: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """
    Get acceptance status for all memos in a loading number.
    
    Returns:
    - Total memos in the loading number
    - Accepted memos count
    - Pending memos count
    - List of all memos with their acceptance status
    """
    try:
        # Get all orders with this loading number
        orders = (
            db.query(models.Order)
            .filter(
                models.Order.loading_number == loading_number
            )
            .all()
        )
        orders = restrict_orders(db, user, orders, detail="Loading number not found")
        
        if not orders:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No orders found for loading number {loading_number}"
            )
        
        total_memos = len(orders)
        accepted_memos = len([o for o in orders if o.mobile_accepted])
        pending_memos = total_memos - accepted_memos
        
        memos_status = []
        for order in orders:
            memos_status.append({
                "memo_number": order.memo_number,
                "order_id": order.id,
                "customer_name": order.customer_name,
                "accepted": order.mobile_accepted or False,
                "accepted_by": order.mobile_accepted_by,
                "accepted_at": order.mobile_accepted_at.isoformat() if order.mobile_accepted_at else None
            })
        
        return schemas.MobileLoadingNumberStatus(
            loading_number=loading_number,
            total_memos=total_memos,
            accepted_memos=accepted_memos,
            pending_memos=pending_memos,
            acceptance_rate=round((accepted_memos / total_memos * 100) if total_memos > 0 else 0, 2),
            memos=memos_status,
            all_accepted=accepted_memos == total_memos
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Mobile (older endpoint): error getting loading number status")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Something went wrong on the server. Please try again."
        )


@router.get("/my-accepted-memos", response_model=List[schemas.MobileAssignedMemo])
def get_my_accepted_memos(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: models.Employee = Depends(require_auth),
):
    user_id = str(current_user.id)
    """
    Get all memos accepted by a specific mobile user.
    """
    try:
        orders = (
            db.query(models.Order)
            .filter(
                models.Order.mobile_accepted == True,
                models.Order.mobile_accepted_by == user_id
            )
            .order_by(
                models.Order.mobile_accepted_at.desc()
            )
            .offset(skip)
            .limit(limit)
            .all()
        )
        orders = filter_orders(db, current_user, orders)
        
        result = []
        for order in orders:
            employee = order.assigned_employee
            vehicle = order.assigned_vehicle_rel
            
            # Calculate total value
            total_value = pricing.order_amount(order)
            
            memo_data = {
                "id": order.id,
                "order_id": order.id,
                "memo_number": order.memo_number,
                "order_number": order.order_number or f"order-{order.id}",
                "loading_number": order.loading_number,
                "customer_name": order.customer_name or "Unknown Customer",
                "customer_code": order.customer_code,
                "route_code": order.route_code,
                "route_name": order.route_name,
                "delivery_date": order.delivery_date.isoformat() if order.delivery_date else None,
                "assigned_employee_id": employee.id if employee else None,
                "assigned_employee_name": f"{employee.first_name} {employee.last_name or ''}".strip() if employee else None,
                "assigned_vehicle_id": vehicle.id if vehicle else None,
                "assigned_vehicle_registration": vehicle.registration_number if vehicle else None,
                "assignment_date": order.assignment_date.isoformat() if order.assignment_date else None,
                "items_count": len(order.items),
                "total_value": float(total_value),
                "mobile_accepted": True,
                "mobile_accepted_by": order.mobile_accepted_by,
                "mobile_accepted_at": order.mobile_accepted_at.isoformat() if order.mobile_accepted_at else None,
                "area": order.area,
                "status": "Accepted"
            }
            result.append(schemas.MobileAssignedMemo(**memo_data))
        
        return result
    
    except Exception as e:
        logger.exception("Mobile (older endpoint): error fetching accepted memos")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Something went wrong on the server. Please try again."
        )


# =============================================================================
# Delivery app API v1 (docs/MOBILE_API.md). The acting user is always the signed-in
# delivery person; rules live in app/services/mobile_service.py.
# =============================================================================
from datetime import date as _date  # noqa: E402

from fastapi import Query  # noqa: E402

from app.models import Customer, DepositMethodEnum  # noqa: E402
from app.routers.auth import build_user_profile  # noqa: E402
from app.services import master_code_service  # noqa: E402
from app.services import mobile_service as svc  # noqa: E402
from app.services import performance_service as performance  # noqa: E402
from app.services import tracking_service as tracking  # noqa: E402
from app.services import receivable_service as receivables  # noqa: E402
from app.services import upload_service  # noqa: E402
from app.services import deposit_service  # noqa: E402
from app.services.audit_service import AuditService  # noqa: E402
from app.core.business_date import business_today  # noqa: E402


def _commit_memo(db: Session, user: models.Employee, order_id: int) -> dict:
    db.commit()
    order = svc.get_my_memo(db, user, order_id)
    return svc.memos_out(db, [order])[0]


@router.get("/me")
def mobile_me(db: Session = Depends(get_db), user: models.Employee = Depends(require_auth)):
    return build_user_profile(user, db)


@router.put("/me")
def mobile_update_me(
    payload: schemas.MobileProfileUpdate,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Name, email and photo. The phone number is the login and is changed by an administrator."""
    data = payload.model_dump(exclude_unset=True)
    if "photo_url" in data and data["photo_url"] and not upload_service.is_our_url(data["photo_url"], "profile"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload the photo first")
    if data.get("email"):
        taken = db.query(models.Employee).filter(
            func.lower(models.Employee.email) == data["email"].lower(), models.Employee.id != user.id,
        ).first()
        if taken:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This email is used by another account")
    old = {key: getattr(user, key) for key in data}
    for key, value in data.items():
        setattr(user, key, value)
    AuditService.log_action(db, entity_type="employee", entity_id=str(user.id), action="PROFILE_UPDATE", user=user,
                            old_value=old, new_value=data)
    db.commit()
    db.refresh(user)
    return build_user_profile(user, db)


@router.get("/me/memos")
def mobile_my_memos(
    on_date: Optional[_date] = Query(None, alias="date"),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """My memos: of one loading date, or by default everything not yet approved plus today's."""
    return {"data": svc.memos_out(db, svc.my_memos(db, user, on_date)), "business_date": business_today()}


@router.get("/me/memos/{order_id}")
def mobile_my_memo(order_id: int, db: Session = Depends(get_db), user: models.Employee = Depends(require_auth)):
    return svc.memos_out(db, [svc.get_my_memo(db, user, order_id)])[0]


@router.post("/me/memos/accept")
def mobile_accept_memos(
    payload: schemas.MobileAcceptRequest,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Accept one or more assigned memos. Each memo succeeds or fails on its own."""
    accepted, failed = [], []
    for order_id in dict.fromkeys(payload.order_ids):
        try:
            with db.begin_nested():
                order = svc.get_my_memo(db, user, order_id, lock=True)
                svc.accept(db, user, order)
            accepted.append(order_id)
        except HTTPException as exc:
            failed.append({"order_id": order_id, "detail": exc.detail})
    db.commit()
    return {"accepted": accepted, "failed": failed}


@router.post("/me/memos/{order_id}/check-in")
def mobile_check_in(
    order_id: int,
    payload: schemas.MobileCheckInRequest,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    order = svc.get_my_memo(db, user, order_id, lock=True)
    svc.check_in(db, user, order, payload.latitude, payload.longitude)
    return _commit_memo(db, user, order_id)


@router.post("/me/memos/{order_id}/delivery")
def mobile_report_delivery(
    order_id: int,
    payload: schemas.MobileDeliveryReport,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Field report: what was delivered, cash taken, cash or credit. Can be corrected until the depot approves."""
    order = svc.get_my_memo(db, user, order_id, lock=True)
    svc.report_delivery(
        db, user, order,
        outcome=payload.outcome,
        items=[line.model_dump() for line in payload.items],
        reason=payload.reason,
        collected_amount=payload.collected_amount,
        payment_mode=payload.payment_mode,
        credit_due_date=payload.credit_due_date,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    return _commit_memo(db, user, order_id)


@router.post("/me/memos/{order_id}/collect")
def mobile_collect(
    order_id: int,
    payload: schemas.MobileCollectRequest,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """A later payment on an approved memo with a balance due (clears credit)."""
    order = svc.get_my_memo(db, user, order_id, lock=True)
    svc.collect_later(db, user, order, amount=payload.amount, note=payload.note, credit_due_date=payload.credit_due_date)
    return _commit_memo(db, user, order_id)


@router.get("/me/wallet")
def mobile_wallet(db: Session = Depends(get_db), user: models.Employee = Depends(require_auth)):
    return svc.wallet(db, user)


@router.get("/me/deposits")
def mobile_my_deposits(
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    rows = (
        db.query(models.CollectionDeposit)
        .filter(models.CollectionDeposit.collection_person_id == user.id)
        .order_by(models.CollectionDeposit.id.desc())
        .limit(limit)
        .all()
    )
    return {"data": [svc.deposit_out(d) for d in rows]}


def _deposit_method(value: str) -> DepositMethodEnum:
    wanted = (value or "").strip().lower()
    for method in DepositMethodEnum:
        if wanted in (method.value.lower(), method.name.lower()):
            return method
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Method must be BRAC, bKash, Nagad or Rocket")


@router.post("/me/deposits", status_code=status.HTTP_201_CREATED)
def mobile_create_deposit(
    payload: schemas.MobileDepositRequest,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Deposit my undeposited cash: ``amount`` goes to the bank/mobile wallet, the rest is handed in at the depot."""
    if payload.attachment_url and not upload_service.is_our_url(payload.attachment_url, "deposit"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload the deposit slip first")
    deposit = deposit_service.create_deposit(
        db,
        person=user,
        deposit_date=payload.deposit_date or business_today(),
        deposit_method=_deposit_method(payload.method),
        deposit_amount=payload.amount,
        transaction_number=payload.transaction_number,
        attachment_url=payload.attachment_url,
        notes=payload.note,
    )
    db.commit()
    db.refresh(deposit)
    return svc.deposit_out(deposit)


@router.get("/me/route")
def mobile_my_route(
    on_date: Optional[_date] = Query(None, alias="date"),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    return svc.my_route(db, user, on_date)


@router.get("/me/returns")
def mobile_my_returns(db: Session = Depends(get_db), user: models.Employee = Depends(require_auth)):
    return {"data": svc.my_returns(db, user)}


@router.get("/me/activity")
def mobile_my_activity(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    return {"data": svc.my_activity(db, user, limit)}


@router.post("/me/location")
def mobile_location(
    payload: schemas.MobileLocationPing,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Position sent by the app while it is open (about every 2 minutes); shown on the web tracking map."""
    row = tracking.record_location(db, user, payload.latitude, payload.longitude, source="app", accuracy=payload.accuracy)
    db.commit()
    return {"recorded": row is not None}


@router.get("/me/performance")
def mobile_my_performance(
    month: Optional[str] = Query(None, description="YYYY-MM (default: this month)"),
    start: Optional[_date] = None,
    end: Optional[_date] = None,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """My targets against actuals: a month, or a date range (targets pro-rated by days)."""
    if start or end:
        if not (start and end):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Give both start and end dates")
        return performance.summary(db, user.id, start, end)
    first = performance.parse_month(month, business_today())
    return performance.summary(db, user.id, first, performance.month_end(first))


@router.get("/me/credit-chemists")
def mobile_credit_chemists(db: Session = Depends(get_db), user: models.Employee = Depends(require_auth)):
    """Customers of my memos that still owe money, with overdue amounts and their open memos."""
    rows = receivables.memo_rows(db, receivables.open_memo_query(db).filter(models.Order.assigned_to == user.id).all())
    summaries = receivables.customer_summaries(db, rows)
    memos_by_customer: dict = {}
    for row in sorted(rows, key=lambda r: r["due_date"]):
        memos_by_customer.setdefault(row["customer_code"], []).append({k: v for k, v in row.items() if k != "order"})
    for summary in summaries:
        summary["memos"] = memos_by_customer.get(summary["customer_code"], [])
    return {"data": summaries}


@router.get("/chemists")
def mobile_chemists(
    search: Optional[str] = None,
    include_inactive: bool = False,
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    query = db.query(Customer)
    if not include_inactive:
        query = query.filter(Customer.is_active.is_(True))
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(
            (Customer.name.ilike(like)) | (Customer.code.ilike(like)) | (Customer.phone.ilike(like))
        )
    customers = query.order_by(Customer.name).limit(limit).all()
    codes = {c.code for c in customers}
    owed: dict = {}
    for row in receivables.memo_rows(db, receivables.open_memo_query(db).filter(models.Order.customer_code.in_(codes or {""})).all()):
        owed[row["customer_code"]] = owed.get(row["customer_code"], Decimal("0")) + row["outstanding"]
    credit_notes = receivables.credit_note_balances(db, codes)
    return {"data": [
        svc.chemist_out(c, owed.get(c.code, Decimal("0")), credit_notes.get(c.code, Decimal("0")))
        for c in customers
    ]}


def _apply_chemist(customer: Customer, payload: schemas.MobileChemistWrite) -> dict:
    data = payload.model_dump(exclude_unset=True)
    code = (data.pop("code", None) or "").strip()
    if customer.code and code and code != customer.code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The chemist code cannot be changed")
    if data.get("image_url") and not upload_service.is_our_url(data["image_url"], "chemist"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload the photo first")
    for key, value in data.items():
        if isinstance(value, str):
            value = value.strip() or None
        setattr(customer, key, value)
    if not customer.name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Name is required")
    return data


@router.post("/chemists", status_code=status.HTTP_201_CREATED)
def mobile_create_chemist(
    payload: schemas.MobileChemistWrite,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """A new chemist (customer) from the field. Credit limit and payment days are set by the depot."""
    code = (payload.code or "").strip()
    if code and db.query(Customer.id).filter(Customer.code == code).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"A chemist with code {code} already exists")
    customer = Customer(
        code=code or master_code_service.assign_code(db, Customer.code, "CUST", None, "Customer"),
        type="Own Chemist",
        credit_limit=0,
        credit_status_cash=True,
        credit_status_credit=False,
        is_active=True,
    )
    data = _apply_chemist(customer, payload)
    db.add(customer)
    db.flush()
    AuditService.log_create(db, "customer", str(customer.id), {**data, "code": customer.code}, user)
    db.commit()
    db.refresh(customer)
    return svc.chemist_out(customer)


@router.put("/chemists/{customer_id}")
def mobile_update_chemist(
    customer_id: int,
    payload: schemas.MobileChemistWrite,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    customer = db.query(Customer).filter(Customer.id == customer_id).with_for_update().first()
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chemist not found")
    old = {field: getattr(customer, field) for field in svc.CHEMIST_FIELDS}
    data = _apply_chemist(customer, payload)
    AuditService.log_action(db, entity_type="customer", entity_id=str(customer.id), action="UPDATE", user=user,
                            old_value=old, new_value=data)
    db.commit()
    db.refresh(customer)
    owed = sum((r["outstanding"] for r in receivables.memo_rows(
        db, receivables.open_memo_query(db).filter(models.Order.customer_code == customer.code).all())), Decimal("0"))
    return svc.chemist_out(customer, owed, receivables.credit_note_balances(db, [customer.code]).get(customer.code, Decimal("0")))


@router.post("/chemists/{customer_id}/active")
def mobile_set_chemist_active(
    customer_id: int,
    payload: schemas.MobileChemistActive,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Mark a chemist active or inactive (an inactive chemist gets no new orders)."""
    customer = db.query(Customer).filter(Customer.id == customer_id).with_for_update().first()
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chemist not found")
    if bool(customer.is_active) != payload.active:
        AuditService.log_action(db, entity_type="customer", entity_id=str(customer.id), action="UPDATE", user=user,
                                old_value={"is_active": bool(customer.is_active)}, new_value={"is_active": payload.active})
        customer.is_active = payload.active
        db.commit()
        db.refresh(customer)
    owed = sum((r["outstanding"] for r in receivables.memo_rows(
        db, receivables.open_memo_query(db).filter(models.Order.customer_code == customer.code).all())), Decimal("0"))
    return svc.chemist_out(customer, owed, receivables.credit_note_balances(db, [customer.code]).get(customer.code, Decimal("0")))
