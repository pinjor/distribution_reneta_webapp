from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    Depot,
    Employee,
    Order,
    Product,
    ProductItemStock,
    ProductItemStockDetail,
    StockLedger,
    CollectionDeposit, Depot, Employee, Order, Product, ProductItemStock, ProductItemStockDetail, StockOutDelivery,
)
from app.models_platform import ReturnVerification
from app.core.business_date import business_today
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_code_filter, is_admin
from app.redis_cache import cache_get, cache_set
from app.services.status_service import Collection, Delivery, collection_filter_values
from app.services import notification_service

router = APIRouter()

def _order_query(db: Session, user: Employee):
    query = db.query(Order)
    return apply_depot_code_filter(query, user, Order.depot_code, db)


def _own_depot(user: Employee):
    """None for admins (all depots); otherwise the user's depot id."""
    return None if is_admin(user) else user.depot_id


def _stock_panels(db: Session, user: Employee) -> dict:
    """Depot stock totals, the batches closest to expiry, and alert counts (depot-scoped)."""
    from datetime import timedelta

    depot_id = _own_depot(user)
    today = business_today()

    def scoped(query):
        return query.filter(ProductItemStock.depot_id == depot_id) if depot_id else query

    total_stock = scoped(
        db.query(func.coalesce(func.sum(ProductItemStockDetail.quantity), 0))
        .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
    ).scalar() or 0

    by_depot = scoped(
        db.query(Depot.name, func.coalesce(func.sum(ProductItemStockDetail.available_quantity), 0))
        .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
        .join(Depot, Depot.id == ProductItemStock.depot_id)
        .filter(or_(ProductItemStockDetail.expiry_date.is_(None), ProductItemStockDetail.expiry_date > today))
    ).group_by(Depot.name).order_by(Depot.name).all()

    expiring = scoped(
        db.query(ProductItemStockDetail, Product.name)
        .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
        .join(Product, Product.id == ProductItemStock.product_id)
        .filter(
            ProductItemStockDetail.quantity > 0,
            ProductItemStockDetail.expiry_date.isnot(None),
            ProductItemStockDetail.expiry_date <= today + timedelta(days=90),
        )
    ).order_by(ProductItemStockDetail.expiry_date.asc()).all()

    week_count = sum(1 for detail, _ in expiring if (detail.expiry_date - today).days <= 7)

    returns_query = db.query(func.count(ReturnVerification.id)).filter(ReturnVerification.status == "REQUESTED")
    stock_out_query = db.query(func.count(StockOutDelivery.id)).filter(StockOutDelivery.status == "Pending")
    if depot_id:
        returns_query = returns_query.filter(ReturnVerification.depot_id == depot_id)
        stock_out_query = stock_out_query.filter(StockOutDelivery.depot_id == depot_id)
    deposits_query = db.query(func.count(CollectionDeposit.id)).filter(
        CollectionDeposit.approved == False, CollectionDeposit.rejected == False  # noqa: E712
    )
    if depot_id:
        deposits_query = deposits_query.join(Employee, Employee.id == CollectionDeposit.collection_person_id).filter(
            Employee.depot_id == depot_id
        )

    notifications = []
    if week_count:
        notifications.append({"id": "expiry", "type": "expiry", "title": "Expiry Alert",
                              "description": f"{week_count} batch(es) expired or expiring within 7 days", "path": "/platform/reports"})
    returns_pending = returns_query.scalar() or 0
    if returns_pending:
        notifications.append({"id": "returns", "type": "stock", "title": "Returns to verify",
                              "description": f"{returns_pending} returned line(s) waiting for the depot count", "path": "/receive/delivery-returns"})
    deposits_pending = deposits_query.scalar() or 0
    if deposits_pending:
        notifications.append({"id": "deposits", "type": "stock", "title": "Deposits to approve",
                              "description": f"{deposits_pending} deposit(s) waiting for approval", "path": "/billing/deposits"})
    stock_out_pending = stock_out_query.scalar() or 0
    if stock_out_pending:
        notifications.append({"id": "stock-out", "type": "stock", "title": "Sample/export to approve",
                              "description": f"{stock_out_pending} sample/gift or export issue(s) pending", "path": "/delivery/sample-gift"})

    return {
        "total_stock": int(total_stock),
        "stock_by_depot": [{"depot": name, "stock": float(qty or 0)} for name, qty in by_depot],
        "expiry_alerts": [
            {
                "product": product_name,
                "batch": detail.batch_no,
                "expiry": str(detail.expiry_date),
                "days": (detail.expiry_date - today).days,
                "quantity": float(detail.quantity or 0),
            }
            for detail, product_name in expiring[:6]
        ],
        "notifications": notifications,
    }

@router.get("/notifications")
def get_notifications(
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """What the signed-in user should act on now (role- and depot-scoped, from live data)."""
    items = notification_service.build(db, user)
    return {"items": items, "total": sum(item["count"] for item in items)}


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
    
    panels = _stock_panels(db, user)
        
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

    stock_query = db.query(Depot.name, func.coalesce(func.sum(StockLedger.quantity), 0)).outerjoin(
        StockLedger, StockLedger.depot_id == Depot.id
    )
    if user.depot_id:
        stock_query = stock_query.filter(Depot.id == user.depot_id)
    stock_by_depot = [
        {"depot": name or "Unknown", "stock": int(qty or 0)}
        for name, qty in stock_query.group_by(Depot.name).all()
        if name
    ]

    cutoff = today + timedelta(days=60)
    expiry_query = (
        db.query(
            Product.name,
            ProductItemStockDetail.batch_no,
            ProductItemStockDetail.expiry_date,
            func.coalesce(ProductItemStockDetail.available_quantity, ProductItemStockDetail.quantity),
        )
        .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
        .join(Product, Product.id == ProductItemStock.product_id)
        .filter(ProductItemStockDetail.expiry_date.isnot(None))
        .filter(ProductItemStockDetail.expiry_date <= cutoff)
        .filter(func.coalesce(ProductItemStockDetail.available_quantity, ProductItemStockDetail.quantity) > 0)
    )
    if user.depot_id:
        expiry_query = expiry_query.filter(ProductItemStock.depot_id == user.depot_id)
    expiry_alerts = []
    for name, batch, expiry, qty in expiry_query.order_by(ProductItemStockDetail.expiry_date.asc()).limit(15).all():
        days = (expiry - today).days if expiry else 0
        severity = "error" if days <= 7 else "warning" if days <= 30 else "info"
        expiry_alerts.append(
            {
                "product": name,
                "batch": batch,
                "expiry": expiry.isoformat() if expiry else None,
                "days": days,
                "severity": severity,
                "quantity": float(qty or 0),
            }
        )
    
    result = {
        "total_stock": panels["total_stock"],
        "stock_by_depot": panels["stock_by_depot"],
        "expiry_alerts": panels["expiry_alerts"],
        "notifications": notification_service.build(db, user),
        "orders_today": orders_today,
        "validated_today": validated_today,
        "assigned_today": assigned_today,
        "stock_by_depot": stock_by_depot,
        "expiry_alerts": expiry_alerts,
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
    
    await cache_set(cache_key, result, expire=60)
    return result
