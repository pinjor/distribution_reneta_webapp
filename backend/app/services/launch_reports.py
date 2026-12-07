"""Launch reports (Report Center): sales, collections, receivables, stock/expiry, delivery performance,
sample/gift and export issues.

Every report accepts ``date_from`` / ``date_to`` (YYYY-MM-DD, inclusive) and ``depot_code``; the
reports router forces ``depot_code`` to the user's own depot for non-admins. Money comes from
app/services/pricing_service.py (delivered quantities, free goods not charged) and from collection
transactions, so the figures match the delivery approval, collection and deposit screens.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.business_date import business_today
from app.models import (
    CollectionTransaction, Depot, Employee, Order, Product, ProductItemStock, ProductItemStockDetail,
    StockOutDelivery,
)
from app.services import pricing_service as pricing
from app.services.status_service import Delivery, OPEN_COLLECTION_CODES, collection_code, collection_label, delivery_code

DELIVERED_CODES = (Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED)
OUTCOME_CODES = (Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED, Delivery.POSTPONED, Delivery.NOT_DELIVERED)
ZERO = Decimal("0")


def _date(value: Any) -> Optional[date]:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _money(value: Decimal) -> float:
    return float(pricing.money(value))


def _orders(db: Session, params: Dict[str, Any], codes: Iterable[str]):
    """Orders in the date range (delivery date) and depot whose delivery status is one of ``codes``."""
    q = db.query(Order).options(selectinload(Order.items)).filter(Order.delivery_status.in_(list(codes)))
    if params.get("depot_code"):
        q = q.filter(Order.depot_code == params["depot_code"])
    start, end = _date(params.get("date_from")), _date(params.get("date_to"))
    if start:
        q = q.filter(Order.delivery_date >= start)
    if end:
        q = q.filter(Order.delivery_date <= end)
    return q.all()


def _collected_by_order(db: Session, order_ids: List[int]) -> Dict[int, Decimal]:
    if not order_ids:
        return {}
    rows = (
        db.query(CollectionTransaction.order_id, func.coalesce(func.sum(CollectionTransaction.collected_amount), 0))
        .filter(CollectionTransaction.order_id.in_(order_ids))
        .group_by(CollectionTransaction.order_id)
        .all()
    )
    return {order_id: pricing.to_decimal(total) for order_id, total in rows}


def _depot_names(db: Session) -> Dict[str, str]:
    return {d.code: d.name for d in db.query(Depot.code, Depot.name).all()}


def _approved(orders):
    return [o for o in orders if o.delivery_approved_at is not None]


def report_daily_sales(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Approved deliveries per day and depot: memos, delivered value, collected, outstanding."""
    orders = _approved(_orders(db, params, DELIVERED_CODES))
    collected = _collected_by_order(db, [o.id for o in orders])
    names = _depot_names(db)
    groups: Dict[tuple, Dict[str, Any]] = {}
    for order in orders:
        key = (order.delivery_date, order.depot_code)
        g = groups.setdefault(key, {"memos": 0, "partial": 0, "value": ZERO, "collected": ZERO})
        g["memos"] += 1
        g["partial"] += 1 if delivery_code(order) == Delivery.PARTIALLY_DELIVERED else 0
        g["value"] += pricing.due_amount(order)
        g["collected"] += collected.get(order.id, ZERO)
    rows = [
        {
            "date": str(day),
            "depot": names.get(depot, depot or "—"),
            "memos": g["memos"],
            "partial_memos": g["partial"],
            "delivered_value": _money(g["value"]),
            "collected": _money(g["collected"]),
            "outstanding": _money(max(g["value"] - g["collected"], ZERO)),
        }
        for (day, depot), g in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1] or ""), reverse=True)
    ]
    return {"report": "daily_sales_by_depot", "rows": rows}


def report_product_sales(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Delivered quantity (paid + free) and value per product for approved deliveries."""
    orders = _approved(_orders(db, params, DELIVERED_CODES))
    groups: Dict[str, Dict[str, Any]] = {}
    for order in orders:
        for item in pricing.billable_items(order.items or []):
            paid = pricing.delivered_paid_quantity(item)
            delivered = pricing.to_decimal(item.delivered_quantity if item.delivered_quantity is not None
                                           else pricing.total_quantity_of(item))
            g = groups.setdefault(item.product_code, {"name": item.product_name, "qty": ZERO, "paid": ZERO, "value": ZERO})
            g["qty"] += delivered
            g["paid"] += paid
            g["value"] += pricing.line_amount(item, paid)
    rows = [
        {
            "product_code": code,
            "product_name": g["name"],
            "delivered_quantity": float(g["qty"]),
            "charged_quantity": float(g["paid"]),
            "free_quantity": float(max(g["qty"] - g["paid"], ZERO)),
            "value": _money(g["value"]),
        }
        for code, g in sorted(groups.items(), key=lambda item: item[1]["value"], reverse=True)
    ]
    return {"report": "product_wise_sales", "rows": rows}


def report_collections_by_person(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Money collected per collection person and day, split into deposited and still in hand."""
    q = db.query(CollectionTransaction, Order.depot_code).join(Order, Order.id == CollectionTransaction.order_id)
    if params.get("depot_code"):
        q = q.filter(Order.depot_code == params["depot_code"])
    start, end = _date(params.get("date_from")), _date(params.get("date_to"))
    if start:
        q = q.filter(CollectionTransaction.collection_date >= start)
    if end:
        q = q.filter(CollectionTransaction.collection_date <= end)
    groups: Dict[tuple, Dict[str, Any]] = {}
    for tx, _depot in q.all():
        key = (tx.collection_date, tx.collection_person_id)
        g = groups.setdefault(key, {"count": 0, "memos": set(), "collected": ZERO, "deposited": ZERO})
        amount = pricing.to_decimal(tx.collected_amount)
        g["count"] += 1
        g["memos"].add(tx.order_id)
        g["collected"] += amount
        if tx.deposit_id:
            g["deposited"] += amount
    people = {
        e.id: (f"{e.first_name} {e.last_name or ''}".strip(), e.employee_id)
        for e in db.query(Employee).filter(Employee.id.in_({k[1] for k in groups} or {0})).all()
    }
    rows = [
        {
            "date": str(day),
            "collection_person": people.get(person, ("—", None))[0],
            "employee_id": people.get(person, ("—", None))[1],
            "memos": len(g["memos"]),
            "collections": g["count"],
            "collected": _money(g["collected"]),
            "in_deposit": _money(g["deposited"]),
            "not_yet_deposited": _money(g["collected"] - g["deposited"]),
        }
        for (day, person), g in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1]), reverse=True)
    ]
    return {"report": "collections_by_person", "rows": rows}


def _open_memos(db: Session, params: Dict[str, Any]):
    orders = [
        o for o in _approved(_orders(db, params, DELIVERED_CODES))
        if collection_code(o) in OPEN_COLLECTION_CODES
    ]
    collected = _collected_by_order(db, [o.id for o in orders])
    memos = []
    for order in orders:
        due = pricing.due_amount(order)
        paid = collected.get(order.id, ZERO)
        if due - paid > Decimal("0.005"):
            memos.append((order, due, paid))
    return memos


def report_outstanding_by_customer(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """What each customer still owes for delivered memos, with the age of the oldest unpaid memo."""
    today = business_today()
    groups: Dict[str, Dict[str, Any]] = {}
    for order, due, paid in _open_memos(db, params):
        key = order.customer_code or order.customer_name
        g = groups.setdefault(key, {"name": order.customer_name, "memos": 0, "due": ZERO, "paid": ZERO, "oldest": order.delivery_date})
        g["memos"] += 1
        g["due"] += due
        g["paid"] += paid
        if order.delivery_date and (g["oldest"] is None or order.delivery_date < g["oldest"]):
            g["oldest"] = order.delivery_date
    rows = [
        {
            "customer_code": code,
            "customer_name": g["name"],
            "open_memos": g["memos"],
            "delivered_value": _money(g["due"]),
            "collected": _money(g["paid"]),
            "outstanding": _money(g["due"] - g["paid"]),
            "oldest_memo_date": str(g["oldest"]) if g["oldest"] else None,
            "days_outstanding": (today - g["oldest"]).days if g["oldest"] else None,
        }
        for code, g in sorted(groups.items(), key=lambda item: item[1]["due"] - item[1]["paid"], reverse=True)
    ]
    return {"report": "outstanding_by_customer", "rows": rows}


def report_pending_collection(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Every delivered memo that is not fully paid."""
    today = business_today()
    rows = [
        {
            "memo": order.memo_number,
            "delivery_date": str(order.delivery_date),
            "customer_code": order.customer_code,
            "customer_name": order.customer_name,
            "route": order.route_code,
            "collection_status": collection_label(collection_code(order)),
            "delivered_value": _money(due),
            "collected": _money(paid),
            "outstanding": _money(due - paid),
            "days": (today - order.delivery_date).days if order.delivery_date else None,
        }
        for order, due, paid in sorted(_open_memos(db, params), key=lambda m: m[0].delivery_date or today)
    ]
    return {"report": "pending_collection", "rows": rows}


def _stock_rows(db: Session, params: Dict[str, Any], *, within_days: Optional[int] = None) -> List[Dict[str, Any]]:
    today = business_today()
    q = (
        db.query(ProductItemStockDetail, ProductItemStock, Product, Depot)
        .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
        .join(Product, Product.id == ProductItemStock.product_id)
        .outerjoin(Depot, Depot.id == ProductItemStock.depot_id)
        .filter(ProductItemStockDetail.quantity > 0)
    )
    if params.get("depot_code"):
        q = q.filter(Depot.code == params["depot_code"])
    if within_days is not None:
        from datetime import timedelta
        q = q.filter(
            ProductItemStockDetail.expiry_date.isnot(None),
            ProductItemStockDetail.expiry_date <= today + timedelta(days=within_days),
        )
    q = q.order_by(ProductItemStockDetail.expiry_date.asc().nullslast(), Product.name.asc())
    rows = []
    for detail, _header, product, depot in q.all():
        days = (detail.expiry_date - today).days if detail.expiry_date else None
        rows.append({
            "depot": depot.name if depot else "—",
            "product_code": product.code,
            "product_name": product.name,
            "batch": detail.batch_no,
            "expiry_date": str(detail.expiry_date) if detail.expiry_date else None,
            "days_to_expiry": days,
            "expiry_state": "Expired" if days is not None and days <= 0 else ("Near expiry" if days is not None and days <= 90 else "OK"),
            "on_hand": float(pricing.to_decimal(detail.quantity)),
            "available": float(pricing.to_decimal(detail.available_quantity)),
            "reserved": float(pricing.to_decimal(detail.reserved_quantity)),
            "stock_status": detail.status or "Unrestricted",
        })
    return rows


def report_batch_stock(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Batch-wise stock by depot with expiry, earliest expiry first."""
    return {"report": "batch_wise_stock", "rows": _stock_rows(db, params)}


def report_near_expiry(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Batches in stock that expire within 90 days (or have expired)."""
    return {"report": "near_expiry_alert", "rows": _stock_rows(db, params, within_days=90)}


def report_delivery_performance(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Delivery outcomes per day and depot (approved outcomes and postponements)."""
    orders = _orders(db, params, OUTCOME_CODES)
    names = _depot_names(db)
    groups: Dict[tuple, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for order in orders:
        code = delivery_code(order)
        g = groups[(order.delivery_date, order.depot_code)]
        g["memos"] += 1
        g[code] += 1
    rows = []
    for (day, depot), g in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1] or ""), reverse=True):
        succeeded = g[Delivery.DELIVERED] + g[Delivery.PARTIALLY_DELIVERED]
        rows.append({
            "date": str(day),
            "depot": names.get(depot, depot or "—"),
            "memos": g["memos"],
            "delivered": g[Delivery.DELIVERED],
            "partially_delivered": g[Delivery.PARTIALLY_DELIVERED],
            "postponed": g[Delivery.POSTPONED],
            "not_delivered": g[Delivery.NOT_DELIVERED],
            "success_rate_percent": round(100 * succeeded / g["memos"], 1) if g["memos"] else 0,
        })
    return {"report": "delivery_success_rate", "rows": rows}


def report_failed_delivery(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Memos that were postponed or not delivered, with the customer and loading."""
    orders = _orders(db, params, (Delivery.POSTPONED, Delivery.NOT_DELIVERED))
    rows = [
        {
            "delivery_date": str(o.delivery_date),
            "memo": o.memo_number,
            "customer_code": o.customer_code,
            "customer_name": o.customer_name,
            "route": o.route_code,
            "outcome": "Postponed" if delivery_code(o) == Delivery.POSTPONED else "Not delivered",
            "loading_number": o.loading_number,
            "memo_value": _money(pricing.order_amount(o)),
        }
        for o in sorted(orders, key=lambda o: o.delivery_date, reverse=True)
    ]
    return {"report": "failed_delivery", "rows": rows}


def report_stock_out_tracking(db: Session, params: Dict[str, Any]) -> Dict[str, Any]:
    """Sample/gift and export issues (stock out with no sale), line by line."""
    q = db.query(StockOutDelivery).options(
        selectinload(StockOutDelivery.items), selectinload(StockOutDelivery.depot),
    )
    if params.get("depot_code"):
        q = q.join(Depot, Depot.id == StockOutDelivery.depot_id).filter(Depot.code == params["depot_code"])
    start, end = _date(params.get("date_from")), _date(params.get("date_to"))
    if start:
        q = q.filter(StockOutDelivery.delivery_date >= start)
    if end:
        q = q.filter(StockOutDelivery.delivery_date <= end)
    products = {p.id: p for p in db.query(Product).all()}
    rows = []
    for doc in q.order_by(StockOutDelivery.delivery_date.desc(), StockOutDelivery.id.desc()).all():
        for item in doc.items:
            product = products.get(item.product_id)
            rows.append({
                "date": str(doc.delivery_date),
                "number": doc.delivery_number,
                "type": "Export" if doc.delivery_type == "EXPORT" else "Sample/Gift",
                "status": doc.status,
                "depot": doc.depot.name if doc.depot else "—",
                "recipient_or_destination": doc.recipient_name if doc.delivery_type != "EXPORT" else doc.destination_country,
                "product_code": product.code if product else None,
                "product_name": product.name if product else None,
                "batch": item.batch_number,
                "quantity": float(pricing.to_decimal(item.quantity)),
            })
    return {"report": "commercial_sample_tracking", "rows": rows}
