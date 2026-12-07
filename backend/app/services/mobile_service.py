"""Delivery app (LogiCollect Pro) business rules: docs/MOBILE_API.md.

The delivery person (role ``delivery``) works only on memos assigned to them; every
action uses the signed-in user from the JWT, never an id from the request.

Flow per memo:  accept -> check in (GPS) -> field report (per-item quantities, cash taken,
cash/credit) -> the depot approves the delivery on the web (stock and money post there,
pre-filled from the field report) -> later payments of an unpaid/credit balance (collect).

Nothing in a field report moves stock or money by itself. Callers own the transaction.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable, Optional

from fastapi import HTTPException, status
from haversine import haversine
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, selectinload

from app.core.business_date import business_today
from app.models import (
    CollectionDeposit,
    CollectionTransaction,
    Customer,
    Employee,
    Order,
    Product,
    Route,
    RouteStop,
)
from app.models_platform import OrderStatusHistory, ReturnVerification
from app.services import collection_service
from app.services import tracking_service
from app.services import deposit_service
from app.services import pricing_service as pricing
from app.services import receivable_service as receivables
from app.services.status_service import (
    Collection,
    Delivery,
    FINAL_DELIVERY_OUTCOMES,
    OPEN_COLLECTION_CODES,
    StatusTransitionService,
    collection_code,
    collection_label,
    delivery_code,
    delivery_label,
)

SOURCE = "MOBILE_APP"
ZERO = Decimal("0")

OUTCOME_EVENTS = {
    "FULL": "DELIVER_FULL",
    "PARTIAL": "DELIVER_PARTIAL",
    "POSTPONED": "POSTPONE",
    "NOT_DELIVERED": "REFUSE",
}
PAYMENT_MODES = ("cash", "credit")
# Delivery states in which the delivery person can still act on a memo.
ACTIVE_STATES = (Delivery.ASSIGNED, Delivery.IN_DELIVERY, Delivery.DELIVERY_IN_PROGRESS) + tuple(FINAL_DELIVERY_OUTCOMES)


def _bad(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _label(order: Order) -> str:
    return order.memo_number or order.order_number or str(order.id)


def person_name(user: Optional[Employee]) -> Optional[str]:
    return f"{user.first_name} {user.last_name or ''}".strip() if user else None


# --------------------------------------------------------------------------- memos
def my_memo_query(db: Session, user: Employee):
    return (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.assigned_to == user.id, Order.loading_number.isnot(None))
    )


def my_memos(db: Session, user: Employee, on_date: Optional[date] = None) -> list[Order]:
    """Memos on my loadings: of one loading date, or (default) everything not yet approved plus today's."""
    query = my_memo_query(db, user)
    if on_date:
        query = query.filter(Order.loading_date == on_date)
    else:
        query = query.filter(or_(Order.delivery_approved_at.is_(None), Order.loading_date == business_today()))
    return query.order_by(Order.loading_number, Order.route_code, Order.id).all()


def get_my_memo(db: Session, user: Employee, order_id: int, *, lock: bool = False) -> Order:
    query = db.query(Order).filter(Order.id == order_id)
    if lock:
        query = query.with_for_update()
    order = query.first()
    # 404 (not 403) so other people's memo ids are not confirmed.
    if order is None or order.assigned_to != user.id or not order.loading_number:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memo not found")
    return order


def _customers_by_code(db: Session, orders: Iterable[Order]) -> dict[str, Customer]:
    codes = {o.customer_code or o.customer_id for o in orders if (o.customer_code or o.customer_id)}
    if not codes:
        return {}
    return {c.code: c for c in db.query(Customer).filter(Customer.code.in_(codes)).all()}


def _products_by_code(db: Session, orders: Iterable[Order]) -> dict[str, Product]:
    codes = {item.product_code for o in orders for item in (o.items or []) if item.product_code}
    if not codes:
        return {}
    rows = db.query(Product).filter(or_(Product.code.in_(codes), Product.old_code.in_(codes), Product.new_code.in_(codes))).all()
    found: dict[str, Product] = {}
    for product in rows:
        for code in (product.code, product.old_code, product.new_code):
            if code in codes:
                found.setdefault(code, product)
    return found


def _outstanding_by_customer(db: Session, codes: set[str]) -> dict[str, Decimal]:
    if not codes:
        return {}
    rows = receivables.memo_rows(db, receivables.open_memo_query(db).filter(Order.customer_code.in_(codes)).all())
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for row in rows:
        totals[row["customer_code"]] += row["outstanding"]
    return totals


def _reported_quantities(order: Order) -> Optional[dict]:
    if not order.field_reported_at:
        return None
    return {
        item.id: pricing.to_decimal(item.reported_delivered_quantity)
        for item in pricing.billable_items(order.items)
    }


def memo_amounts(order: Order) -> dict:
    """Money on a memo as the app shows it: approved figures once the depot approved, else the field report."""
    total = pricing.order_amount(order)
    credit_note = ZERO
    if order.delivery_approved_at:
        delivered = pricing.due_amount(order)
        collected = pricing.to_decimal(order.collected_amount)
        credit_note = pricing.to_decimal(order.credit_note_amount)
    else:
        reported = _reported_quantities(order)
        delivered = pricing.amount_for_delivered(order, reported) if reported is not None else None
        collected = pricing.to_decimal(order.field_collected_amount) if order.field_reported_at else ZERO
    balance = (delivered - credit_note - collected) if delivered is not None else total - collected
    return {
        "total_amount": pricing.money(total),
        "delivered_amount": pricing.money(delivered) if delivered is not None else None,
        "credit_note_amount": pricing.money(credit_note),
        "collected_amount": pricing.money(collected),
        "balance_due": pricing.money(max(balance, ZERO)),
    }


def memo_out(order: Order, customer: Optional[Customer], products: dict, outstanding: Decimal) -> dict:
    items = []
    cold_chain = False
    for item in pricing.billable_items(order.items):
        product = products.get(item.product_code)
        is_cold = bool(product and product.cold_chain_available)
        cold_chain = cold_chain or is_cold
        items.append({
            "id": item.id,
            "product_code": item.product_code,
            "product_name": item.product_name,
            "pack_size": item.pack_size,
            "unit": (product.unit_of_measure if product else None) or "PCS",
            "quantity": pricing.paid_quantity_of(item),
            "free_goods": pricing.to_decimal(item.free_goods),
            "total_quantity": pricing.total_quantity_of(item),
            "unit_price": pricing.money(pricing.unit_price_of(item)),
            "discount_percent": pricing.discount_of(item),
            "net_unit_price": pricing.money(pricing.net_unit_price(item)),
            "line_amount": pricing.line_amount(item),
            "reported_delivered_quantity": item.reported_delivered_quantity,
            "delivered_quantity": item.delivered_quantity,
            "cold_chain": is_cold,
        })
    code = delivery_code(order)
    ccode = collection_code(order) if order.delivery_approved_at else None
    return {
        "id": order.id,
        "memo_number": order.memo_number,
        "loading_number": order.loading_number,
        "loading_date": order.loading_date,
        "delivery_date": order.delivery_date,
        "route_code": order.route_code,
        "route_name": order.route_name,
        "customer_id": customer.id if customer else None,
        "customer_code": order.customer_code or order.customer_id,
        "customer_name": order.customer_name,
        "customer_address": (customer.address if customer else None) or order.area,
        "customer_phone": customer.phone if customer else None,
        "customer_outstanding": pricing.money(outstanding),
        "credit_allowed": bool(customer and customer.credit_status_credit),
        "delivery_status": code,
        "delivery_status_label": delivery_label(code),
        "collection_status": ccode,
        "collection_status_label": collection_label(ccode) if ccode else None,
        "accepted": bool(order.mobile_accepted),
        "accepted_at": order.mobile_accepted_at,
        "checked_in_at": order.checked_in_at,
        "field_outcome": order.field_outcome,
        "field_reason": order.field_reason,
        "field_reported_at": order.field_reported_at,
        "field_payment_mode": order.field_payment_mode,
        "credit_due_date": order.credit_due_date,
        "delivery_approved": order.delivery_approved_at is not None,
        "delivery_approved_at": order.delivery_approved_at,
        "has_cold_chain": cold_chain,
        **memo_amounts(order),
        "items": items,
    }


def memos_out(db: Session, orders: list[Order]) -> list[dict]:
    customers = _customers_by_code(db, orders)
    products = _products_by_code(db, orders)
    outstanding = _outstanding_by_customer(db, {o.customer_code for o in orders if o.customer_code})
    return [
        memo_out(o, customers.get(o.customer_code or o.customer_id), products, outstanding.get(o.customer_code, ZERO))
        for o in orders
    ]


# --------------------------------------------------------------------------- actions
def accept(db: Session, user: Employee, order: Order) -> None:
    if order.delivery_approved_at:
        raise _bad(f"Memo {_label(order)}: delivery is already approved")
    if delivery_code(order) == Delivery.ASSIGNED:
        StatusTransitionService.transition(db, order, "ACCEPT_ASSIGNMENT", user, source_system=SOURCE)
    if not order.mobile_accepted:
        order.mobile_accepted = True
        order.mobile_accepted_by = str(user.id)
        order.mobile_accepted_at = datetime.utcnow()


def check_in(db: Session, user: Employee, order: Order, latitude: Optional[float], longitude: Optional[float]) -> None:
    if order.delivery_approved_at:
        raise _bad(f"Memo {_label(order)}: delivery is already approved")
    current = delivery_code(order)
    if current not in (Delivery.ASSIGNED, Delivery.IN_DELIVERY):
        if order.checked_in_at:
            return  # already checked in (repeat tap): nothing to do
        raise _bad(f"Memo {_label(order)} is {delivery_label(current)}; cannot check in")
    accept(db, user, order)
    StatusTransitionService.transition(
        db, order, "CHECK_IN", user, source_system=SOURCE, geo_latitude=latitude, geo_longitude=longitude,
    )
    order.checked_in_at = datetime.utcnow()
    order.check_in_latitude = latitude
    order.check_in_longitude = longitude
    tracking_service.record_location(db, user, latitude, longitude, source="check_in", order_id=order.id)


def _report_quantities(order: Order, outcome: str, lines: list) -> dict:
    items = {item.id: item for item in pricing.billable_items(order.items)}
    if outcome == "FULL":
        return {item_id: pricing.total_quantity_of(item) for item_id, item in items.items()}
    if outcome in ("POSTPONED", "NOT_DELIVERED"):
        return {item_id: ZERO for item_id in items}
    given: dict = {}
    for line in lines or []:
        item_id = int(line["order_item_id"])
        if item_id not in items:
            raise _bad(f"Item {item_id} is not on memo {_label(order)}")
        if item_id in given:
            raise _bad(f"Item {item_id} is listed twice")
        qty = pricing.to_decimal(line.get("delivered_quantity"), default=Decimal("-1"))
        ordered = pricing.total_quantity_of(items[item_id])
        if qty < 0 or qty > ordered:
            raise _bad(f"{items[item_id].product_name or items[item_id].product_code}: delivered quantity must be between 0 and {ordered}")
        given[item_id] = qty
    if set(given) != set(items):
        raise _bad("Enter the delivered quantity for every item")
    delivered = sum(given.values(), ZERO)
    total = sum((pricing.total_quantity_of(i) for i in items.values()), ZERO)
    if delivered == 0:
        raise _bad("Nothing delivered: choose Postponed or Not delivered instead")
    if delivered == total:
        raise _bad("Everything delivered: choose Full delivery instead")
    return given


def report_delivery(
    db: Session,
    user: Employee,
    order: Order,
    *,
    outcome: str,
    items: list,
    reason: Optional[str],
    collected_amount,
    payment_mode: Optional[str],
    credit_due_date: Optional[date],
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> None:
    """Record what happened at the customer. Can be corrected until the depot approves the delivery."""
    outcome = (outcome or "").strip().upper()
    if outcome not in OUTCOME_EVENTS:
        raise _bad("Outcome must be FULL, PARTIAL, POSTPONED or NOT_DELIVERED")
    if order.delivery_approved_at:
        raise _bad(f"Memo {_label(order)}: delivery is already approved")
    current = delivery_code(order)
    if current not in ACTIVE_STATES:
        raise _bad(f"Memo {_label(order)} is {delivery_label(current)}")
    reason = (reason or "").strip() or None
    if outcome in ("POSTPONED", "NOT_DELIVERED", "PARTIAL") and not reason:
        raise _bad("Give a reason for the goods not delivered")

    quantities = _report_quantities(order, outcome, items)
    value = pricing.money(pricing.amount_for_delivered(order, quantities))
    collected = pricing.money(pricing.to_decimal(collected_amount))
    mode = (payment_mode or "cash").strip().lower()
    if mode not in PAYMENT_MODES:
        raise _bad("Payment mode must be cash or credit")
    if collected < 0 or collected > value:
        raise _bad(f"Collected amount must be between 0 and {value} (value of the goods delivered)")
    if outcome in ("POSTPONED", "NOT_DELIVERED"):
        mode, credit_due_date = "cash", None
    if mode == "credit":
        if collected >= value:
            raise _bad("Fully paid: choose cash")
        if credit_due_date is None:
            raise _bad("Enter the date the customer will pay the credit")
        if credit_due_date < business_today():
            raise _bad("The credit due date cannot be in the past")
    else:
        credit_due_date = None

    accept(db, user, order)
    StatusTransitionService.transition(
        db, order, OUTCOME_EVENTS[outcome], user, reason=reason, source_system=SOURCE,
        geo_latitude=latitude, geo_longitude=longitude,
    )
    for item in pricing.billable_items(order.items):
        item.reported_delivered_quantity = quantities[item.id]
    order.field_outcome = outcome
    order.field_reason = reason
    order.field_reported_at = datetime.utcnow()
    order.field_reported_by = user.id
    order.field_collected_amount = collected
    order.field_payment_mode = mode
    order.credit_due_date = credit_due_date
    tracking_service.record_location(db, user, latitude, longitude, source="delivery", order_id=order.id)


def apply_field_collection(db: Session, order: Order, user: Employee) -> Optional[str]:
    """At delivery approval: record the cash the delivery person took at the door (and credit terms).

    Returns a warning when the cash reported is more than the approved delivery is worth.
    """
    if not order.field_reported_at or order.delivery_approved_at is None:
        return None
    reported = pricing.money(pricing.to_decimal(order.field_collected_amount))
    credit = order.field_payment_mode == "credit"
    if reported <= 0 and not credit:
        return None
    due = pricing.cash_due(order)
    amount = min(reported, due)
    collection_service.set_collected_total(
        db, order, amount, user,
        credit=credit,
        collection_person_id=order.field_reported_by or order.assigned_to,
        source_system=SOURCE,
        remarks="Collected at delivery (delivery app)",
    )
    order.collection_source = "Mobile App"
    if reported > due:
        return f"memo {_label(order)}: {reported} collected in the app but the approved delivery is worth {due}; {amount} recorded"
    return None


def clear_field_report(order: Order) -> None:
    """A postponed memo leaves its loading; the next attempt starts with a fresh report."""
    order.checked_in_at = None
    order.check_in_latitude = None
    order.check_in_longitude = None
    order.field_outcome = None
    order.field_reason = None
    order.field_reported_at = None
    order.field_reported_by = None
    order.field_collected_amount = None
    order.field_payment_mode = None
    for item in order.items or []:
        item.reported_delivered_quantity = None


def collect_later(
    db: Session,
    user: Employee,
    order: Order,
    *,
    amount,
    note: Optional[str],
    credit_due_date: Optional[date] = None,
) -> None:
    """A later payment of an unpaid or credit balance on one of my approved memos.

    With `credit_due_date` the part not paid now goes on credit until that date; an amount of 0
    with a due date only puts the balance on credit.
    """
    if not order.delivery_approved_at:
        raise _bad("This memo's delivery is not approved yet: record the cash in the delivery report")
    if collection_code(order) not in OPEN_COLLECTION_CODES:
        raise _bad(f"Memo {_label(order)} has nothing left to collect")
    amount = pricing.money(pricing.to_decimal(amount))
    if amount < 0 or (amount == 0 and credit_due_date is None):
        raise _bad("Amount must be more than 0")
    outstanding = pricing.money(pricing.cash_due(order) - pricing.to_decimal(order.collected_amount))
    if amount > outstanding:
        raise _bad(f"Amount cannot be more than the balance due ({outstanding})")
    if credit_due_date is not None:
        if amount >= outstanding:
            raise _bad("Fully paid: no credit date needed")
        if credit_due_date < business_today():
            raise _bad("The credit due date cannot be in the past")
        order.credit_due_date = credit_due_date
    still_credit = amount < outstanding and (
        credit_due_date is not None or collection_code(order) == Collection.CREDIT
    )
    collection_service.add_collection(
        db, order, amount, user,
        credit=still_credit,
        collection_person_id=user.id,
        source_system=SOURCE,
        remarks=(note or "").strip() or "Collected later (delivery app)",
    )
    if amount > 0:
        # New money needs the depot's collection approval again.
        order.collection_approved = False


# --------------------------------------------------------------------------- wallet and deposits
def wallet(db: Session, user: Employee) -> dict:
    today = business_today()
    tx = db.query(CollectionTransaction).filter(CollectionTransaction.collection_person_id == user.id)
    recorded = pricing.to_decimal(tx.with_entities(func.coalesce(func.sum(CollectionTransaction.collected_amount), 0)).scalar())
    undeposited = deposit_service.undeposited_amount(db, user.id)
    today_recorded = pricing.to_decimal(
        tx.filter(CollectionTransaction.collection_date == today)
        .with_entities(func.coalesce(func.sum(CollectionTransaction.collected_amount), 0)).scalar()
    )
    awaiting = ZERO
    awaiting_today = ZERO
    for order in db.query(Order).filter(
        Order.field_reported_by == user.id,
        Order.delivery_approved_at.is_(None),
        Order.field_collected_amount > 0,
    ).all():
        amount = pricing.to_decimal(order.field_collected_amount)
        awaiting += amount
        if order.field_reported_at and order.field_reported_at.date() >= today - timedelta(days=1):
            awaiting_today += amount
    deposits = db.query(CollectionDeposit).filter(
        CollectionDeposit.collection_person_id == user.id,
        or_(CollectionDeposit.rejected.is_(False), CollectionDeposit.rejected.is_(None)),
    ).all()
    pending = sum((pricing.to_decimal(d.deposit_amount) for d in deposits if not d.approved), ZERO)
    approved = sum((pricing.to_decimal(d.deposit_amount) for d in deposits if d.approved), ZERO)
    to_hand_in = sum((pricing.to_decimal(d.remaining_amount) for d in deposits), ZERO)
    credit_rows = [
        r for r in receivables.memo_rows(db, receivables.open_memo_query(db).filter(Order.assigned_to == user.id).all())
        if r["is_credit"]
    ]
    credit = sum((r["outstanding"] for r in credit_rows), ZERO)
    cash_in_hand = undeposited + awaiting + to_hand_in
    return {
        "cash_in_hand": pricing.money(cash_in_hand),
        "undeposited_amount": pricing.money(undeposited),
        "awaiting_approval_amount": pricing.money(awaiting),
        "to_hand_in_at_depot": pricing.money(to_hand_in),
        "deposited_pending_amount": pricing.money(pending),
        "deposited_approved_amount": pricing.money(approved),
        "total_collected": pricing.money(recorded + awaiting),
        "collected_today": pricing.money(today_recorded + awaiting_today),
        "credit_outstanding": pricing.money(credit),
        "credit_memos": len(credit_rows),
        "can_deposit": undeposited > 0,
    }


def deposit_out(deposit: CollectionDeposit) -> dict:
    method = deposit.deposit_method
    return {
        "id": deposit.id,
        "deposit_number": deposit.deposit_number,
        "deposit_date": deposit.deposit_date,
        "method": getattr(method, "value", method),
        "deposit_amount": deposit.deposit_amount,
        "total_collection_amount": deposit.total_collection_amount,
        "remaining_amount": deposit.remaining_amount,
        "transaction_number": deposit.transaction_number,
        "attachment_url": deposit.attachment_url,
        "notes": deposit.notes,
        "status": "REJECTED" if deposit.rejected else ("APPROVED" if deposit.approved else "PENDING"),
        "approved_at": deposit.approved_at,
        "created_at": deposit.created_at,
    }


# --------------------------------------------------------------------------- route, returns, activity
def _stop_status(codes: set[str]) -> str:
    if Delivery.DELIVERY_IN_PROGRESS in codes:
        return "checked_in"
    if codes & {Delivery.ASSIGNED, Delivery.IN_DELIVERY}:
        return "pending"
    if codes <= {Delivery.DELIVERED}:
        return "delivered"
    if codes & {Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED}:
        return "partial"
    if codes <= {Delivery.POSTPONED}:
        return "postponed"
    if codes <= {Delivery.NOT_DELIVERED, Delivery.CANCELLED}:
        return "not_delivered"
    return "pending"


def my_route(db: Session, user: Employee, on_date: Optional[date] = None) -> dict:
    """My stops in route order (RouteStop sequence), one stop per customer, with real statuses.

    Without a date it covers the same memos as the memo list (not yet approved, plus today's),
    so a loading that went out yesterday and is still on the road keeps its route.
    """
    orders = my_memos(db, user, on_date)
    customers = _customers_by_code(db, orders)
    route_codes = {o.route_code for o in orders if o.route_code}
    stops_by_key: dict[tuple, RouteStop] = {}
    if route_codes:
        for stop, route_code in (
            db.query(RouteStop, Route.route_id).join(Route, Route.id == RouteStop.route_id)
            .filter(Route.route_id.in_(route_codes)).all()
        ):
            if stop.customer_id:
                stops_by_key[(route_code, stop.customer_id)] = stop

    groups: dict[str, dict] = {}
    for order in orders:
        customer = customers.get(order.customer_code or order.customer_id)
        key = order.customer_code or order.customer_name
        stop = stops_by_key.get((order.route_code, customer.id)) if customer else None
        g = groups.setdefault(key, {
            "customer_id": customer.id if customer else None,
            "customer_code": order.customer_code,
            "customer_name": order.customer_name,
            "address": (customer.address if customer else None) or (stop.address if stop else None) or order.area,
            "phone": customer.phone if customer else None,
            "route_code": order.route_code,
            "sequence": stop.stop_sequence if stop else None,
            "latitude": float(stop.latitude) if stop and stop.latitude is not None else None,
            "longitude": float(stop.longitude) if stop and stop.longitude is not None else None,
            "memo_ids": [],
            "memo_numbers": [],
            "codes": set(),
            "checked_in_at": None,
            "delivered_at": None,
            "first_id": order.id,
        })
        g["memo_ids"].append(order.id)
        g["memo_numbers"].append(order.memo_number)
        g["codes"].add(delivery_code(order))
        if order.checked_in_at and (g["checked_in_at"] is None or order.checked_in_at < g["checked_in_at"]):
            g["checked_in_at"] = order.checked_in_at
        if order.field_reported_at and (g["delivered_at"] is None or order.field_reported_at > g["delivered_at"]):
            g["delivered_at"] = order.field_reported_at
        if g["latitude"] is None and order.check_in_latitude is not None:
            g["latitude"] = float(order.check_in_latitude)
            g["longitude"] = float(order.check_in_longitude)

    stops = sorted(groups.values(), key=lambda g: (g["route_code"] or "", g["sequence"] is None, g["sequence"] or 0, g["first_id"]))
    previous = None
    result = []
    for g in stops:
        distance = None
        if previous and None not in (previous[0], previous[1], g["latitude"], g["longitude"]):
            distance = round(haversine(previous, (g["latitude"], g["longitude"])), 2)
        previous = (g["latitude"], g["longitude"])
        status_code = _stop_status(g.pop("codes"))
        g.pop("first_id")
        result.append({
            **g,
            "status": status_code,
            "distance_from_previous_km": distance,
            # Town traffic: about 20 km/h between stops.
            "estimated_minutes": int(round(distance / 20 * 60)) if distance is not None else None,
        })
    done = sum(1 for s in result if s["status"] in ("delivered", "partial", "postponed", "not_delivered"))
    return {"date": on_date or business_today(), "stops": result, "total_stops": len(result), "completed_stops": done}


def _return_value(item, delivered) -> Decimal:
    """Value of the goods of a line that went back: paid goods are delivered first, so free goods come back first."""
    kept = min(pricing.to_decimal(delivered), pricing.paid_quantity_of(item))
    return pricing.line_amount(item) - pricing.line_amount(item, kept)


def my_returns(db: Session, user: Employee) -> list[dict]:
    """Goods to hand back at the depot (field report) and their check status after approval."""
    rows: list[dict] = []
    orders = (
        my_memo_query(db, user)
        .filter(or_(Order.delivery_approved_at.is_(None), Order.loading_date >= business_today() - timedelta(days=30)))
        .all()
    )
    products = _products_by_code(db, orders)
    approved_ids = [o.id for o in orders if o.delivery_approved_at]
    checks: dict[tuple, list] = defaultdict(list)
    if approved_ids:
        for check in db.query(ReturnVerification).filter(ReturnVerification.order_id.in_(approved_ids)).all():
            checks[(check.order_id, check.product_id)].append(check)
    for order in orders:
        for item in pricing.billable_items(order.items):
            ordered = pricing.total_quantity_of(item)
            product = products.get(item.product_code)
            base = {
                "order_id": order.id,
                "memo_number": order.memo_number,
                "customer_name": order.customer_name,
                "order_item_id": item.id,
                "product_code": item.product_code,
                "product_name": item.product_name,
                "unit": (product.unit_of_measure if product else None) or "PCS",
                "ordered_quantity": ordered,
                "net_unit_price": pricing.money(pricing.net_unit_price(item)),
                "reason": order.field_reason,
            }
            if order.delivery_approved_at:
                for check in checks.get((order.id, product.id if product else None), []):
                    rows.append({
                        **base,
                        "return_value": _return_value(item, item.delivered_quantity),
                        "delivered_quantity": item.delivered_quantity,
                        "return_quantity": check.expected_return_quantity,
                        "status": "VERIFIED" if check.status == "VERIFIED" else "WAITING_CHECK",
                        "verified_at": check.verified_at,
                        "reference": check.verification_number,
                    })
            elif order.field_reported_at and order.field_outcome != "POSTPONED":
                back = ordered - pricing.to_decimal(item.reported_delivered_quantity)
                if back > 0:
                    rows.append({
                        **base,
                        "return_value": _return_value(item, item.reported_delivered_quantity),
                        "delivered_quantity": item.reported_delivered_quantity,
                        "return_quantity": back,
                        "status": "TO_HAND_IN",
                        "verified_at": None,
                        "reference": order.loading_number,
                    })
    return rows


def my_activity(db: Session, user: Employee, limit: int = 50) -> list[dict]:
    rows = (
        db.query(OrderStatusHistory, Order)
        .join(Order, Order.id == OrderStatusHistory.order_id)
        .filter(OrderStatusHistory.changed_by == user.id)
        .order_by(OrderStatusHistory.changed_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "order_id": h.order_id,
            "memo_number": order.memo_number,
            "customer_name": order.customer_name,
            "event": h.event_code,
            "delivery_status": h.to_delivery_status,
            "delivery_status_label": delivery_label(h.to_delivery_status),
            "reason": h.reason,
            "at": h.changed_at,
            # The memo as it is now, so the app can show its money with the event.
            "current_delivery_status": delivery_code(order),
            "collection_status": collection_code(order) if order.delivery_approved_at else None,
            **memo_amounts(order),
        }
        for h, order in rows
    ]


# --------------------------------------------------------------------------- chemists (customers)
CHEMIST_FIELDS = ("name", "type", "phone", "email", "owner_name", "address", "city", "division", "district", "thana", "image_url")


def chemist_out(customer: Customer, outstanding: Decimal = ZERO, credit_note: Decimal = ZERO) -> dict:
    return {
        "id": customer.id,
        "code": customer.code,
        **{field: getattr(customer, field) for field in CHEMIST_FIELDS},
        "credit_limit": customer.credit_limit,
        "payment_days": customer.payment_days,
        "credit_allowed": bool(customer.credit_status_credit),
        "is_active": bool(customer.is_active),
        "outstanding": pricing.money(outstanding),
        "credit_note_balance": pricing.money(credit_note),
    }
