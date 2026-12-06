from fastapi import APIRouter, Depends
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    StockLedger, Order, Employee
)
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_code_filter
from app.redis_cache import cache_get, cache_set
from app.services.status_service import Collection, Delivery, collection_filter_values

router = APIRouter()

def _order_query(db: Session, user: Employee):
    query = db.query(Order)
    return apply_depot_code_filter(query, user, Order.depot_code, db)

@router.get("/kpis")
async def get_dashboard_kpis(
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    cache_key = f"dashboard_kpis:{user.id}:{user.depot_id or 'all'}"
    cached = await cache_get(cache_key)
    if cached:
        return cached
    
    from datetime import date
    today = date.today()
    
    # Total Stock (not depot-scoped — ledger is global)
    total_stock = db.query(func.sum(StockLedger.quantity)).scalar() or 0
    
    base = _order_query(db, user)
    orders_today = base.filter(func.date(Order.created_at) == today).count()
    
    validated_today = base.filter(
        Order.validated == True,
        or_(Order.loaded == False, Order.loaded.is_(None))
    ).count()
    
    assigned_today = base.filter(
        Order.loaded == True,
        Order.loading_number.isnot(None)
    ).count()
    
    pending_validation = base.filter(
        Order.validated == False,
        Order.route_code.isnot(None),
        Order.route_code != ""
    ).count()
    
    validated_orders = base.filter(
        Order.validated == True,
        or_(Order.loaded == False, Order.loaded.is_(None))
    ).count()
    
    assigned_orders = base.filter(
        Order.loaded == True,
        Order.loading_number.isnot(None)
    ).count()
    
    # Delivery outcomes come from the delivery axis, money from the collection axis (docs/STATUS_MODEL.md)
    fully_delivered = base.filter(Order.delivery_status == Delivery.DELIVERED).count()
    partially_delivered = base.filter(Order.delivery_status == Delivery.PARTIALLY_DELIVERED).count()
    postponed_orders = base.filter(Order.delivery_status == Delivery.POSTPONED).count()
    pending_collection = base.filter(
        Order.collection_status.in_(collection_filter_values(Collection.DUE)),
        Order.collection_approved == False
    ).count()
    
    result = {
        "total_stock": int(total_stock),
        "orders_today": orders_today,
        "validated_today": validated_today,
        "assigned_today": assigned_today,
        "order_management": {
            "pending_validation": pending_validation,
            "validated": validated_orders,
            "assigned": assigned_orders,
            "fully_delivered": fully_delivered,
            "partially_delivered": partially_delivered,
            "postponed": postponed_orders,
            "pending_collection": pending_collection
        }
    }
    
    await cache_set(cache_key, result, expire=300)
    return result
