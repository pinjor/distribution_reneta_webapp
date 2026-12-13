from typing import List, Optional
from datetime import datetime, date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import JSONResponse
import json
import logging
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_

from app.core.business_date import business_today
from app.services import numbering_service as numbering
from app.database import get_db
from app import models, schemas
from app.core.deps import require_auth, require_permission
from app.core.depot_scope import apply_depot_code_filter, apply_depot_id_filter, ensure_order_visible, is_admin
from app.models import Employee
from app.services.audit_service import AuditService
from app.services.order_validation_service import OrderValidationService, SELLABLE_STATUSES
from app.models_platform import OrderBatchAllocation
from app.services.stock_movement_service import StockMovementService
from app.services.delivery_outcome_service import post_delivery
from app.services.stock_reservation_service import StockReservationService
from app.services import pricing_service as pricing
from app.services import collection_service
from app.services import mobile_service
from app.services import receivable_service
from app.services import status_service as st
from app.services.status_service import Collection, Delivery, StatusTransitionService

logger = logging.getLogger(__name__)
router = APIRouter()


def generate_order_number(prefix: str = "ORD") -> str:
    stamp = datetime.utcnow()
    return f"{prefix}-{stamp.strftime('%Y%m%d')}-{stamp.strftime('%H%M%S')}{stamp.microsecond // 1000:03d}"


def generate_memo_number(db: Session) -> str:
    """Next 8-digit memo/invoice number (YY + 6-digit yearly sequence; collision-free)."""
    return numbering.next_memo_number(db)


def _ensure_event_allowed_for_all(orders, event_code: str, action: str) -> None:
    """Reject the whole batch (before any change) if any order is not in a state that allows the event."""
    blocked = []
    for order in orders:
        if StatusTransitionService.next_status(order, event_code) is None:
            ref = order.memo_number or order.order_number or str(order.id)
            blocked.append(f"{ref} ({st.delivery_label(st.delivery_code(order))})")
    if blocked:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot {action}: " + ", ".join(blocked[:20]) + (" ..." if len(blocked) > 20 else ""),
        )


def _check_auto_batch_stock(db: Session, depot: models.Depot, product_code: str, needed_qty: Decimal, today: date) -> None:
    """A line without a batch is filled at validation from the depot's earliest-expiry stock (FEFO, may span batches).
    When the order is saved, only check the depot has that much unexpired, sellable stock of the product."""
    from app.models import ProductItemStock, ProductItemStockDetail, Product

    product = db.query(Product).filter(
        (Product.code == product_code) | (Product.old_code == product_code) | (Product.sku == product_code)
    ).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product {product_code} not found")
    rows = (
        db.query(ProductItemStockDetail)
        .join(ProductItemStock, ProductItemStockDetail.item_code == ProductItemStock.id)
        .filter(
            ProductItemStock.product_id == product.id,
            ProductItemStock.depot_id == depot.id,
            ProductItemStockDetail.available_quantity > 0,
            or_(ProductItemStockDetail.status.in_(SELLABLE_STATUSES), ProductItemStockDetail.status.is_(None)),
            or_(ProductItemStockDetail.expiry_date.is_(None), ProductItemStockDetail.expiry_date > today),
        )
        .all()
    )
    available = sum((Decimal(str(row.available_quantity or 0)) for row in rows if (row.batch_no or "").strip().isdigit()), Decimal("0"))
    if needed_qty > available:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only {available.normalize():f} of product {product_code} is in stock (unexpired) in {depot.name}; the line needs {needed_qty.normalize():f}.",
        )


def _resolve_order_depot(
    db: Session, user: Employee, requested_code: Optional[str], route_code: Optional[str] = None
) -> models.Depot:
    """The depot an order belongs to: the user's own depot; admins (and users without a depot) choose one,
    or get the depot of the order's route when they do not."""
    requested_code = (requested_code or "").strip() or None
    own = db.query(models.Depot).filter(models.Depot.id == user.depot_id).first() if user.depot_id else None
    if own and not is_admin(user):
        if requested_code and requested_code != own.code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You can only create orders for your depot ({own.name})",
            )
        return own
    if requested_code:
        depot = db.query(models.Depot).filter(models.Depot.code == requested_code).first()
        if not depot:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Depot {requested_code} not found")
        return depot
    if own:
        return own
    if route_code:
        route = db.query(models.Route).filter(models.Route.route_id == route_code.strip()).first()
        if route and route.depot_id:
            depot = db.query(models.Depot).filter(models.Depot.id == route.depot_id).first()
            if depot:
                return depot
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select the depot for this order")


# Orders can be edited or deleted only before validation succeeds; later they must be cancelled.
_EDITABLE_DELIVERY_CODES = (Delivery.ORDER_CREATED, Delivery.REJECTED, Delivery.PENDING_APPROVAL)


def _ensure_order_editable(order: models.Order, action: str, allowed=_EDITABLE_DELIVERY_CODES) -> None:
    code = st.delivery_code(order)
    if code not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Order is {st.delivery_label(code)}; it can no longer be {action}. Cancel it instead.",
        )


def _order_stock_snapshot(order: models.Order) -> list:
    """What validation depends on; if this changes, reservations must be redone."""
    return sorted(
        (
            str(i.product_code), str((i.batch_number or "").strip()), str(i.quantity), str(i.free_goods or 0),
            str(i.total_quantity), str(i.unit_price), str(i.trade_price), str(i.discount_percent or 0), bool(i.selected),
        )
        for i in order.items
    ) + [("customer", str(order.customer_code), str(order.customer_id), str(order.depot_code))]


def map_item_to_model(item_data: schemas.OrderItemCreate, order: models.Order) -> models.OrderItem:
    total_qty = item_data.total_quantity
    if total_qty is None:
        total_qty = item_data.quantity + (item_data.free_goods or 0)
    
    return models.OrderItem(
        order=order,
        product_code=item_data.product_code,  # Updated from old_code
        product_name=item_data.product_name,
        pack_size=item_data.pack_size,
        quantity=item_data.quantity,
        free_goods=item_data.free_goods or 0,
        total_quantity=total_qty,
        trade_price=item_data.trade_price,
        unit_price=item_data.unit_price or item_data.trade_price,
        discount_percent=item_data.discount_percent or 0,
        batch_number=item_data.batch_number,  # Added batch_number
        current_stock=item_data.current_stock,  # Added current_stock
        delivery_date=item_data.delivery_date,
        selected=item_data.selected,
    )


@router.get("", response_model=List[schemas.Order])
def list_orders(
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
) -> List[schemas.Order]:
    """Get all orders that are not yet validated, have items, and have a route assigned"""
    from sqlalchemy import exists
    query = (
        db.query(models.Order)
        .filter(models.Order.validated == False)
        .filter(or_(models.Order.delivery_status.is_(None), models.Order.delivery_status != Delivery.CANCELLED))
        .filter(models.Order.route_code.isnot(None))
        .filter(models.Order.route_code != "")
        .filter(exists().where(models.OrderItem.order_id == models.Order.id))
        .order_by(models.Order.created_at.desc())
    )
    query = apply_depot_code_filter(query, user, models.Order.depot_code, db)
    orders = query.all()
    return [order for order in orders if order.items and len(order.items) > 0 and order.route_code]


# IMPORTANT: specific list routes MUST be defined BEFORE /{order_id}
@router.get("/remaining-cash-list")
def get_remaining_cash_list(
    status_filter: Optional[str] = Query(None),
    # open: loadings whose cash is not yet taken; done: taken in the last `days` days (by loading date)
    scope: Optional[str] = Query(None, pattern="^(open|done)$"),
    days: int = Query(30, ge=1, le=366),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """
    Get list of orders after delivery approval (for Remaining Cash and Collection list).
    Returns orders that have been approved for delivery, including fully collected, partially collected, and cancelled/postponed.
    These orders should appear grouped by loading number.
    """
    try:
        query = db.query(models.Order).filter(
            models.Order.loading_number.isnot(None),
            models.Order.collection_status.in_([
                Collection.DUE, Collection.PARTIALLY_COLLECTED, Collection.POSTPONED, Collection.COLLECTED,
            ]),
            models.Order.collection_source == "Web"  # Only orders approved from web (Assigned Order List)
        )
        query = apply_depot_code_filter(query, user, models.Order.depot_code, db)

        if status_filter and status_filter != "all":
            query = query.filter(models.Order.collection_status == (st.collection_code_of(status_filter) or status_filter))
        if scope == "open":
            query = query.filter(or_(models.Order.collection_approved == False, models.Order.collection_approved.is_(None)))
        elif scope == "done":
            query = query.filter(
                models.Order.collection_approved == True,
                models.Order.loading_date >= business_today() - timedelta(days=days),
            )
        
        orders = query.order_by(
            models.Order.loading_number.desc().nullslast(),
            models.Order.loading_date.desc().nullslast(),
            models.Order.created_at.desc()
        ).all()
        
        result = []
        for order in orders:
            employee = order.assigned_employee
            vehicle = order.assigned_vehicle_rel
            
            total_amount = pricing.cash_due(order)

            collected = order.collected_amount or Decimal('0')
            recorded = collected
            code = st.collection_code(order)
            if not order.collection_approved and code == Collection.DUE and collected == 0:
                # Nothing recorded yet: propose full cash collection (the depot confirms or edits it).
                collected = total_amount
            pending = total_amount - collected

            order_dict = {
                "id": order.id,
                "order_number": order.order_number,
                "memo_number": order.memo_number,
                "customer_id": order.customer_id,
                "customer_name": order.customer_name,
                "customer_code": order.customer_code,
                "pso_id": order.pso_id,
                "pso_name": order.pso_name,
                "pso_code": order.pso_code,
                "delivery_date": order.delivery_date.isoformat() if order.delivery_date else None,
                "status": order.status.value if hasattr(order.status, 'value') else str(order.status),
                "collection_status": st.collection_label(code),
                "collection_status_code": code,
                "collection_type": order.collection_type,
                "collected_amount": float(collected),
                "pending_amount": float(pending),
                "total_amount": float(total_amount),
                # Money actually recorded so far (collected_amount above may be the proposed full amount)
                "recorded_amount": float(recorded),
                "collection_source": order.collection_source or "Web",
                "collection_approved": order.collection_approved or False,
                "loading_number": order.loading_number,
                "loading_date": order.loading_date.isoformat() if order.loading_date else None,
                "area": order.area,
                "assigned_employee_id": order.assigned_to,
                "assigned_employee_name": f"{employee.first_name} {employee.last_name or ''}".strip() if employee else None,
                "assigned_employee_code": employee.employee_id if employee else None,
                "assigned_vehicle_id": order.assigned_vehicle,
                "assigned_vehicle_registration": vehicle.registration_number if vehicle else None,
                "assigned_vehicle_model": vehicle.vehicle_type if vehicle else None,
                "created_at": order.created_at.isoformat() if order.created_at else None,
                "updated_at": order.updated_at.isoformat() if order.updated_at else None,
            }
            result.append(order_dict)
        
        return JSONResponse(content=result)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error in get_remaining_cash_list")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load the list")


# Collection codes of app-recorded memos that wait for the depot's collection approval.
APP_COLLECTION_APPROVAL_CODES = (
    Collection.COLLECTED, Collection.PARTIALLY_COLLECTED, Collection.CREDIT, Collection.POSTPONED,
)


@router.get("/collection-approval")
def get_collection_approval_list(
    status_filter: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """
    Get list of orders that need collection approval from mobile app.
    Returns orders whose money was recorded in the mobile app (paid in full, part paid, on credit
    or postponed) and that the depot has not approved yet.
    """
    try:
        query = db.query(models.Order).filter(
            models.Order.collection_status.in_(APP_COLLECTION_APPROVAL_CODES),
            models.Order.collection_source == "Mobile App",  # Only mobile app collections need approval
            models.Order.collection_approved == False  # Only show orders that need approval
        )
        query = apply_depot_code_filter(query, user, models.Order.depot_code, db)

        if status_filter and status_filter != "all":
            query = query.filter(models.Order.collection_status == (st.collection_code_of(status_filter) or status_filter))
        
        orders = query.order_by(
            models.Order.loading_number.desc().nullslast(),
            models.Order.loading_date.desc().nullslast(),
            models.Order.created_at.desc()
        ).all()
        
        result = []
        for order in orders:
            employee = order.assigned_employee
            vehicle = order.assigned_vehicle_rel
            
            total_amount = pricing.cash_due(order)
            
            collected = order.collected_amount or Decimal('0')
            pending = total_amount - collected
            code = st.collection_code(order)

            order_dict = {
                "id": order.id,
                "order_number": order.order_number,
                "memo_number": order.memo_number,
                "customer_id": order.customer_id,
                "customer_name": order.customer_name,
                "customer_code": order.customer_code,
                "pso_id": order.pso_id,
                "pso_name": order.pso_name,
                "pso_code": order.pso_code,
                "delivery_date": order.delivery_date.isoformat() if order.delivery_date else None,
                "status": order.status.value if hasattr(order.status, 'value') else str(order.status),
                "collection_status": st.collection_label(code),
                "collection_status_code": code,
                "collection_type": order.collection_type,
                "collected_amount": float(collected),
                "pending_amount": float(pending),
                "total_amount": float(total_amount),
                "collection_source": order.collection_source or "Mobile App",
                "collection_approved": order.collection_approved or False,
                "collection_approved_at": order.collection_approved_at.isoformat() if order.collection_approved_at else None,
                "loading_number": order.loading_number,
                "loading_date": order.loading_date.isoformat() if order.loading_date else None,
                "area": order.area,
                "assigned_employee_id": order.assigned_to,
                "assigned_employee_name": f"{employee.first_name} {employee.last_name or ''}".strip() if employee else None,
                "assigned_employee_code": employee.employee_id if employee else None,
                "assigned_vehicle_id": order.assigned_vehicle,
                "assigned_vehicle_registration": vehicle.registration_number if vehicle else None,
                "assigned_vehicle_model": vehicle.vehicle_type if vehicle else None,
                "created_at": order.created_at.isoformat() if order.created_at else None,
                "updated_at": order.updated_at.isoformat() if order.updated_at else None,
            }
            result.append(order_dict)
        
        return JSONResponse(content=result)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error in get_collection_approval_list")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load the list")


@router.get("/assigned")
def get_assigned_orders(
    status_filter: Optional[str] = Query(None, alias="status_filter"),
    route_code: Optional[str] = Query(None, alias="route_code"),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Get assigned orders list"""
    from sqlalchemy import func
    from decimal import Decimal
    
    try:
        query = (
            db.query(models.Order)
            .filter(
                models.Order.assigned_to.isnot(None),
                models.Order.assigned_vehicle.isnot(None),
            )
        )
        query = apply_depot_code_filter(query, user, models.Order.depot_code, db)
        
        if status_filter and status_filter != "all":
            # Map status filter to order status or assignment status
            if status_filter == "Pending":
                query = query.filter(models.Order.loaded == True, models.Order.status == models.OrderStatusEnum.APPROVED)
            elif status_filter == "Out for Delivery":
                query = query.filter(models.Order.loaded == True, models.Order.delivery_approved_at.is_(None))
            elif status_filter == "Delivered":
                query = query.filter(models.Order.delivery_approved_at.isnot(None))
        
        if route_code and route_code != "all":
            query = query.filter(models.Order.route_code == route_code)
        
        # Order by most recent first (by assignment_date or created_at)
        orders = query.order_by(
            models.Order.assignment_date.desc().nullslast(),
            models.Order.loaded_at.desc().nullslast(),
            models.Order.created_at.desc()
        ).all()
        
        result = []
        for order in orders:
            employee = order.assigned_employee
            vehicle = order.assigned_vehicle_rel
            
            # Calculate total value
            total_value = pricing.order_amount(order)
            
            # Determine status
            order_status = "Pending"
            if getattr(order, "delivery_rejected", False):
                order_status = "Rejected"
            elif order.loaded:
                order_status = "Out for Delivery"
            # In a real system, you'd check delivery status from a separate table
            
            # Ensure assignment_date is a datetime object
            assignment_dt = order.assignment_date or order.loaded_at or (order.created_at if order.created_at else datetime.utcnow())
            if assignment_dt is None:
                assignment_dt = datetime.utcnow()

            delivery_status = None
            if getattr(order, "delivery_rejected", False):
                delivery_status = "Rejected"
            elif st.delivery_code(order) in st.FINAL_DELIVERY_OUTCOMES:
                delivery_status = st.delivery_label(st.delivery_code(order))
            
            order_response = {
                "id": order.id,
                "order_id": order.id,
                "order_number": order.order_number,
                "memo_number": order.memo_number,
                "customer_name": order.customer_name or "Unknown Customer",
                "customer_code": order.customer_code,
                "route_code": order.route_code,
                "route_name": order.route_name,
                "assigned_employee_id": employee.id if employee else 0,
                "assigned_employee_name": f"{employee.first_name} {employee.last_name or ''}".strip() if employee else "Unknown",
                "assigned_employee_code": employee.employee_id if employee else None,
                "assigned_vehicle_id": vehicle.id if vehicle else 0,
                "assigned_vehicle_registration": vehicle.registration_number if vehicle else "Unknown",
                "assigned_vehicle_model": vehicle.vehicle_type if vehicle else None,
                "assignment_date": assignment_dt.isoformat() if assignment_dt else datetime.utcnow().isoformat(),
                "loading_number": order.loading_number,
                "loading_date": order.loading_date.isoformat() if order.loading_date else None,
                "area": order.area,
                "status": order_status,
                "delivery_status": delivery_status,
                "mobile_accepted": bool(order.mobile_accepted),
                "delivery_rejected": bool(getattr(order, "delivery_rejected", False)),
                "delivery_rejected_reason": getattr(order, "delivery_rejected_reason", None),
                "items_count": len(order.items),
                "total_value": float(total_value),
                "delivery_approved": bool(order.delivery_approved_at),
                "delivery_status_code": st.delivery_code(order),
                # Delivery person's report from the app (pre-fills the review dialog).
                "field_outcome": order.field_outcome,
                "field_reason": order.field_reason,
                "field_reported_at": order.field_reported_at.isoformat() if order.field_reported_at else None,
                "field_collected_amount": float(order.field_collected_amount) if order.field_collected_amount is not None else None,
                "field_payment_mode": order.field_payment_mode,
                "credit_due_date": order.credit_due_date.isoformat() if order.credit_due_date else None,
                "items": [
                    {
                        "id": item.id,
                        "product_code": item.product_code,
                        "product_name": item.product_name,
                        "total_quantity": float(pricing.total_quantity_of(item)),
                        "free_goods": float(item.free_goods or 0),
                        # Recorded delivered quantity (mobile or depot); None until recorded.
                        "delivered_quantity": float(item.delivered_quantity) if item.delivered_quantity is not None else None,
                        "reported_delivered_quantity": (
                            float(item.reported_delivered_quantity) if item.reported_delivered_quantity is not None else None
                        ),
                    }
                    for item in pricing.billable_items(order.items)
                ],
            }
            result.append(order_response)
        
        return result
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error in get_assigned_orders")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to load assigned orders")


# MIS Report endpoints - MUST be before /{order_id} route to avoid route conflicts
@router.get("/mis-report", response_model=List[schemas.MISReportMemo])
def get_mis_report_memos(
    start_date: Optional[str] = Query(None, description="Filter by start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="Filter by end date (YYYY-MM-DD)"),
    status: Optional[str] = Query(None, description="Filter by status (validated, printed, assigned, loaded, collected, postponed)"),
    route_code: Optional[str] = Query(None, description="Filter by route code"),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """
    Get all memos for MIS report with date and status filters.
    Returns comprehensive memo list with key status indicators.
    """
    from sqlalchemy import exists, func, or_
    from sqlalchemy.orm import joinedload
    
    query = db.query(models.Order).options(
        joinedload(models.Order.items),
        joinedload(models.Order.assigned_employee),
        joinedload(models.Order.assigned_vehicle_rel)
    )
    query = apply_depot_code_filter(query, user, models.Order.depot_code, db)
    
    # Filter by date range - parse string dates
    if start_date:
        try:
            start_date_parsed = datetime.strptime(start_date, "%Y-%m-%d").date()
            query = query.filter(models.Order.delivery_date >= start_date_parsed)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid start_date format. Expected YYYY-MM-DD, got: {start_date}")
    if end_date:
        try:
            end_date_parsed = datetime.strptime(end_date, "%Y-%m-%d").date()
            query = query.filter(models.Order.delivery_date <= end_date_parsed)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid end_date format. Expected YYYY-MM-DD, got: {end_date}")
    
    # Filter by route
    if route_code:
        query = query.filter(models.Order.route_code == route_code)
    
    # Filter by status
    if status:
        if status == "validated":
            query = query.filter(models.Order.validated == True)
        elif status == "printed":
            query = query.filter(models.Order.printed == True)
        elif status == "assigned":
            query = query.filter(models.Order.assigned_to.isnot(None))
        elif status == "loaded":
            query = query.filter(models.Order.loaded == True)
        elif status == "collected":
            query = query.filter(models.Order.collection_status.in_([Collection.COLLECTED, Collection.PARTIALLY_COLLECTED]))
        elif status == "postponed":
            query = query.filter(models.Order.postponed == True)
        elif status == "pending_validation":
            query = query.filter(models.Order.validated == False)
        elif status == "pending_print":
            query = query.filter(models.Order.printed == False, models.Order.validated == True)
        elif status == "pending_collection":
            query = query.filter(models.Order.collection_status == Collection.DUE)
    
    orders = query.order_by(models.Order.delivery_date.desc(), models.Order.created_at.desc()).all()
    
    result = []
    for order in orders:
        # Calculate total amount
        total_amount = pricing.order_amount(order)
        
        # Get validation timestamp (use updated_at when validated is True)
        validated_at = None
        if order.validated:
            validated_at = order.updated_at
        
        result.append(schemas.MISReportMemo(
            id=order.id,
            order_id=order.id,
            order_number=order.order_number,
            memo_number=order.memo_number,
            customer_name=order.customer_name,
            customer_code=order.customer_code,
            route_code=order.route_code,
            route_name=order.route_name,
            delivery_date=order.delivery_date,
            validated=order.validated or False,
            validated_at=validated_at,
            printed=order.printed or False,
            printed_at=order.printed_at,
            postponed=order.postponed or False,
            assigned=(order.assigned_to is not None and order.assigned_vehicle is not None),
            assigned_at=order.assignment_date,
            assigned_employee_name=order.assigned_employee.first_name + " " + (order.assigned_employee.last_name or "") if order.assigned_employee else None,
            assigned_vehicle_registration=order.assigned_vehicle_rel.registration_number if order.assigned_vehicle_rel else None,
            loaded=order.loaded or False,
            loaded_at=order.loaded_at,
            loading_number=order.loading_number,
            collection_status=st.collection_label(order.collection_status),
            collection_type=order.collection_type,
            collected_amount=order.collected_amount,
            pending_amount=order.pending_amount,
            collection_approved=order.collection_approved or False,
            collection_approved_at=order.collection_approved_at,
            total_amount=total_amount,
            status=order.status.value if order.status else "DRAFT",
            created_at=order.created_at
        ))
    
    return result


@router.get("/mis-report/{memo_id}", response_model=schemas.MISReportMemoDetail)
def get_mis_report_memo_detail(
    memo_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """
    Get detailed history and full cycle information for a specific memo.
    Returns comprehensive memo details including all lifecycle events.
    """
    from sqlalchemy.orm import joinedload
    
    order = db.query(models.Order).options(
        joinedload(models.Order.items),
        joinedload(models.Order.assigned_employee),
        joinedload(models.Order.assigned_vehicle_rel)
    ).filter(models.Order.id == memo_id).first()
    if order:
        ensure_order_visible(db, user, order)
    
    if not order:
        raise HTTPException(status_code=404, detail="Memo not found")
    
    # Calculate total amount and items
    total_amount = Decimal('0')
    memo_items = []
    for item in order.items:
        item_total = pricing.line_amount(item)
        total_amount += item_total
        
        memo_items.append(schemas.MISReportMemoItem(
            product_code=item.product_code,
            product_name=item.product_name,
            pack_size=item.pack_size,
            total_quantity=item.total_quantity or Decimal('0'),
            delivered_quantity=item.delivered_quantity if hasattr(item, 'delivered_quantity') else None,
            returned_quantity=item.returned_quantity if hasattr(item, 'returned_quantity') else None,
            unit_price=pricing.unit_price_of(item),
            discount_percent=item.discount_percent or Decimal('0'),
            total_price=item_total
        ))
    
    # Get validation timestamp
    validated_at = None
    if order.validated:
        validated_at = order.updated_at
    
    # Get collection approved by name
    collection_approved_by_name = None
    if order.collection_approved_by:
        approved_by_emp = db.query(models.Employee).filter(models.Employee.id == order.collection_approved_by).first()
        if approved_by_emp:
            collection_approved_by_name = f"{approved_by_emp.first_name} {approved_by_emp.last_name or ''}".strip()
    
    # Delivery outcome from the delivery axis (docs/STATUS_MODEL.md)
    delivery_status = None
    if st.delivery_code(order) in st.FINAL_DELIVERY_OUTCOMES:
        delivery_status = st.delivery_label(st.delivery_code(order))
    
    return schemas.MISReportMemoDetail(
        id=order.id,
        order_id=order.id,
        order_number=order.order_number,
        memo_number=order.memo_number,
        customer_name=order.customer_name,
        customer_code=order.customer_code,
        customer_id=order.customer_id,
        route_code=order.route_code,
        route_name=order.route_name,
        delivery_date=order.delivery_date,
        pso_name=order.pso_name,
        pso_code=order.pso_code,
        pso_id=order.pso_id,
        validated=order.validated or False,
        validated_at=validated_at,
        printed=order.printed or False,
        printed_at=order.printed_at,
        postponed=order.postponed or False,
        assigned=(order.assigned_to is not None and order.assigned_vehicle is not None),
        assigned_at=order.assignment_date,
        assigned_employee_id=order.assigned_to,
        assigned_employee_name=order.assigned_employee.first_name + " " + (order.assigned_employee.last_name or "") if order.assigned_employee else None,
        assigned_employee_code=order.assigned_employee.employee_id if order.assigned_employee else None,
        assigned_vehicle_id=order.assigned_vehicle,
        assigned_vehicle_registration=order.assigned_vehicle_rel.registration_number if order.assigned_vehicle_rel else None,
        assigned_vehicle_model=order.assigned_vehicle_rel.vehicle_type if order.assigned_vehicle_rel else None,
        loaded=order.loaded or False,
        loaded_at=order.loaded_at,
        loading_number=order.loading_number,
        loading_date=order.loading_date,
        delivery_status=delivery_status,
        collection_status=st.collection_label(order.collection_status),
        collection_type=order.collection_type,
        collected_amount=order.collected_amount,
        pending_amount=order.pending_amount,
        collection_approved=order.collection_approved or False,
        collection_approved_at=order.collection_approved_at,
        collection_approved_by_name=collection_approved_by_name,
        collection_source=order.collection_source,
        items=memo_items,
        total_amount=total_amount,
        total_items_count=len(memo_items),
        status=order.status.value if order.status else "DRAFT",
        created_at=order.created_at,
        updated_at=order.updated_at
    )


@router.get("/{order_id:int}", response_model=schemas.Order)
def get_order(order_id: int, db: Session = Depends(get_db), user: Employee = Depends(require_auth)) -> schemas.Order:
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    ensure_order_visible(db, user, order)
    return order


@router.post("", response_model=schemas.Order, status_code=status.HTTP_201_CREATED)
def create_order(
    order_data: schemas.OrderCreate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
) -> schemas.Order:
    try:
        # MANDATORY: Route validation - Route is required for all orders
        if not order_data.route_code or order_data.route_code.strip() == '':
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Route is required. Please select a route before saving the order."
            )
        
        if not order_data.items:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order requires at least one item")

        depot = _resolve_order_depot(db, user, order_data.depot_code, order_data.route_code)
        today = business_today()

        # Validate batch stock for each item (in the order's depot)
        from app.models import ProductItemStock, ProductItemStockDetail, Product
        from sqlalchemy import func
        from sqlalchemy.sql import func as sql_func
        
        for item in order_data.items:
            if not (item.batch_number or "").strip():
                # Auto batch: validation takes the earliest-expiry stock of this depot.
                needed = Decimal(str(item.total_quantity if item.total_quantity is not None else (item.quantity or 0) + (item.free_goods or 0)))
                _check_auto_batch_stock(db, depot, item.product_code, needed, today)
                continue
            
            # Find product by code
            product = db.query(Product).filter(
                (Product.code == item.product_code) | 
                (Product.old_code == item.product_code) |
                (Product.sku == item.product_code)
            ).first()
            
            if not product:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Product {item.product_code} not found"
                )
            
            # Check if product has any numeric batches with stock in this depot (before validating specific batch)
            batch_check_query = db.query(ProductItemStockDetail, ProductItemStock).join(
                ProductItemStock, ProductItemStockDetail.item_code == ProductItemStock.id
            ).filter(
                ProductItemStock.product_id == product.id,
                ProductItemStock.depot_id == depot.id,
                ProductItemStockDetail.available_quantity > 0
            )
            
            all_available_batches = batch_check_query.all()
            has_numeric_batch_with_stock = False
            for detail, stock in all_available_batches:
                batch_no = (detail.batch_no or "").strip()
                if batch_no and batch_no.isdigit() and (detail.available_quantity or 0) > 0:
                    has_numeric_batch_with_stock = True
                    break
            
            if not has_numeric_batch_with_stock:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Product {item.product_code} has no numeric batches with available stock in {depot.name}. Products must have numeric batches with stock to be ordered."
                )
            
            # Normalize batch number (trim whitespace, handle case)
            batch_number_clean = (item.batch_number or "").strip() if item.batch_number else None
            if not batch_number_clean:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Batch number is required for product {item.product_code}. Products without batch numbers have no stock."
                )
            
            # Check batch stock availability - first get all batches (including 0 stock) for better error messages
            # Use case-insensitive comparison for batch numbers
            from sqlalchemy import func
            query_all = db.query(ProductItemStockDetail, ProductItemStock).join(
                ProductItemStock, ProductItemStockDetail.item_code == ProductItemStock.id
            ).filter(
                ProductItemStock.product_id == product.id,
                ProductItemStock.depot_id == depot.id,
                func.upper(func.trim(ProductItemStockDetail.batch_no)) == func.upper(batch_number_clean)
            )
            
            # Get all batches and filter by batch number (case-insensitive, trimmed)
            all_batches_raw = query_all.all()
            all_batches = []
            for detail, stock in all_batches_raw:
                batch_no_clean = (detail.batch_no or "").strip().upper()
                if batch_no_clean == batch_number_clean.upper():
                    all_batches.append((detail, stock))
            
            if not all_batches:
                # Try to find any batches for this product to help debug
                debug_query = db.query(ProductItemStockDetail.batch_no).join(
                    ProductItemStock, ProductItemStockDetail.item_code == ProductItemStock.id
                ).filter(ProductItemStock.product_id == product.id, ProductItemStock.depot_id == depot.id)
                available_batches= [b[0] for b in debug_query.distinct().all() if b[0]]
                batches_msg = f" Available batches: {', '.join(available_batches[:5])}" if available_batches else ""
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Batch '{batch_number_clean}' for product {item.product_code} not found.{batches_msg}"
                )
            
            # Find batch with available stock
            batch_stock = None
            for detail, stock in all_batches:
                available = float(detail.available_quantity or 0)
                if available > 0:
                    batch_stock = (detail, stock)
                    break
            
            if not batch_stock:
                # Batch exists but has no available stock
                detail, stock = all_batches[0]
                available = float(detail.available_quantity or 0)
                total = float(detail.quantity or 0)
                reserved = float(detail.reserved_quantity or 0)
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Batch '{batch_number_clean}' for product {item.product_code} has no available stock. (Total: {total}, Reserved: {reserved}, Available: {available})"
                )
            
            detail, stock = batch_stock
            available_qty = Decimal(str(detail.available_quantity or 0))
            if detail.expiry_date and detail.expiry_date <= today:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Batch '{batch_number_clean}' of product {item.product_code} expired on {detail.expiry_date}"
                )

            # Free goods leave the depot too
            needed_qty = Decimal(str(item.total_quantity if item.total_quantity is not None else (item.quantity or 0) + (item.free_goods or 0)))
            if needed_qty > available_qty:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Quantity {needed_qty} exceeds available stock {available_qty} for batch '{batch_number_clean}' of product {item.product_code}"
                )

        order = models.Order(
            depot_code=depot.code,
            depot_name=depot.name,
            customer_id=order_data.customer_id,
            customer_name=order_data.customer_name,
            customer_code=order_data.customer_code,
            pso_id=order_data.pso_id,
            pso_name=order_data.pso_name,
            pso_code=order_data.pso_code,
            route_code=order_data.route_code,
            route_name=order_data.route_name,
            delivery_date=order_data.delivery_date,
            # A new order always starts as a draft; validation moves it on (client status is ignored).
            status=models.OrderStatusEnum.DRAFT,
            delivery_status=Delivery.ORDER_CREATED,
            notes=order_data.notes,
        )

        for item in order_data.items:
            order.items.append(map_item_to_model(item, order))

        db.add(order)
        db.flush()  # Flush to get the order ID without committing
        
        # Generate order number in format "order-{id}" (lowercase)
        if not order.order_number:
            order.order_number = f"order-{order.id}"
        
        db.commit()
        db.refresh(order)
        AuditService.log_action(
            db,
            entity_type="order",
            entity_id=str(order.id),
            action="CREATE",
            user=user,
            new_value={"order_number": order.order_number, "customer_code": order.customer_code},
        )
        db.commit()
        return order
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        logger.exception("Error creating order")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create order"
        )


@router.put("/{order_id:int}", response_model=schemas.Order)
def update_order(
    order_id: int,
    order_update: schemas.OrderUpdate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
) -> schemas.Order:
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    ensure_order_visible(db, user, order)
    # Printed/assigned/delivered orders are frozen; a validated order may still be corrected (it is then re-validated).
    _ensure_order_editable(order, "edited", _EDITABLE_DELIVERY_CODES + (Delivery.VALIDATED,))
    before_snapshot = _order_stock_snapshot(order)
    order_depot = (
        db.query(models.Depot).filter(models.Depot.code == order.depot_code).first() if order.depot_code else None
    )
    if order_update.depot_code is not None and order_update.depot_code != order.depot_code:
        order_depot = _resolve_order_depot(db, user, order_update.depot_code)

    # MANDATORY: Route validation - If route_code is being updated, it must not be empty
    if order_update.route_code is not None:
        if order_update.route_code.strip() == '':
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Route is required. Please select a route before saving the order."
            )
    # If route_code is not being updated, ensure existing route is still valid
    elif not order.route_code or order.route_code.strip() == '':
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Route is required. Please select a route before saving the order."
        )
    
    # Validate batch stock for each item if items are being updated
    if order_update.items:
        from app.models import ProductItemStock, ProductItemStockDetail, Product
        from sqlalchemy import func
        
        # Get existing items in the order to calculate what's already reserved
        existing_items_by_batch = {}
        existing_items_map = {existing_item.id: existing_item for existing_item in order.items}
        for existing_item in order.items:
            if existing_item.batch_number and existing_item.product_code:
                key = f"{existing_item.product_code}_{existing_item.batch_number}"
                existing_items_by_batch[key] = existing_items_by_batch.get(key, 0) + float(existing_item.quantity or 0)
        
        for item in order_update.items:
            # Check if this is an existing item and if we're only updating non-stock fields
            is_existing_item = item.id and item.id in existing_items_map
            existing_item = existing_items_map.get(item.id) if is_existing_item else None
            
            # Skip batch validation if:
            # 1. Item already exists AND existing item has no batch (legacy data) AND we're not adding one
            # 2. Item already exists AND we're not changing batch_number, quantity, or product_code
            skip_batch_validation = False
            if is_existing_item and existing_item:
                # FIRST: If existing item has no batch and we're not adding one, skip validation (legacy data)
                existing_has_batch = existing_item.batch_number and (existing_item.batch_number or "").strip()
                item_has_batch = item.batch_number and (item.batch_number or "").strip()
                
                if not existing_has_batch and not item_has_batch:
                    skip_batch_validation = True
                else:
                    # Use existing batch_number if not provided in payload for comparison
                    item_batch = item.batch_number or existing_item.batch_number
                    existing_batch = existing_item.batch_number or ""
                    
                    batch_changed = (item_batch or "").strip() != (existing_batch or "").strip()
                    quantity_changed = item.quantity != existing_item.quantity
                    product_changed = item.product_code != existing_item.product_code
                    
                    # If we're only updating selected or other non-stock fields, skip validation
                    if not batch_changed and not quantity_changed and not product_changed:
                        skip_batch_validation = True
            
            # Only validate batch if we're not skipping validation
            if not skip_batch_validation:
                # Use existing batch_number if not provided in payload
                batch_to_validate = item.batch_number
                if not batch_to_validate and existing_item:
                    batch_to_validate = existing_item.batch_number
                
                if not (batch_to_validate or "").strip():
                    # Auto batch: validation takes the earliest-expiry stock of the order's depot.
                    if order_depot is not None:
                        needed = Decimal(str(item.total_quantity if item.total_quantity is not None else (item.quantity or 0) + (item.free_goods or 0)))
                        _check_auto_batch_stock(db, order_depot, item.product_code, needed, business_today())
                    continue
                
                # Find product by code
                product = db.query(Product).filter(
                    (Product.code == item.product_code) | 
                    (Product.old_code == item.product_code) |
                    (Product.sku == item.product_code)
                ).first()
                
                if not product:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Product {item.product_code} not found"
                    )
                
                # Check if product has any numeric batches with stock (before validating specific batch)
                # No depot filtering - use central stock
                batch_check_query = db.query(ProductItemStockDetail, ProductItemStock).join(
                    ProductItemStock, ProductItemStockDetail.item_code == ProductItemStock.id
                ).filter(
                    ProductItemStock.product_id == product.id,
                    ProductItemStockDetail.available_quantity > 0
                )
                
                all_available_batches = batch_check_query.all()
                has_numeric_batch_with_stock = False
                for detail, stock in all_available_batches:
                    batch_no = (detail.batch_no or "").strip()
                    if batch_no and batch_no.isdigit() and (detail.available_quantity or 0) > 0:
                        has_numeric_batch_with_stock = True
                        break
                
                if not has_numeric_batch_with_stock:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Product {item.product_code} has no numeric batches with available stock. Products must have numeric batches with stock to be ordered."
                    )
                
                # Normalize batch number (trim whitespace, handle case)
                # Use batch_to_validate which may come from existing item
                batch_number_clean = (batch_to_validate or "").strip() if batch_to_validate else None
                if not batch_number_clean:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Batch number is required for product {item.product_code}. Products without batch numbers have no stock."
                    )
                
                # Validate batch number is numeric only
                if not batch_number_clean.isdigit():
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Batch number '{batch_number_clean}' for product {item.product_code} must be numeric only (digits only)."
                    )
                
                # Check batch stock availability - first get all batches (including 0 stock) for better error messages
                # Get all batches for this product and match in Python (exact match for numeric batches)
                query_all = db.query(ProductItemStockDetail, ProductItemStock).join(
                    ProductItemStock, ProductItemStockDetail.item_code == ProductItemStock.id
                ).filter(
                    ProductItemStock.product_id == product.id
                )
                if order_depot:
                    query_all = query_all.filter(ProductItemStock.depot_id == order_depot.id)

                # Get all batches and filter by batch number (exact match, numeric only)
                all_batches_raw = query_all.all()
                all_batches = []
                for detail, stock in all_batches_raw:
                    batch_no_clean = (detail.batch_no or "").strip()
                    # Only match numeric batch numbers
                    if batch_no_clean.isdigit() and batch_no_clean == batch_number_clean:
                        all_batches.append((detail, stock))
                
                if not all_batches:
                    # Try to find any batches for this product to help debug
                    debug_query = db.query(ProductItemStockDetail.batch_no).join(
                        ProductItemStock, ProductItemStockDetail.item_code == ProductItemStock.id
                    ).filter(ProductItemStock.product_id == product.id)
                    if order_depot:
                        debug_query = debug_query.filter(ProductItemStock.depot_id == order_depot.id)
                    available_batches= [b[0] for b in debug_query.distinct().all() if b[0]]
                    batches_msg = f" Available batches: {', '.join(available_batches[:5])}" if available_batches else ""
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Batch '{batch_number_clean}' for product {item.product_code} not found.{batches_msg}"
                    )
                
                # Find batch with available stock
                batch_stock = None
                for detail, stock in all_batches:
                    available = float(detail.available_quantity or 0)
                    if available > 0:
                        batch_stock = (detail, stock)
                        break
                
                if not batch_stock:
                    # Batch exists but has no available stock
                    detail, stock = all_batches[0]
                    available = float(detail.available_quantity or 0)
                    total = float(detail.quantity or 0)
                    reserved = float(detail.reserved_quantity or 0)
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Batch '{batch_number_clean}' for product {item.product_code} has no available stock. (Total: {total}, Reserved: {reserved}, Available: {available})"
                    )
                
                detail, stock = batch_stock
                available_qty = float(detail.available_quantity or 0)
                
                # Calculate how much of this batch is already in the order (excluding the item being updated)
                batch_key = f"{item.product_code}_{batch_number_clean}"
                
                # Check if this is updating an existing item
                existing_item_qty = 0
                if item.id:
                    existing_item = db.query(models.OrderItem).filter(models.OrderItem.id == item.id).first()
                    if existing_item:
                        # If updating the same batch, add back its old quantity
                        if existing_item.batch_number == item.batch_number and existing_item.product_code == item.product_code:
                            existing_item_qty = float(existing_item.quantity or 0)
                
                # Calculate other items in order using this batch (excluding the item being updated)
                other_items_qty = existing_items_by_batch.get(batch_key, 0) - existing_item_qty
                
                # Effective available = current available + existing item qty (if updating) - other items already in order
                effective_available = available_qty + existing_item_qty - other_items_qty
                
                # Ensure effective available is not negative
                effective_available = max(0, effective_available)
                
                if item.quantity > effective_available:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Quantity {item.quantity} exceeds available stock {effective_available:.2f} for batch {batch_number_clean} of product {item.product_code}. (Stock available: {available_qty}, Already reserved in this order: {other_items_qty})"
                    )

    if order_depot is not None and order_depot.code != order.depot_code:
        order.depot_code = order_depot.code
        order.depot_name = order_depot.name
    if order_update.customer_id is not None:
        order.customer_id = order_update.customer_id
    if order_update.customer_name is not None:
        order.customer_name = order_update.customer_name
    if order_update.customer_code is not None:
        order.customer_code = order_update.customer_code
    if order_update.pso_id is not None:
        order.pso_id = order_update.pso_id
    if order_update.pso_name is not None:
        order.pso_name = order_update.pso_name
    if order_update.pso_code is not None:
        order.pso_code = order_update.pso_code
    if order_update.route_code is not None:
        order.route_code = order_update.route_code
    if order_update.route_name is not None:
        order.route_name = order_update.route_name
    if order_update.delivery_date is not None:
        order.delivery_date = order_update.delivery_date
    if order_update.notes is not None:
        order.notes = order_update.notes
    # order_update.status is ignored: status changes only through validation and the status service.

    if order_update.items is not None:
        existing_items = {item.id: item for item in order.items}
        keep_ids = set()

        for item_data in order_update.items:
            if item_data.id and item_data.id in existing_items:
                item = existing_items[item_data.id]
                item.product_code = item_data.product_code  # Updated from old_code
                item.product_name = item_data.product_name
                item.pack_size = item_data.pack_size
                item.quantity = item_data.quantity
                item.free_goods = item_data.free_goods or 0
                item.total_quantity = item_data.total_quantity or (item_data.quantity + (item_data.free_goods or 0))
                item.batch_number = item_data.batch_number  # Added batch_number
                item.current_stock = item_data.current_stock  # Added current_stock
                item.trade_price = item_data.trade_price
                item.unit_price = item_data.unit_price or item_data.trade_price
                item.discount_percent = item_data.discount_percent or 0
                item.delivery_date = item_data.delivery_date
                item.selected = item_data.selected
                keep_ids.add(item.id)
            else:
                new_item = map_item_to_model(item_data, order)
                db.add(new_item)
                db.flush()
                keep_ids.add(new_item.id)

        for existing_id, existing_item in list(existing_items.items()):
            if existing_id not in keep_ids:
                order.items.remove(existing_item)
                db.delete(existing_item)

    db.flush()
    if _order_stock_snapshot(order) != before_snapshot and st.delivery_code(order) in (Delivery.VALIDATED, Delivery.PENDING_APPROVAL):
        # Items changed after validation: give the stock back and require a new validation.
        StockReservationService.release_for_order(db, order.id, user)
        StatusTransitionService.transition(db, order, "EDIT", user, force=True, reason="Order edited after validation")
        order.validation_status = None
        order.requires_approval = False
        if order.status in (models.OrderStatusEnum.APPROVED, models.OrderStatusEnum.PARTIALLY_APPROVED):
            order.status = models.OrderStatusEnum.SUBMITTED

    db.commit()
    db.refresh(order)
    AuditService.log_action(
        db,
        entity_type="order",
        entity_id=str(order_id),
        action="UPDATE",
        user=user,
        new_value={"status": order.status.value if order.status else None, "route_code": order.route_code},
    )
    db.commit()
    return order


@router.delete("/{order_id:int}", status_code=status.HTTP_204_NO_CONTENT)
def delete_order(
    order_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
) -> None:
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    ensure_order_visible(db, user, order)
    _ensure_order_editable(order, "deleted")
    if order.memo_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This order already has a memo number; cancel it instead of deleting it.",
        )
    StockReservationService.release_for_order(db, order_id, user)
    AuditService.log_action(
        db,
        entity_type="order",
        entity_id=str(order_id),
        action="DELETE",
        user=user,
        old_value={"order_number": order.order_number},
    )
    db.delete(order)
    db.commit()


@router.post("/validate", response_model=schemas.OrderValidationResponse)
def validate_orders(
    payload: schemas.OrderValidationRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("orders.validate")),
) -> schemas.OrderValidationResponse:
    if not payload.order_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No orders selected for validation")

    from sqlalchemy.orm import joinedload
    orders = (
        db.query(models.Order)
        .options(joinedload(models.Order.items))
        .filter(models.Order.id.in_(payload.order_ids))
        .all()
    )

    if not orders:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No matching orders found")

    generated_number = payload.order_number or generate_order_number()

    for order in orders:
        ensure_order_visible(db, user, order)
        selected_items = [item for item in order.items if item.selected]
        if not selected_items:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Order {order.id} has no selected items to validate",
            )
    _ensure_event_allowed_for_all(orders, "VALIDATE", "validate (already printed or assigned)")

    for order in orders:
        if not order.order_number:
            order.order_number = generated_number
        # Issues the memo number only when validation passes.
        OrderValidationService.validate_order(db, order, user)

    refreshed = (
        db.query(models.Order)
        .filter(models.Order.id.in_(payload.order_ids))
        .order_by(models.Order.created_at.desc())
        .all()
    )

    return schemas.OrderValidationResponse(order_number=generated_number, orders=refreshed)


@router.get("/route-wise/all", response_model=List[schemas.RouteWiseOrderResponse])
def get_all_route_wise_orders(
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
) -> List[schemas.RouteWiseOrderResponse]:
    """Get all route-wise orders grouped by route"""
    from sqlalchemy import func
    from decimal import Decimal
    from app.models import Route
    from sqlalchemy.orm import joinedload
    
    # Get all active routes
    routes_query = db.query(models.Route).filter(models.Route.status == "Active")
    routes_query = apply_depot_id_filter(routes_query, user, models.Route.depot_id)
    routes = routes_query.order_by(models.Route.route_id).all()
    
    result = []
    for route in routes:
        # Get approved orders for this route (including loaded ones for stats, but exclude from items)
        # Order by most recent first
        # IMPORTANT: Use joinedload to ensure items are loaded correctly
        all_orders = (
            db.query(models.Order)
            .options(joinedload(models.Order.items))
            .filter(
                models.Order.route_code == route.route_id,
                models.Order.status.in_([models.OrderStatusEnum.APPROVED, models.OrderStatusEnum.PARTIALLY_APPROVED])
            )
            .order_by(models.Order.created_at.desc())
            .all()
        )
        
        # Only show validated and unloaded orders for the items list
        # validated=True means all items were selected during validation (fully validated)
        validated_unloaded_orders = [o for o in all_orders if o.validated == True and (o.loaded == False or o.loaded is None)]
        
        # Legacy validated orders without a memo number get one (new orders get it at validation)
        missing_memo = [o for o in validated_unloaded_orders if not o.memo_number]
        for order in missing_memo:
            order.memo_number = generate_memo_number(db)
        if missing_memo:
            db.commit()
        
        # Build route-wise items (only from validated and unloaded orders)
        items = []
        for order in validated_unloaded_orders:
            for item in order.items:
                if not item.selected:
                    continue
                    
                unit_price = pricing.unit_price_of(item)
                total_price = pricing.line_amount(item)
                
                items.append(schemas.RouteWiseOrderItemResponse(
                    id=item.id,
                    order_id=order.id,
                    order_number=order.order_number,
                    memo_number=order.memo_number,
                    product_code=item.product_code,
                    size=item.pack_size,
                    free_goods=item.free_goods or 0,
                    total_quantity=item.total_quantity or (item.quantity + (item.free_goods or 0)),
                    unit_price=unit_price,
                    discount_percent=item.discount_percent or 0,
                    total_price=total_price,
                    customer_name=order.customer_name,
                    customer_code=order.customer_code,
                    route_code=route.route_id,
                    route_name=route.name,
                    validated=order.validated,
                    printed=order.printed,
                    printed_at=order.printed_at.isoformat() if order.printed_at else None,
                    postponed=order.postponed or False,
                    assigned_to=order.assigned_to,
                    assigned_vehicle=order.assigned_vehicle,
                    loaded=order.loaded,
                    loaded_at=order.loaded_at.isoformat() if order.loaded_at else None,
                    pso_name=order.pso_name,
                    pso_code=order.pso_code,
                    delivery_date=order.delivery_date,
                ))
        
        # Calculate statistics - items list shows unloaded orders, but stats count all orders
        # Items list: only validated and unloaded orders (for display)
        total_order = len(validated_unloaded_orders)
        validated = len([o for o in validated_unloaded_orders if o.validated == True])
        printed = len([o for o in validated_unloaded_orders if o.printed == True])
        pending_print = validated - printed  # Only validated orders can be printed
        
        # Loaded/assigned count: count from ALL orders (including loaded ones) for accurate stats
        # This ensures the "Assigned" tile count increases when orders are assigned
        loaded = len([o for o in all_orders if o.loaded == True and o.validated == True])
        
        postponed = len([o for o in validated_unloaded_orders if getattr(o, 'postponed', False) == True])
        today = business_today()
        loaded_today = len([o for o in all_orders if o.loaded == True and o.loading_date == today])

        stats = schemas.RouteWiseOrderStats(
            total_order=total_order,
            validated=validated,
            printed=printed,
            pending_print=max(0, pending_print),
            loaded=loaded,
            postponed=postponed,
            loaded_today=loaded_today,
        )
        
        result.append(schemas.RouteWiseOrderResponse(
            route_code=route.route_id,
            route_name=route.name,
            items=items,
            stats=stats
        ))
    
    return result


@router.get("/route-wise/{route_code}", response_model=schemas.RouteWiseOrderResponse)
def get_route_wise_orders(
    route_code: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
) -> schemas.RouteWiseOrderResponse:
    """Get route-wise orders with statistics"""
    from sqlalchemy import func, case
    from decimal import Decimal
    
    # Get approved orders for the route
    # Order by most recent first
    orders_query = (
        db.query(models.Order)
        .filter(
            models.Order.route_code == route_code,
            models.Order.status.in_([models.OrderStatusEnum.APPROVED, models.OrderStatusEnum.PARTIALLY_APPROVED]),
            models.Order.loaded == False  # Only unloaded orders
        )
        .order_by(models.Order.created_at.desc())
    )
    orders = apply_depot_code_filter(orders_query, user, models.Order.depot_code, db).all()
    
    # Build route-wise items
    items = []
    for order in orders:
        for item in order.items:
            if not item.selected:
                continue
                
            unit_price = pricing.unit_price_of(item)
            total_price = pricing.line_amount(item)
            
            items.append(schemas.RouteWiseOrderItemResponse(
                id=item.id,
                order_id=order.id,
                order_number=order.order_number,
                memo_number=order.memo_number,
                product_code=item.product_code,
                size=item.pack_size,
                free_goods=item.free_goods or 0,
                total_quantity=item.total_quantity or (item.quantity + (item.free_goods or 0)),
                unit_price=unit_price,
                discount_percent=item.discount_percent or 0,
                total_price=total_price,
                customer_name=order.customer_name,
                customer_code=order.customer_code,
                route_code=order.route_code,
                route_name=order.route_name,
                validated=order.validated,
                printed=order.printed,
                printed_at=order.printed_at.isoformat() if order.printed_at else None,
                postponed=order.postponed or False,
                assigned_to=order.assigned_to,
                assigned_vehicle=order.assigned_vehicle,
                loaded=order.loaded,
                loaded_at=order.loaded_at.isoformat() if order.loaded_at else None,
                pso_name=order.pso_name,
                pso_code=order.pso_code,
                delivery_date=order.delivery_date,
            ))
    
    # Calculate statistics
    total_order = len(orders)
    validated = sum(1 for o in orders if o.validated)
    printed = sum(1 for o in orders if o.printed)
    pending_print = validated - printed
    # Count assigned orders (have assigned_to and assigned_vehicle) - matches Assigned Order List count
    # This counts individual orders, not loading groups
    loaded = sum(1 for o in orders if o.assigned_to is not None and o.assigned_vehicle is not None)
    postponed = sum(1 for o in orders if o.postponed or False)
    
    stats = schemas.RouteWiseOrderStats(
        total_order=total_order,
        validated=validated,
        printed=printed,
        pending_print=max(0, pending_print),
        loaded=loaded,
        postponed=postponed,
    )
    
    return schemas.RouteWiseOrderResponse(items=items, stats=stats)


@router.post("/route-wise/print", status_code=status.HTTP_200_OK)
def print_route_wise_orders(
    payload: schemas.RouteWisePrintRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Generate and return combined PDF: packing report + individual invoice reports for selected orders"""
    from datetime import datetime
    from fastapi.responses import Response
    from app.reports.packing_report import generate_packing_report
    from app.reports.invoice_report import generate_invoice_report
    from app.models import Company, Depot, Customer
    from pypdf import PdfWriter, PdfReader
    import io
    import logging
    
    logger = logging.getLogger(__name__)
    
    try:
        # Only memos not yet printed, unless a reprint (a fresh copy) is asked for
        query = db.query(models.Order).filter(models.Order.id.in_(payload.order_ids))
        if payload.reprint:
            query = query.filter(models.Order.printed == True)
        else:
            query = query.filter(models.Order.printed == False)
        orders = query.all()

        if not orders:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "None of the selected memos has been printed yet. Print them first."
                    if payload.reprint
                    else "No pending print orders found. All selected orders may already be printed."
                ),
            )
        for order in orders:
            ensure_order_visible(db, user, order)
        # Only validated orders can be printed (the memo number is issued at validation).
        _ensure_event_allowed_for_all(orders, "PRINT_MEMO", "print (validate the order first)")

        # Legacy validated orders without a memo number get one now
        missing_memo = [o for o in orders if not o.memo_number]
        for order in missing_memo:
            order.memo_number = generate_memo_number(db)
        if missing_memo:
            db.commit()
        
        # Eager load items to avoid lazy loading issues
        for order in orders:
            _ = order.items  # Trigger lazy load
        
        # Get company info (no depot filtering - use central store)
        company = db.query(models.Company).first()  # Get first company if available
        
        # Always use RENATA LIMITED for invoice reports
        company_name = "RENATA LIMITED"
        company_address = company.address if company else "BLOCK-C, ROAD-6, HOUSE-39, DHOUR, TURAG, DHAKA-1230"
        company_phone = company.phone if company else "8981868, 8981813"
        depot_name = orders[0].depot_name if orders and orders[0].depot_name else "CENTRAL STORE"
        route_name = orders[0].route_name if orders else ""
        area = route_name  # Use route name as area
        
        logger.info(f"Generating reports for {len(orders)} orders, route: {route_name}")
        
        # Create PDF writer to merge all PDFs
        pdf_writer = PdfWriter()
        
        # 1. Generate packing summary report
        try:
            packing_pdf_bytes = generate_packing_report(
                orders=orders,
                company_name=company_name,
                depot_name=depot_name,
                route_name=route_name,
                area=area
            )
            
            if not packing_pdf_bytes or len(packing_pdf_bytes) == 0:
                logger.error("Generated packing PDF is empty")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to generate packing report: empty result"
                )
            
            # Add packing report to merged PDF
            packing_pdf_reader = PdfReader(io.BytesIO(packing_pdf_bytes))
            for page in packing_pdf_reader.pages:
                pdf_writer.add_page(page)
            
            logger.info(f"Packing report generated successfully, size: {len(packing_pdf_bytes)} bytes")
            
        except Exception as e:
            logger.error(f"Error generating packing report: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to generate packing report: {str(e)}"
            )
        
        # 2. Generate individual invoice reports for each selected order
        invoice_count = 0
        invoice_errors = []
        for order in orders:
            try:
                # Ensure order has items loaded
                if not hasattr(order, 'items') or not order.items:
                    logger.warning(f"Order {order.id} has no items, skipping invoice generation")
                    invoice_errors.append(f"Order {order.id} (memo: {order.memo_number}): No items found")
                    continue
                
                # Get customer details
                customer = None
                customer_code = getattr(order, 'customer_code', None) or getattr(order, 'customer_id', None)
                if customer_code:
                    customer = db.query(models.Customer).filter(models.Customer.code == customer_code).first()
                
                customer_address = customer.address if customer else getattr(order, 'customer_address', '') or ''
                customer_phone = customer.phone if customer else ''
                
                logger.info(f"Generating invoice report for order {order.id} (memo: {order.memo_number}), items: {len(order.items)}")
                
                # Generate invoice report for this order
                try:
                    invoice_pdf_bytes = generate_invoice_report(
                        order=order,
                        db=db,  # Pass database session
                        company_name=company_name,
                        company_address=company_address,
                        company_phone=company_phone,
                        depot_name=depot_name,
                        customer_address=customer_address,
                        customer_phone=customer_phone
                    )
                except Exception as gen_error:
                    logger.error(f"Error in generate_invoice_report for order {order.id}: {str(gen_error)}", exc_info=True)
                    invoice_errors.append(f"Order {order.id} (memo: {order.memo_number}): Generation failed - {str(gen_error)}")
                    continue
                
                if not invoice_pdf_bytes:
                    logger.warning(f"generate_invoice_report returned None for order {order.id}")
                    invoice_errors.append(f"Order {order.id} (memo: {order.memo_number}): Empty PDF returned")
                    continue
                
                if len(invoice_pdf_bytes) == 0:
                    logger.warning(f"Empty invoice PDF bytes for order {order.id}")
                    invoice_errors.append(f"Order {order.id} (memo: {order.memo_number}): Empty PDF bytes")
                    continue
                
                # Add invoice report to merged PDF
                try:
                    invoice_pdf_reader = PdfReader(io.BytesIO(invoice_pdf_bytes))
                    page_count = len(invoice_pdf_reader.pages)
                    
                    if page_count == 0:
                        logger.warning(f"Invoice PDF has no pages for order {order.id}")
                        invoice_errors.append(f"Order {order.id} (memo: {order.memo_number}): PDF has no pages")
                        continue
                    
                    for page in invoice_pdf_reader.pages:
                        pdf_writer.add_page(page)
                    
                    invoice_count += 1
                    logger.info(f"Invoice report generated successfully for order {order.id} (memo: {order.memo_number}), {page_count} pages added")
                except Exception as read_error:
                    logger.error(f"Error reading/adding invoice PDF for order {order.id}: {str(read_error)}", exc_info=True)
                    invoice_errors.append(f"Order {order.id} (memo: {order.memo_number}): PDF read failed - {str(read_error)}")
                    continue
                    
            except Exception as e:
                logger.error(f"Unexpected error generating invoice report for order {order.id}: {str(e)}", exc_info=True)
                invoice_errors.append(f"Order {order.id} (memo: {order.memo_number}): Unexpected error - {str(e)}")
                continue
        
        logger.info(f"Generated {invoice_count} invoice reports out of {len(orders)} orders")
        if invoice_errors:
            logger.warning(f"Invoice generation errors: {', '.join(invoice_errors)}")
        
        # 3. Merge all PDFs into one
        try:
            merged_pdf_buffer = io.BytesIO()
            pdf_writer.write(merged_pdf_buffer)
            merged_pdf_buffer.seek(0)
            merged_pdf_bytes = merged_pdf_buffer.getvalue()
            
            if not merged_pdf_bytes or len(merged_pdf_bytes) == 0:
                logger.error("Merged PDF is empty")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to merge PDFs: empty result"
                )
            
            logger.info(f"Merged PDF generated successfully, size: {len(merged_pdf_bytes)} bytes, pages: {len(pdf_writer.pages)}")
            
        except Exception as e:
            logger.error(f"Error merging PDFs: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to merge PDFs: {str(e)}"
            )
        
        # Mark orders as printed
        for order in orders:
            StatusTransitionService.transition(db, order, "PRINT_MEMO", user, force=True)
            order.printed = True
            order.printed_at = datetime.utcnow()
        
        db.commit()

        AuditService.log_action(
            db,
            entity_type="order",
            entity_id=",".join(str(o.id) for o in orders),
            action="REPRINT" if payload.reprint else "PRINT",
            user=user,
            new_value={"order_ids": [o.id for o in orders], "count": len(orders)},
        )
        db.commit()
        
        # Return merged PDF as response
        return Response(
            content=merged_pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="packing_report_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.pdf"'
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in print_route_wise_orders: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error: {str(e)}"
        )


@router.post("/route-wise/assign", status_code=status.HTTP_200_OK)
def assign_route_wise_orders(
    payload: schemas.RouteWiseAssignRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Assign orders to employee and vehicle"""
    from datetime import datetime, date
    from sqlalchemy import func

    # Verify employee and vehicle exist
    employee = db.query(models.Employee).filter(models.Employee.id == payload.employee_id).first()
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    
    vehicle = db.query(models.Vehicle).filter(models.Vehicle.id == payload.vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    
    orders = (
        db.query(models.Order)
        .filter(models.Order.id.in_(payload.order_ids))
        .all()
    )
    
    if not orders:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No orders found")
    
    for order in orders:
        ensure_order_visible(db, user, order)
    # Only printed memos (or postponed ones being re-attempted) can go on a loading.
    _ensure_event_allowed_for_all(orders, "ASSIGN", "assign (print the memo first; already assigned orders cannot be re-assigned)")

    # Loading number format: YYYYMMDD-XXXX (e.g., 20251125-0001), from a locked daily sequence
    today = business_today()

    # Get unique route codes from orders
    route_codes_in_orders = list(set([o.route_code for o in orders if o.route_code]))
    route_codes = payload.route_codes if payload.route_codes else route_codes_in_orders
    
    # Append route codes to loading number if multiple routes
    if len(route_codes) > 1:
        route_suffix = "-" + "-".join(sorted(route_codes))[:20]  # Limit length
        loading_number = numbering.next_loading_number(db, today, route_suffix)
    else:
        loading_number = numbering.next_loading_number(db, today)
    
    # Get route code and area from first order
    route_code = orders[0].route_code if orders else None
    route_name = orders[0].route_name if orders else None
    
    # Assign orders with loading number
    for order in orders:
        StatusTransitionService.transition(db, order, "ASSIGN", user, force=True)
        order.assigned_to = payload.employee_id
        order.assigned_vehicle = payload.vehicle_id
        order.loaded = True
        order.loaded_at = datetime.utcnow()
        order.assignment_date = datetime.utcnow()
        order.loading_number = loading_number
        order.loading_date = today
        # Show all routes in area if multiple routes
        if len(route_codes) > 1:
            order.area = ", ".join(sorted(route_codes))
        else:
            order.area = route_name or route_code or "N/A"
    
    db.commit()

    # Create trip assignment automatically
    try:
        from app.models import Route, Driver, Trip, TransportExpense, RouteStop
        from haversine import haversine, Unit
        
        # Helper function to calculate route distance
        def calc_route_distance(route_id: int) -> float:
            stops = db.query(RouteStop).filter(
                RouteStop.route_id == route_id
            ).order_by(RouteStop.stop_sequence).all()
            
            if len(stops) < 2:
                return 0.0
            
            total_distance = 0.0
            for i in range(len(stops) - 1):
                stop1 = stops[i]
                stop2 = stops[i + 1]
                
                if stop1.latitude and stop1.longitude and stop2.latitude and stop2.longitude:
                    point1 = (float(stop1.latitude), float(stop1.longitude))
                    point2 = (float(stop2.latitude), float(stop2.longitude))
                    distance_km = haversine(point1, point2, unit=Unit.KILOMETERS)
                    total_distance += distance_km
            
            return round(total_distance, 2)
        
        # Helper function to generate trip number
        def gen_trip_number() -> str:
            return numbering.next_trip_number(db, today)
        
        # Find route by route_code
        route = None
        if route_code:
            route = db.query(Route).filter(Route.route_id == route_code).first()
        
        # Find driver - employees and drivers are separate, so just get any available driver
        # Or try to match by name if employee name matches driver name
        driver = None
        employee = db.query(models.Employee).filter(models.Employee.id == payload.employee_id).first()
        
        if employee:
            # Try to find driver by matching first name and last name
            driver = db.query(Driver).filter(
                Driver.first_name == employee.first_name,
                Driver.last_name == employee.last_name
            ).first()
        
        # If no match, get any available driver
        if not driver:
            driver = db.query(Driver).filter(Driver.status == "Available", Driver.is_active == True).first()
        
        # If still no driver, get any active driver
        if not driver:
            driver = db.query(Driver).filter(Driver.is_active == True).first()
        
        # Create trip even if route or driver is missing (with defaults)
        if not route:
            logger.warning("Route not found for route_code %s", route_code)
        if not driver:
            logger.warning("No driver found for employee_id %s", payload.employee_id)
        
        # Only create trip if we have both route and driver
        if route and driver:
            # Calculate distance
            distance_km = calc_route_distance(route.id)
            
            # Calculate estimated fuel cost
            estimated_fuel_cost = 0.0
            if hasattr(vehicle, 'fuel_rate') and vehicle.fuel_rate and distance_km > 0:
                estimated_fuel_cost = float(vehicle.fuel_rate) * distance_km
            
            # Generate trip number
            trip_number = gen_trip_number()
            
            # Create trip for the first order
            trip_data = {
                "trip_number": trip_number,
                "delivery_id": orders[0].id,  # Link to first order
                "vehicle_id": payload.vehicle_id,
                "driver_id": driver.id,
                "route_id": route.id,
                "trip_date": today,
                "distance_km": distance_km,
                "estimated_fuel_cost": estimated_fuel_cost,
                "status": "Scheduled",
                "notes": f"Auto-created from order assignment. Loading Number: {loading_number}"
            }
            
            db_trip = Trip(**trip_data)
            db.add(db_trip)
            db.flush()  # Flush to get trip.id
            
            # Create auto-calculated fuel expense
            if estimated_fuel_cost > 0:
                fuel_expense = TransportExpense(
                    trip_id=db_trip.id,
                    expense_type="fuel",
                    amount=estimated_fuel_cost,
                    description=f"Auto-calculated fuel cost for {distance_km} km (Loading: {loading_number})",
                    expense_date=today,
                    is_auto_calculated=True
                )
                db.add(fuel_expense)
            
            db.commit()
    except Exception:
        # The assignment is already committed; only the half-made trip is discarded.
        db.rollback()
        logger.exception("Error creating trip assignment for loading %s", loading_number)
    
    AuditService.log_action(
        db,
        entity_type="order",
        entity_id=loading_number,
        action="ASSIGN",
        user=user,
        new_value={
            "order_ids": payload.order_ids,
            "employee_id": payload.employee_id,
            "vehicle_id": payload.vehicle_id,
            "loading_number": loading_number,
        },
    )
    db.commit()

    return {
        "message": f"Assigned {len(orders)} order(s) to {employee.first_name} {employee.last_name} and vehicle {vehicle.registration_number}",
        "order_ids": payload.order_ids,
        "employee_id": payload.employee_id,
        "vehicle_id": payload.vehicle_id,
        "loading_number": loading_number,
        "assigned_at": datetime.utcnow().isoformat(),
    }


@router.post("/assigned/from-barcodes", status_code=status.HTTP_200_OK)
def create_assigned_order_list_from_barcodes(
    payload: schemas.BarcodeAssignRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Create assigned order list by scanning memo barcodes"""
    from datetime import datetime, date
    from sqlalchemy import func
    
    # Verify employee and vehicle exist
    employee = db.query(models.Employee).filter(models.Employee.id == payload.employee_id).first()
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    
    vehicle = db.query(models.Vehicle).filter(models.Vehicle.id == payload.vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    
    # Find orders by memo numbers
    orders = (
        db.query(models.Order)
        .filter(models.Order.memo_number.in_(payload.memo_numbers))
        .all()
    )
    
    if not orders:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=f"No orders found with the provided memo numbers"
        )
    
    for order in orders:
        ensure_order_visible(db, user, order)
    # Only printed memos (or postponed ones being re-attempted) can go on a loading.
    _ensure_event_allowed_for_all(orders, "ASSIGN", "assign (print the memo first; already assigned orders cannot be re-assigned)")

    # Check if all memo numbers were found
    found_memo_numbers = {o.memo_number for o in orders if o.memo_number}
    missing_memos = set(payload.memo_numbers) - found_memo_numbers
    if missing_memos:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Orders not found for memo numbers: {', '.join(missing_memos)}"
        )
    
    # Generate unique loading number (same format as route-wise assignment)
    today = business_today()
    loading_number = numbering.next_loading_number(db, today)
    
    # Get route code and area from first order (if available)
    route_code = orders[0].route_code if orders else None
    route_name = orders[0].route_name if orders else None
    
    # Assign all orders with the same loading number
    assigned_order_ids = []
    for order in orders:
        StatusTransitionService.transition(db, order, "ASSIGN", user, force=True)
        order.assigned_to = payload.employee_id
        order.assigned_vehicle = payload.vehicle_id
        order.loaded = True
        order.loaded_at = datetime.utcnow()
        order.assignment_date = datetime.utcnow()
        order.loading_number = loading_number
        order.loading_date = today
        order.area = route_name or route_code or "N/A"
        assigned_order_ids.append(order.id)
    
    db.commit()

    # Create trip assignment automatically
    try:
        from app.models import Route, Driver, Trip, TransportExpense, RouteStop
        from haversine import haversine, Unit
        
        # Helper function to calculate route distance
        def calc_route_distance(route_id: int) -> float:
            stops = db.query(RouteStop).filter(
                RouteStop.route_id == route_id
            ).order_by(RouteStop.stop_sequence).all()
            
            if len(stops) < 2:
                return 0.0
            
            total_distance = 0.0
            for i in range(len(stops) - 1):
                stop1 = stops[i]
                stop2 = stops[i + 1]
                
                if stop1.latitude and stop1.longitude and stop2.latitude and stop2.longitude:
                    point1 = (float(stop1.latitude), float(stop1.longitude))
                    point2 = (float(stop2.latitude), float(stop2.longitude))
                    distance_km = haversine(point1, point2, unit=Unit.KILOMETERS)
                    total_distance += distance_km
            
            return round(total_distance, 2)
        
        # Helper function to generate trip number
        def gen_trip_number() -> str:
            return numbering.next_trip_number(db, today)
        
        # Find route by route_code from first order
        route = None
        if orders and orders[0].route_code:
            route = db.query(Route).filter(Route.route_id == orders[0].route_code).first()
        
        # Find driver - employees and drivers are separate, so match by name or get any available
        driver = None
        employee = db.query(models.Employee).filter(models.Employee.id == payload.employee_id).first()
        
        if employee:
            # Try to find driver by matching first name and last name
            driver = db.query(Driver).filter(
                Driver.first_name == employee.first_name,
                Driver.last_name == employee.last_name
            ).first()
        
        # If no match, get any available driver
        if not driver:
            driver = db.query(Driver).filter(Driver.status == "Available", Driver.is_active == True).first()
        
        # If still no driver, get any active driver
        if not driver:
            driver = db.query(Driver).filter(Driver.is_active == True).first()
        
        # Create trip even if route or driver is missing (with defaults)
        if not route:
            logger.warning("Route not found for route_code %s", route_code)
        if not driver:
            logger.warning("No driver found for employee_id %s", payload.employee_id)
        
        # Only create trip if we have both route and driver
        if route and driver:
            # Calculate distance
            distance_km = calc_route_distance(route.id)
            
            # Calculate estimated fuel cost
            estimated_fuel_cost = 0.0
            if hasattr(vehicle, 'fuel_rate') and vehicle.fuel_rate and distance_km > 0:
                estimated_fuel_cost = float(vehicle.fuel_rate) * distance_km
            
            # Generate trip number
            trip_number = gen_trip_number()
            
            # Create trip
            trip_data = {
                "trip_number": trip_number,
                "delivery_id": orders[0].id if orders else None,
                "vehicle_id": payload.vehicle_id,
                "driver_id": driver.id,
                "route_id": route.id,
                "trip_date": today,
                "distance_km": distance_km,
                "estimated_fuel_cost": estimated_fuel_cost,
                "status": "Scheduled",
                "notes": f"Auto-created from barcode assignment. Loading Number: {loading_number}"
            }
            
            db_trip = Trip(**trip_data)
            db.add(db_trip)
            db.flush()  # Flush to get trip.id
            
            # Create auto-calculated fuel expense
            if estimated_fuel_cost > 0:
                fuel_expense = TransportExpense(
                    trip_id=db_trip.id,
                    expense_type="fuel",
                    amount=estimated_fuel_cost,
                    description=f"Auto-calculated fuel cost for {distance_km} km (Loading: {loading_number})",
                    expense_date=today,
                    is_auto_calculated=True
                )
                db.add(fuel_expense)
            
            db.commit()
    except Exception:
        # The assignment is already committed; only the half-made trip is discarded.
        db.rollback()
        logger.exception("Error creating trip assignment for loading %s", loading_number)
    
    return {
        "message": f"Successfully created assigned order list with {len(orders)} order(s)",
        "loading_number": loading_number,
        "order_ids": assigned_order_ids,
        "memo_numbers": [o.memo_number for o in orders if o.memo_number],
        "employee_id": payload.employee_id,
        "vehicle_id": payload.vehicle_id,
        "assigned_at": datetime.utcnow().isoformat(),
    }


@router.get("/loading-report/{loading_number}")
def get_loading_report(loading_number: str, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    """Generate loading report PDF for a specific loading number"""
    from datetime import datetime
    from decimal import Decimal
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from io import BytesIO
    from fastapi.responses import Response
    
    # Get all orders with this loading number
    orders = (
        apply_depot_code_filter(db.query(models.Order), user, models.Order.depot_code, db)
        .filter(models.Order.loading_number == loading_number)
        .order_by(models.Order.order_number)
        .all()
    )
    
    if not orders:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No orders found for loading number {loading_number}")
    
    # Get employee and vehicle info from first order
    first_order = orders[0]
    employee = first_order.assigned_employee
    vehicle = first_order.assigned_vehicle_rel
    
    # Create PDF buffer with proper margins to prevent overlap
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch, leftMargin=0.5*inch, rightMargin=0.5*inch)
    story = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=colors.HexColor('#000000'),
        spaceAfter=6,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold'
    )
    
    # Company Header - Center aligned
    company_name = first_order.depot_name if first_order.depot_name else "CENTRAL STORE"
    story.append(Paragraph(company_name.upper(), title_style))
    story.append(Spacer(1, 0.15*inch))
    
    # Report Title - Center aligned
    report_title_style = ParagraphStyle(
        'ReportTitle',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=colors.HexColor('#000000'),
        spaceAfter=12,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold',
        leading=16
    )
    story.append(Paragraph("LOADING REPORT", report_title_style))
    story.append(Spacer(1, 0.25*inch))
    
    # Header Information Table
    employee_name = f"{employee.first_name} {employee.last_name or ''}".strip() if employee else "N/A"
    employee_code = employee.employee_id if employee else "N/A"
    vehicle_reg = vehicle.registration_number if vehicle else "N/A"
    loading_date = first_order.loading_date.strftime('%d/%m/%Y') if first_order.loading_date else datetime.utcnow().strftime('%d/%m/%Y')
    area = first_order.area or "N/A"
    
    # Truncate long text to prevent overlap in header
    depot_name = (first_order.depot_name[:25] if len(first_order.depot_name) > 25 else first_order.depot_name) if first_order.depot_name else "CENTRAL STORE"
    delivery_by = f"{employee_name} ({employee_code})"[:30] if len(f"{employee_name} ({employee_code})") > 30 else f"{employee_name} ({employee_code})"
    vehicle_reg_short = vehicle_reg[:15] if len(vehicle_reg) > 15 else vehicle_reg
    loading_number_short = loading_number[:15] if len(loading_number) > 15 else loading_number
    area_short = area[:20] if len(area) > 20 else area
    
    header_data = [
        ['Depot:', depot_name, 'Delivery By:', delivery_by],
        ['Van No.:', vehicle_reg_short, 'Loading No.:', loading_number_short],
        ['Date:', loading_date, 'Area:', area_short],
    ]
    
    # Calculate header table width to fit A4 (8.27 inches, with 0.5 inch margins = 7.27 inches usable)
    header_table = Table(header_data, colWidths=[0.9*inch, 2.4*inch, 1.1*inch, 2.37*inch])
    header_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),  # Label columns left-aligned
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),  # Value columns left-aligned
        ('ALIGN', (2, 0), (2, -1), 'LEFT'),  # Label columns left-aligned
        ('ALIGN', (3, 0), (3, -1), 'LEFT'),  # Value columns left-aligned
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTNAME', (3, 0), (3, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('WORDWRAP', (0, 0), (-1, -1), True),  # Enable word wrapping for header
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.3*inch))
    
    # COD/INVOICE Sales Table
    story.append(Paragraph("COD/INVOICE Sales", ParagraphStyle(
        'TableTitle',
        parent=styles['Heading3'],
        fontSize=12,
        textColor=colors.HexColor('#000000'),
        spaceAfter=8,
        alignment=TA_LEFT,
        fontName='Helvetica-Bold'
    )))
    
    # Table headers
    table_data = [['Memo No.', 'Value', 'Status', 'PSO', 'Remarks', 'Cash', 'Dues', 'Amend', 'Return']]
    
    # Calculate totals
    total_value = Decimal("0")
    total_cash = Decimal("0")
    total_dues = Decimal("0")
    total_amend = Decimal("0")
    total_return = Decimal("0")
    
    # Add order rows
    for order in orders:
        # Calculate order value
        order_value = pricing.order_amount(order)
        
        memo_no = (order.memo_number or order.order_number or str(order.id))[:15]  # Use memo_number, fallback to order_number
        value = float(order_value)
        status_val = "C"  # C for COD/Cash
        pso = str(order.pso_code or order.pso_id or "N/A")[:10]  # Limit PSO length
        remarks = ""
        cash = float(order_value)  # Assuming full payment for COD
        dues = 0.00
        amend = 0.00
        return_val = 0.00
        
        table_data.append([
            memo_no,
            f"{value:.2f}",
            status_val,
            pso,
            remarks,
            f"{cash:.2f}",
            f"{dues:.2f}",
            f"{amend:.2f}",
            f"{return_val:.2f}"
        ])
        
        total_value += order_value
        total_cash += Decimal(str(cash))
        total_dues += Decimal(str(dues))
        total_amend += Decimal(str(amend))
        total_return += Decimal(str(return_val))
    
    # Add summary rows - use shorter label to prevent overlap
    business_label = 'Business-wise Total'
    table_data.append([business_label, f"{float(total_value):.2f}", '', '', '', f"{float(total_cash):.2f}", f"{float(total_dues):.2f}", f"{float(total_amend):.2f}", f"{float(total_return):.2f}"])
    table_data.append(['Grand Total:', f"{float(total_value):.2f}", '', '', '', f"{float(total_cash):.2f}", f"{float(total_dues):.2f}", f"{float(total_amend):.2f}", f"{float(total_return):.2f}"])
    
    # Create table - adjust column widths to fit A4 (8.27 inches total, with 0.5 inch margins = 7.27 inches usable)
    # Increased first column width for "Business-wise Total" label to prevent overlap
    # Total: 1.1 + 0.8 + 0.4 + 0.6 + 0.7 + 0.8 + 0.6 + 0.6 + 0.57 = 6.57 inches (fits with margin, prevents overlap)
    table = Table(table_data, colWidths=[1.1*inch, 0.8*inch, 0.4*inch, 0.6*inch, 0.7*inch, 0.8*inch, 0.6*inch, 0.6*inch, 0.57*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E0E0E0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#000000')),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),  # Memo No. left-aligned
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),  # Value right-aligned
        ('ALIGN', (2, 0), (2, -1), 'CENTER'),  # Status center-aligned
        ('ALIGN', (3, 0), (3, -1), 'CENTER'),  # PSO center-aligned
        ('ALIGN', (4, 0), (4, -1), 'LEFT'),  # Remarks left-aligned
        ('ALIGN', (5, 0), (5, -1), 'RIGHT'),  # Cash right-aligned
        ('ALIGN', (6, 0), (6, -1), 'RIGHT'),  # Dues right-aligned
        ('ALIGN', (7, 0), (7, -1), 'RIGHT'),  # Amend right-aligned
        ('ALIGN', (8, 0), (8, -1), 'RIGHT'),  # Return right-aligned
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('TOPPADDING', (0, 0), (-1, 0), 6),
        ('FONTNAME', (0, 1), (-1, -3), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -3), 7),
        ('WORDWRAP', (0, 0), (-1, -1), True),  # Enable word wrapping
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('ALIGN', (0, 1), (0, -1), 'LEFT'),  # Memo No. left-aligned
        ('ALIGN', (1, 1), (1, -1), 'RIGHT'),  # Value right-aligned
        ('ALIGN', (2, 1), (2, -1), 'CENTER'),  # Status center-aligned
        ('ALIGN', (3, 1), (3, -1), 'CENTER'),  # PSO center-aligned
        ('ALIGN', (4, 1), (4, -1), 'LEFT'),  # Remarks left-aligned
        ('ALIGN', (5, 1), (5, -1), 'RIGHT'),  # Cash right-aligned
        ('ALIGN', (6, 1), (6, -1), 'RIGHT'),  # Dues right-aligned
        ('ALIGN', (7, 1), (7, -1), 'RIGHT'),  # Amend right-aligned
        ('ALIGN', (8, 1), (8, -1), 'RIGHT'),  # Return right-aligned
        ('GRID', (0, 0), (-1, -3), 0.5, colors.HexColor('#CCCCCC')),
        ('BACKGROUND', (0, -2), (-1, -2), colors.HexColor('#F5F5F5')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#E8E8E8')),
        ('FONTNAME', (0, -2), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, -2), (-1, -1), 8),
        ('ALIGN', (0, -2), (0, -1), 'LEFT'),  # Summary labels left-aligned
        ('ALIGN', (1, -2), (1, -1), 'RIGHT'),  # Summary values right-aligned
        ('ALIGN', (5, -2), (5, -1), 'RIGHT'),  # Summary cash right-aligned
        ('ALIGN', (6, -2), (6, -1), 'RIGHT'),  # Summary dues right-aligned
        ('ALIGN', (7, -2), (7, -1), 'RIGHT'),  # Summary amend right-aligned
        ('ALIGN', (8, -2), (8, -1), 'RIGHT'),  # Summary return right-aligned
        ('LINEBELOW', (0, -2), (-1, -2), 1, colors.HexColor('#000000')),
        ('LINEBELOW', (0, -1), (-1, -1), 2, colors.HexColor('#000000')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -3), [colors.white, colors.HexColor('#FAFAFA')]),  # Alternating row colors
        ('ROWBACKGROUNDS', (0, 1), (-1, -3), [colors.white, colors.HexColor('#FAFAFA')]),  # Alternating row colors
    ]))
    
    story.append(table)
    story.append(Spacer(1, 0.4*inch))
    
    # Footer Section
    footer_data = [
        ['Received:', ''],
        ['Packages on:', ''],
        ['with relevant C. O. D. as stated above', ''],
        ['', ''],
        ['Van Driver/ Delivery In-charge', ''],
        ['Signature:', ''],
        ['Date:', ''],
        ['', ''],
        ['C. O. D. CASH & INVENTORY RECONCILATION', ''],
        ['CASH', ''],
        ['Received Tk.', ''],
        ['UNDELIVERED C. O. D.', ''],
        ['(Details on back of form)', ''],
        ['', ''],
        ['Cashier', ''],
        ['Signature:', ''],
        ['Date:', ''],
    ]
    
    footer_table = Table(footer_data, colWidths=[4.2*inch, 2.57*inch])
    footer_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('WORDWRAP', (0, 0), (-1, -1), True),  # Enable word wrapping for footer
        ('LINEBELOW', (0, 4), (-1, 4), 0.5, colors.HexColor('#000000')),
        ('LINEBELOW', (0, 8), (-1, 8), 0.5, colors.HexColor('#000000')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(footer_table)
    story.append(Spacer(1, 0.2*inch))
    story.append(Paragraph("Page 1 of 1", ParagraphStyle(
        'PageNumber',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.HexColor('#666666'),
        alignment=TA_CENTER,
        fontName='Helvetica'
    )))
    
    # Build PDF
    doc.build(story)
    buffer.seek(0)
    
    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=Loading_Report_{loading_number}.pdf"
        }
    )


@router.get("/money-receipt/{loading_number}")
def get_money_receipt_report(loading_number: str, db: Session = Depends(get_db), user: Employee = Depends(require_auth)):
    """Generate money receipt PDF for a specific loading number after collection approval"""
    from datetime import datetime
    from decimal import Decimal
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from io import BytesIO
    from fastapi.responses import Response
    
    # Get all orders with this loading number that are collection approved
    orders = (
        apply_depot_code_filter(db.query(models.Order), user, models.Order.depot_code, db)
        .filter(
            models.Order.loading_number == loading_number,
            models.Order.collection_approved == True
        )
        .order_by(models.Order.order_number)
        .all()
    )
    
    if not orders:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No approved orders found for loading number {loading_number}")
    
    # Get employee and vehicle info from first order
    first_order = orders[0]
    employee = first_order.assigned_employee
    vehicle = first_order.assigned_vehicle_rel
    
    # Create PDF buffer
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch, leftMargin=0.5*inch, rightMargin=0.5*inch)
    story = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=colors.HexColor('#000000'),
        spaceAfter=6,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold'
    )
    
    # Company Header
    company_name = first_order.depot_name if first_order.depot_name else "CENTRAL STORE"
    story.append(Paragraph(company_name.upper(), title_style))
    story.append(Spacer(1, 0.15*inch))
    
    # Report Title
    report_title_style = ParagraphStyle(
        'ReportTitle',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=colors.HexColor('#000000'),
        spaceAfter=12,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold',
        leading=16
    )
    story.append(Paragraph("MONEY RECEIPT", report_title_style))
    story.append(Spacer(1, 0.25*inch))
    
    # Header Information
    employee_name = f"{employee.first_name} {employee.last_name or ''}".strip() if employee else "N/A"
    employee_code = employee.employee_id if employee else "N/A"
    vehicle_reg = vehicle.registration_number if vehicle else "N/A"
    loading_date = first_order.loading_date.strftime('%d/%m/%Y') if first_order.loading_date else datetime.utcnow().strftime('%d/%m/%Y')
    area = first_order.area or "N/A"
    
    header_data = [
        ['Depot:', company_name[:25], 'Delivery By:', f"{employee_name} ({employee_code})"[:30]],
        ['Van No.:', vehicle_reg[:15], 'Loading No.:', loading_number[:15]],
        ['Date:', loading_date, 'Area:', area[:20]],
    ]
    
    header_table = Table(header_data, colWidths=[0.9*inch, 2.4*inch, 1.1*inch, 2.37*inch])
    header_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),
        ('ALIGN', (2, 0), (2, -1), 'LEFT'),
        ('ALIGN', (3, 0), (3, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTNAME', (3, 0), (3, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('WORDWRAP', (0, 0), (-1, -1), True),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.3*inch))
    
    # Money Receipt Table
    story.append(Paragraph("Collection Details", ParagraphStyle(
        'TableTitle',
        parent=styles['Heading3'],
        fontSize=12,
        textColor=colors.HexColor('#000000'),
        spaceAfter=8,
        alignment=TA_LEFT,
        fontName='Helvetica-Bold'
    )))
    
    # Table headers
    table_data = [['Memo No.', 'Total Amount', 'Collected', 'Pending', 'Status']]
    
    # Calculate totals
    total_amount = Decimal("0")
    total_collected = Decimal("0")
    total_pending = Decimal("0")
    
    # Add order rows
    for order in orders:
        # Calculate order total amount
        order_total = pricing.cash_due(order)
        
        memo_no = (order.memo_number or order.order_number or str(order.id))[:15]
        collected = order.collected_amount or Decimal("0")
        pending = order.pending_amount or Decimal("0")
        status_val = st.collection_label(st.collection_code(order)) or "Pending"
        
        table_data.append([
            memo_no,
            f"{float(order_total):.2f}",
            f"{float(collected):.2f}",
            f"{float(pending):.2f}",
            status_val[:20]
        ])
        
        total_amount += order_total
        total_collected += collected
        total_pending += pending
    
    # Add summary rows
    table_data.append(['Total:', f"{float(total_amount):.2f}", f"{float(total_collected):.2f}", f"{float(total_pending):.2f}", ''])
    
    # Create table
    table = Table(table_data, colWidths=[1.5*inch, 1.2*inch, 1.2*inch, 1.2*inch, 1.37*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E0E0E0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#000000')),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
        ('ALIGN', (3, 0), (3, -1), 'RIGHT'),
        ('ALIGN', (4, 0), (4, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('TOPPADDING', (0, 0), (-1, 0), 6),
        ('FONTNAME', (0, 1), (-1, -2), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -2), 7),
        ('WORDWRAP', (0, 0), (-1, -1), True),
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('GRID', (0, 0), (-1, -2), 0.5, colors.HexColor('#CCCCCC')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#E8E8E8')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, -1), (-1, -1), 8),
        ('LINEBELOW', (0, -1), (-1, -1), 2, colors.HexColor('#000000')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#FAFAFA')]),
    ]))
    
    story.append(table)
    story.append(Spacer(1, 0.4*inch))
    
    # Footer Section
    footer_data = [
        ['Received Amount:', f"৳{float(total_collected):.2f}"],
        ['', ''],
        ['Cashier', ''],
        ['Signature:', ''],
        ['Date:', datetime.utcnow().strftime('%d/%m/%Y')],
    ]
    
    footer_table = Table(footer_data, colWidths=[3*inch, 4.27*inch])
    footer_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('FONTNAME', (1, 0), (1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (1, 0), (1, 0), 10),
        ('LINEBELOW', (0, 2), (-1, 2), 0.5, colors.HexColor('#000000')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(footer_table)
    
    # Build PDF
    doc.build(story)
    buffer.seek(0)
    
    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=Money_Receipt_{loading_number}.pdf"
        }
    )


def _order_amount(order: models.Order) -> Decimal:
    """Amount due for an approved delivery (delivered goods only; free goods not charged). See pricing_service."""
    return pricing.cash_due(order)


def _approve_collection(db: Session, order: models.Order, user: Employee) -> None:
    """Depot confirms the cash a delivery person handed in; status follows the recorded amounts."""
    current = st.collection_code(order)
    collection_service.set_collected_total(
        db, order, order.collected_amount or Decimal("0"), user,
        postponed=(current == Collection.POSTPONED), credit=(current == Collection.CREDIT),
        reason="Collection approved",
    )
    collection_service.approve(order, user)


def _reserved_allocations(db: Session, order: models.Order) -> list[OrderBatchAllocation]:
    """Reserved allocations of a loaded order, checked against its items and depot. Does not change stock."""
    if not order.loaded:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid delivery status")
    allocations = (
        db.query(OrderBatchAllocation)
        .filter(OrderBatchAllocation.order_id == order.id)
        .order_by(OrderBatchAllocation.id)
        .all()
    )
    if not allocations:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing allocation")
    issued = [row for row in allocations if row.allocation_status in ("ISSUED", "RETURN_PENDING", "RETURNED")]
    reserved = [row for row in allocations if row.allocation_status == "RESERVED"]
    if issued and not reserved:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Delivery already approved")
    if not reserved or issued:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid allocation status")

    items_by_id = {item.id: item for item in order.items}
    allocated = Decimal("0")
    for alloc in reserved:
        item = items_by_id.get(alloc.order_item_id)
        product = db.query(models.Product).filter(models.Product.id == alloc.product_id).first()
        # Order lines carry the code shown on the order screen (the legacy/client code).
        if item is None or product is None or item.product_code not in {product.code, product.old_code, product.new_code}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown product")
        if not alloc.stock_source_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing allocation")
        detail = db.query(models.ProductItemStockDetail).filter(models.ProductItemStockDetail.id == alloc.stock_source_id).first()
        if detail is None or (detail.batch_no or "").strip() != (alloc.batch_no or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid batch")
        header = db.query(models.ProductItemStock).filter(models.ProductItemStock.id == detail.item_code).first()
        depot = db.query(models.Depot).filter(models.Depot.id == header.depot_id).first() if header and header.depot_id else None
        if depot is None or not order.depot_code or depot.code != order.depot_code or header.product_id != product.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid depot")
        allocated += Decimal(str(alloc.allocated_qty or 0))
    if allocated != pricing.order_quantity(order):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing allocation")
    return reserved


# When nothing on a memo was delivered, the depot says what happens next.
_NOTHING_DELIVERED_EVENTS = {"POSTPONED": "POSTPONE", "NOT_DELIVERED": "REFUSE"}


def _approval_quantities(order: models.Order, memo: schemas.DeliveryApprovalMemo) -> dict:
    """Delivered quantity (paid + free) per billable item id, from per-item lines or memo totals."""
    label = order.memo_number or order.order_number or str(order.id)
    ordered = {item.id: pricing.total_quantity_of(item) for item in pricing.billable_items(order.items)}
    if memo.items:
        given: dict = {}
        for line in memo.items:
            if line.order_item_id not in ordered:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Item {line.order_item_id} is not on memo {label}")
            if line.order_item_id in given:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Item {line.order_item_id} is listed twice on memo {label}")
            qty = Decimal(str(line.delivered_quantity))
            if qty < 0 or qty > ordered[line.order_item_id]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Delivered quantity on memo {label} must be between 0 and the loaded quantity",
                )
            given[line.order_item_id] = qty
        if set(given) != set(ordered):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Enter the delivered quantity for every item of memo {label}")
        return given

    total = sum(ordered.values(), Decimal("0"))
    if memo.delivered_quantity is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Delivered quantity is required for memo {label}")
    delivered = Decimal(str(memo.delivered_quantity))
    returned = Decimal(str(memo.returned_quantity)) if memo.returned_quantity is not None else total - delivered
    if delivered < 0 or returned < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid quantity")
    if delivered + returned != total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivered and returned quantities must equal the order quantity",
        )
    if delivered == total:
        return dict(ordered)
    if delivered == 0:
        return {item_id: Decimal("0") for item_id in ordered}
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Memo {label} is partly delivered: enter the delivered quantity for each item",
    )


def _approval_event(order: models.Order, memo: schemas.DeliveryApprovalMemo, quantities: dict) -> str:
    delivered = sum(quantities.values(), Decimal("0"))
    if delivered == pricing.order_quantity(order):
        return "DELIVER_FULL"
    if delivered > 0:
        return "DELIVER_PARTIAL"
    outcome = (memo.outcome or "POSTPONED").strip().upper()
    if outcome not in _NOTHING_DELIVERED_EVENTS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Outcome must be POSTPONED or NOT_DELIVERED")
    return _NOTHING_DELIVERED_EVENTS[outcome]


@router.post("/assigned/approve-delivery", status_code=status.HTTP_200_OK, response_model=schemas.DeliveryApprovalResponse)
def approve_delivery(
    payload: schemas.DeliveryApprovalRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Approve what happened to each memo of a loading when the van is back.

    - Delivered goods are issued from their reserved batches (earliest expiry first).
    - Undelivered goods of a full/partial/not-delivered memo stay reserved and get a return check
      (Delivery Returns screen); they go back to available stock only when the depot verifies them.
    - A postponed memo (nothing delivered) keeps its reservation and leaves this loading, so it can
      be put on a new loading. Nothing is due for it yet.
    - Money due is the value of the goods delivered (pricing_service.due_amount). Cash is recorded
      later, at collection.
    """
    orders = (
        db.query(models.Order)
        .filter(models.Order.loading_number == payload.loading_number)
        .order_by(models.Order.id)
        .with_for_update()
        .all()
    )
    if not orders:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No orders found for loading number {payload.loading_number}",
        )
    for order in orders:
        ensure_order_visible(db, user, order)
    if any(getattr(order, "delivery_rejected", False) for order in orders):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Loading {payload.loading_number} has already been rejected",
        )

    memo_map = {memo.memo_number: memo for memo in payload.memos}
    matched = []
    for order in orders:
        memo_number = order.memo_number or order.order_number
        approval_memo = None
        if memo_number and memo_number in memo_map:
            approval_memo = memo_map[memo_number]
        elif str(order.id) in memo_map:
            approval_memo = memo_map[str(order.id)]
        if approval_memo is not None:
            matched.append((order, approval_memo, memo_number or str(order.id)))
    if not matched:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    try:
        plan = []
        for order, approval_memo, memo_number in matched:
            if order.delivery_approved_at:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Delivery already approved")
            quantities = _approval_quantities(order, approval_memo)
            event = _approval_event(order, approval_memo, quantities)
            StatusTransitionService.ensure_allowed(order, event)
            _reserved_allocations(db, order)
            plan.append((order, approval_memo, memo_number, quantities, event))

        orders_moved, postponed, not_delivered = [], [], []
        warnings: list[str] = []
        credit_customers: set[str] = set()
        returns_pending = 0
        approved_at = datetime.utcnow()
        for order, approval_memo, memo_number, quantities, event in plan:
            reason = (approval_memo.reason or "").strip() or None
            if event == "POSTPONE":
                previous = order.loading_number
                StatusTransitionService.transition(
                    db, order, "POSTPONE", user, force=True, collection_status=Collection.NOT_DUE,
                    reason=reason or "Postponed: deliver again", remarks=f"Returned on loading {previous}",
                )
                # Off this loading; the reservation stays so the memo can go on a new loading.
                order.loaded = False
                order.loading_number = None
                order.loading_date = None
                order.assigned_to = None
                order.assigned_vehicle = None
                order.mobile_accepted = False
                mobile_service.clear_field_report(order)
                postponed.append(memo_number)
                continue

            result = post_delivery(
                db, order=order, delivered_by_item=quantities, user=user, reference=payload.loading_number,
            )
            returns_pending += len(result["verifications"])
            order.delivery_approved_at = approved_at
            order.delivery_approved_by = user.id
            order.collection_approved = False
            order.collection_source = "Web"
            order.collected_amount = Decimal("0")
            if event == "REFUSE":
                StatusTransitionService.transition(
                    db, order, "REFUSE", user, force=True, collection_status=Collection.CANCELLED,
                    reason=reason or "Not delivered",
                )
                order.pending_amount = Decimal("0")
                not_delivered.append(memo_number)
            else:
                StatusTransitionService.transition(
                    db, order, event, user, force=True, collection_status=Collection.DUE,
                    reason=reason or "Delivery approved",
                )
                # Nothing is collected yet: the value of the delivered goods is due.
                order.pending_amount = pricing.cash_due(order)
                # Cash the delivery person took at the door (delivery app), and credit terms.
                warning = mobile_service.apply_field_collection(db, order, user)
                if warning:
                    warnings.append(warning)
                orders_moved.append(memo_number)
                credit_customers.add(order.customer_code)
        # Open credit notes of these customers are set against what they still owe (not cash).
        for customer_code in sorted(c for c in credit_customers if c):
            receivable_service.apply_credit_notes(db, customer_code, user)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Delivery approval failed for loading %s", payload.loading_number)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Delivery approval failed")

    parts = [f"{len(orders_moved)} order(s) moved to collection approval"]
    if postponed:
        parts.append(f"{len(postponed)} postponed (put them on a new loading)")
    if not_delivered:
        parts.append(f"{len(not_delivered)} not delivered")
    if returns_pending:
        parts.append(f"{returns_pending} return check(s) waiting in Stock In → Undelivered Returns")
    if warnings:
        parts.append("check: " + "; ".join(warnings))
    return {
        "message": f"Delivery approved for loading {payload.loading_number}. " + "; ".join(parts) + ".",
        "loading_number": payload.loading_number,
        "approved_count": len(orders_moved) + len(postponed) + len(not_delivered),
        "orders_moved_to_collection": orders_moved,
        "postponed_memos": postponed,
        "not_delivered_memos": not_delivered,
        "returns_pending": returns_pending,
    }


@router.post("/assigned/reject-delivery", status_code=status.HTTP_200_OK, response_model=schemas.DeliveryRejectResponse)
def reject_delivery(
    payload: schemas.DeliveryRejectRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Reject an accepted loading so it cannot be approved into collection."""
    reason = (payload.reason or "").strip()
    if not reason:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A rejection reason is required")

    orders = (
        db.query(models.Order)
        .filter(models.Order.loading_number == payload.loading_number)
        .all()
    )

    if not orders:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No orders found for loading number {payload.loading_number}",
        )

    if any(order.collection_approved for order in orders):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot reject a loading after collection has been approved",
        )

    if any(order.delivery_approved_at for order in orders):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot reject a loading after its delivery has been approved",
        )

    if all(getattr(order, "delivery_rejected", False) for order in orders):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Loading {payload.loading_number} is already rejected",
        )

    now = datetime.utcnow()
    rejected_count = 0
    for order in orders:
        order.delivery_rejected = True
        order.delivery_rejected_at = now
        order.delivery_rejected_reason = reason
        rejected_count += 1

    AuditService.log_rejection(db, "loading", payload.loading_number, user, reason)
    db.commit()

    return {
        "message": f"Delivery rejected for loading {payload.loading_number}.",
        "loading_number": payload.loading_number,
        "rejected_count": rejected_count,
    }


@router.post("/route-wise/validate", status_code=status.HTTP_200_OK)
def validate_route_wise_orders(
    payload: schemas.RouteWiseValidateRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("orders.validate")),
):
    """Validate orders in a route (only unvalidated orders)"""
    from datetime import datetime
    
    # Get all orders for this route
    query = db.query(models.Order).filter(
        models.Order.route_code == payload.route_code,
        models.Order.status.in_([models.OrderStatusEnum.APPROVED, models.OrderStatusEnum.PARTIALLY_APPROVED])
    )
    
    # If specific order_ids provided, filter by them
    if payload.order_ids:
        query = query.filter(models.Order.id.in_(payload.order_ids))
    
    query = apply_depot_code_filter(query, user, models.Order.depot_code, db)
    orders = query.options(joinedload(models.Order.items)).all()

    if not orders:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No orders found for this route")
    
    # Only validate orders that are not already validated
    unvalidated_orders = [o for o in orders if not o.validated]
    
    if not unvalidated_orders:
        return {
            "message": "All orders in this route are already validated",
            "route_code": payload.route_code,
            "validated_count": 0,
            "total_orders": len(orders)
        }
    
    # Run the full validation (rules, FEFO reservation, memo number) for each order
    _ensure_event_allowed_for_all(unvalidated_orders, "VALIDATE", "validate (already printed or assigned)")
    validated_count = 0
    for order in unvalidated_orders:
        run = OrderValidationService.validate_order(db, order, user)
        if run.validation_status.value == "VALIDATED":
            validated_count += 1

    return {
        "message": f"Validated {validated_count} order(s) in route {payload.route_code}",
        "route_code": payload.route_code,
        "validated_count": validated_count,
        "total_orders": len(orders),
        "already_validated": len(orders) - len(unvalidated_orders)
    }


# Collection approval action endpoints (defined after /collection-approval route)
@router.post("/remaining-cash/collect/{loading_number}", response_model=None)
def collect_remaining_cash(
    loading_number: str,
    payload: schemas.CollectionCollectRequest = schemas.CollectionCollectRequest(memos=None),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """
    Collect remaining cash for a loading number (for Remaining Cash Deposit List).
    If memos provided, update collection amounts. Otherwise, approve all as-is.
    """
    from decimal import Decimal
    
    # Get all orders with this loading number that need collection
    orders = apply_depot_code_filter(db.query(models.Order), user, models.Order.depot_code, db).filter(
        models.Order.loading_number == loading_number,
        models.Order.collection_source == "Web",
        models.Order.collection_approved == False,
        models.Order.delivery_approved_at.isnot(None),
    ).with_for_update().all()
    
    if not orders:
        raise HTTPException(
            status_code=404, 
            detail=f"No orders found for loading number {loading_number} that need cash collection"
        )
    
    memo_map = {memo.memo_number: memo for memo in (payload.memos or [])} if payload else {}
    approved_at = datetime.utcnow()
    approved_count = 0
    for order in orders:
        total = _order_amount(order)
        memo_data = None
        for key in [order.memo_number, order.order_number, str(order.id), f"order-{order.id}"]:
            if key and key in memo_map:
                memo_data = memo_map[key]
                break
        if memo_data is not None:
            collected = Decimal(str(memo_data.collected_amount))
        elif (order.collected_amount or Decimal("0")) > 0:
            collected = Decimal(str(order.collected_amount))
        else:
            # Collected "as is": the delivery person handed in the full memo amount.
            collected = total
        if collected < 0 or collected > total:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Collected amount for memo {order.memo_number or order.id} must be between 0 and "
                    f"{total} (memo total); got {collected}"
                ),
            )
        # The remaining amount is always total - collected (never taken from the client).
        collection_service.set_collected_total(
            db, order, collected, user, postponed=True, reason="Remaining cash collected",
        )
        collection_service.approve(order, user)
        order.collection_approved_at = approved_at
        approved_count += 1

    db.commit()
    
    return JSONResponse(content={
        "message": f"Remaining cash collected for loading {loading_number}. {approved_count} order(s) approved.",
        "loading_number": loading_number,
        "approved_count": approved_count,
        "approved_at": datetime.utcnow().isoformat()
    })


@router.post("/collection-approval/approve-loading/{loading_number}", response_model=None)
def approve_collection_by_loading(
    loading_number: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Approve all orders in a loading number for collection processing (for both web and mobile app collections)"""
    # Get all orders with this loading number that need approval
    # Support both Web and Mobile App sources
    orders = apply_depot_code_filter(db.query(models.Order), user, models.Order.depot_code, db).filter(
        models.Order.loading_number == loading_number,
        models.Order.collection_status.in_(APP_COLLECTION_APPROVAL_CODES + (Collection.DUE,)),
        models.Order.collection_approved == False
    ).with_for_update().all()
    
    if not orders:
        raise HTTPException(
            status_code=404, 
            detail=f"No orders found for loading number {loading_number} that need collection approval"
        )
    
    approved_count = 0
    for order in orders:
        _approve_collection(db, order, user)
        approved_count += 1
    
    db.commit()
    
    return JSONResponse(content={
        "message": f"Collection approved for loading {loading_number}. {approved_count} order(s) approved.",
        "loading_number": loading_number,
        "approved_count": approved_count,
        "approved_at": datetime.utcnow().isoformat()
    })


@router.post("/{order_id}/approve-collection", response_model=None)
def approve_collection(
    order_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Approve an order for collection processing"""
    order = db.query(models.Order).filter(models.Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    ensure_order_visible(db, user, order)

    code = st.collection_code(order)
    if code not in (Collection.DUE, Collection.PARTIALLY_COLLECTED, Collection.POSTPONED):
        raise HTTPException(
            status_code=400,
            detail=f"Order collection status must be Pending, Partially Collected, or Postponed. Current: {st.collection_label(code)}"
        )
    if order.collection_approved:
        raise HTTPException(status_code=400, detail="Collection already approved")

    _approve_collection(db, order, user)

    db.commit()
    db.refresh(order)
    
    # Return a simple success response without items
    return JSONResponse(content={
        "id": order.id,
        "order_number": order.order_number,
        "memo_number": order.memo_number,
        "customer_id": order.customer_id,
        "customer_name": order.customer_name,
        "customer_code": order.customer_code,
        "pso_id": order.pso_id,
        "pso_name": order.pso_name,
        "pso_code": order.pso_code,
        "delivery_date": order.delivery_date.isoformat() if order.delivery_date else None,
        "status": order.status.value if hasattr(order.status, 'value') else str(order.status),
        "collection_status": st.collection_label(order.collection_status),
        "collection_status_code": st.collection_code(order),
        "collection_approved": order.collection_approved,
        "collection_approved_at": order.collection_approved_at.isoformat() if order.collection_approved_at else None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        "message": "Order collection approved successfully"
    })


@router.post("/{order_id}/mark-partial-collection", response_model=schemas.CollectionApprovalOrder)
def mark_partial_collection(
    order_id: int,
    collected_amount: Optional[Decimal] = Query(None),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Mark an order as partially collected"""
    order = db.query(models.Order).filter(models.Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    ensure_order_visible(db, user, order)
    if not order.delivery_approved_at:
        raise HTTPException(status_code=400, detail="Delivery must be approved before recording a collection")
    
    # Calculate total amount
    total_amount = pricing.cash_due(order)
    
    collected = Decimal(str(collected_amount)) if collected_amount is not None else (order.collected_amount or Decimal('0'))
    if collected <= 0 or collected >= total_amount:
        raise HTTPException(
            status_code=400,
            detail=f"A partial collection must be more than 0 and less than the memo total ({total_amount})",
        )
    collection_service.set_collected_total(db, order, collected, user, reason="Partial collection")
    collection_service.approve(order, user)
    
    db.commit()
    db.refresh(order)
    
    # Calculate total amount
    total_amount = pricing.cash_due(order)
    
    return {
        "id": order.id,
        "order_number": order.order_number,
        "memo_number": order.memo_number,
        "customer_id": order.customer_id,
        "customer_name": order.customer_name,
        "customer_code": order.customer_code,
        "pso_id": order.pso_id,
        "pso_name": order.pso_name,
        "pso_code": order.pso_code,
        "delivery_date": order.delivery_date,
        "status": order.status,
        "collection_status": st.collection_label(order.collection_status),
        "collection_type": order.collection_type,
        "collected_amount": float(order.collected_amount or 0),
        "pending_amount": float(order.pending_amount or 0),
        "total_amount": float(total_amount),
        "collection_source": order.collection_source,
        "collection_approved": order.collection_approved,
        "collection_approved_at": order.collection_approved_at.isoformat() if order.collection_approved_at else None,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
    }


@router.post("/{order_id}/mark-postponed-collection", response_model=schemas.CollectionApprovalOrder)
def mark_postponed_collection(
    order_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Mark an order collection as postponed"""
    order = db.query(models.Order).filter(models.Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    ensure_order_visible(db, user, order)
    if not order.delivery_approved_at:
        raise HTTPException(status_code=400, detail="Delivery must be approved before recording a collection")
    
    # Calculate total amount
    total_amount = pricing.cash_due(order)
    
    if (order.collected_amount or Decimal('0')) > 0:
        raise HTTPException(status_code=400, detail="Money was already collected for this memo; it cannot be postponed")
    collection_service.set_collected_total(db, order, Decimal('0'), user, postponed=True, reason="Collection postponed")
    collection_service.approve(order, user)
    
    db.commit()
    db.refresh(order)
    
    # Calculate total amount
    total_amount = pricing.cash_due(order)
    
    return {
        "id": order.id,
        "order_number": order.order_number,
        "memo_number": order.memo_number,
        "customer_id": order.customer_id,
        "customer_name": order.customer_name,
        "customer_code": order.customer_code,
        "pso_id": order.pso_id,
        "pso_name": order.pso_name,
        "pso_code": order.pso_code,
        "delivery_date": order.delivery_date,
        "status": order.status,
        "collection_status": st.collection_label(order.collection_status),
        "collection_type": order.collection_type,
        "collected_amount": float(order.collected_amount or 0),
        "pending_amount": float(order.pending_amount or 0),
        "total_amount": float(total_amount),
        "collection_source": order.collection_source,
        "collection_approved": order.collection_approved,
        "collection_approved_at": order.collection_approved_at.isoformat() if order.collection_approved_at else None,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
    }
