"""Build 8-step order lifecycle progress, plus details, history and the next action, for the Order Tracker."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app import models, schemas

LIFECYCLE_KEYS = [
    ("order_creation", "Order Creation"),
    ("validation", "Validation"),
    ("route_wise", "Route Wise"),
    ("assignment", "Assignment"),
    ("delivery", "Delivery"),
    ("collection", "Collection"),
    ("billing", "Billing"),
    ("mis_report", "MIS Report"),
]

DELIVERED_STATUSES = frozenset(
    {
        "DELIVERED",
        "PARTIALLY_DELIVERED",
        "NOT_DELIVERED",
        "DELIVERY_IN_PROGRESS",
        "IN_DELIVERY",
        "POSTPONED",
    }
)

# Outcomes that end the delivery (a postponed memo goes on a new loading, so it is not one of them).
DELIVERY_COMPLETE_STATUSES = frozenset({"DELIVERED", "PARTIALLY_DELIVERED", "NOT_DELIVERED"})
RECORDED_OUTCOMES = DELIVERY_COMPLETE_STATUSES | {"POSTPONED"}


def _has_billing_deposit(db: Session, order_id: int) -> bool:
    """Billing is complete when every collection of the order is in a deposit and those deposits are approved."""
    rows = (
        db.query(models.CollectionTransaction)
        .filter(models.CollectionTransaction.order_id == order_id)
        .all()
    )
    money_rows = [r for r in rows if (r.collected_amount or 0) != 0]
    if not money_rows:
        return False
    return _deposits_approved(db, money_rows)


def _has_money(db: Session, order_id: int) -> bool:
    rows = db.query(models.CollectionTransaction).filter(models.CollectionTransaction.order_id == order_id).all()
    return any((r.collected_amount or 0) != 0 for r in rows)


def _deposits_approved(db: Session, money_rows) -> bool:
    if any(r.deposit_id is None for r in money_rows):
        return False
    deposit_ids = {r.deposit_id for r in money_rows}
    approved = (
        db.query(models.CollectionDeposit)
        .filter(models.CollectionDeposit.id.in_(deposit_ids), models.CollectionDeposit.approved == True)  # noqa: E712
        .count()
    )
    return approved == len(deposit_ids)


def _is_cancelled(order: models.Order) -> bool:
    return (getattr(order, "delivery_status", None) or "").upper() == "CANCELLED"


def _is_delivery_complete(order: models.Order) -> bool:
    """The depot approved the delivery (older rows: the outcome was recorded and the collection approved)."""
    if getattr(order, "delivery_approved_at", None) is not None:
        return (getattr(order, "delivery_status", None) or "").upper() != "POSTPONED"
    ds = (order.delivery_status or "").upper()
    return ds in DELIVERY_COMPLETE_STATUSES and bool(getattr(order, "collection_approved", False))


def _is_delivery_started(order: models.Order) -> bool:
    if _is_delivery_complete(order):
        return True
    ds = (order.delivery_status or "").upper()
    return ds in DELIVERED_STATUSES or bool(order.loaded)


def _completion_flags(order: models.Order, db: Session) -> dict[str, bool]:
    # Nothing was collected (e.g. not delivered): there is nothing to deposit once the collection is closed.
    has_deposit = _has_billing_deposit(db, order.id) or (
        bool(order.collection_approved) and not _has_money(db, order.id)
    )
    postponed = (getattr(order, "delivery_status", None) or "").upper() == "POSTPONED"
    return {
        # The order exists, so it has been created (a "Draft" is an order waiting for validation).
        "order_creation": True,
        "validation": bool(order.validated),
        "route_wise": bool(order.validated and order.printed),
        # A postponed memo left its loading and needs a new one.
        "assignment": bool(order.loaded or (order.assigned_to and order.loading_number)) and not postponed,
        "delivery": _is_delivery_complete(order),
        "collection": bool(order.collection_approved),
        "billing": has_deposit,
        "mis_report": has_deposit and bool(order.collection_approved),
    }


def _current_stage_index(order: models.Order, completed: dict[str, bool]) -> int:
    """Index of the first stage not yet done (0–7)."""
    for idx, (key, _label) in enumerate(LIFECYCLE_KEYS):
        if not completed[key]:
            return idx
    return len(LIFECYCLE_KEYS) - 1


def _timestamp_for_key(key: str, order: models.Order, event_times: Optional[dict] = None) -> Optional[datetime]:
    times = event_times or {}
    mapping = {
        "order_creation": order.created_at,
        "validation": times.get("validation"),
        "route_wise": getattr(order, "printed_at", None) or times.get("route_wise"),
        "assignment": getattr(order, "loaded_at", None) or getattr(order, "assignment_date", None) or times.get("assignment"),
        "delivery": getattr(order, "delivery_approved_at", None) or times.get("delivery"),
        "collection": getattr(order, "collection_approved_at", None),
        "billing": times.get("billing"),
        "mis_report": times.get("billing"),
    }
    return mapping.get(key)


def build_order_lifecycle_steps(
    order: models.Order, db: Session, event_times: Optional[dict] = None
) -> Tuple[List[schemas.DeliveryProgressNode], str, str]:
    completed = _completion_flags(order, db)
    all_done = all(completed.values())
    current_idx = _current_stage_index(order, completed)
    current_key = LIFECYCLE_KEYS[current_idx][0]
    current_label = LIFECYCLE_KEYS[current_idx][1]
    cancelled = _is_cancelled(order)
    if cancelled:
        current_label = "Cancelled"

    steps: List[schemas.DeliveryProgressNode] = []
    for idx, (key, label) in enumerate(LIFECYCLE_KEYS):
        if completed[key] and (idx != current_idx or all_done):
            status = "completed"
        elif idx == current_idx:
            status = "blocked" if cancelled else "current"
        elif idx < current_idx:
            status = "completed"
        else:
            status = "pending"
        steps.append(
            schemas.DeliveryProgressNode(
                key=key,
                label=label,
                status=status,
                timestamp=_timestamp_for_key(key, order, event_times) if status != "pending" else None,
            )
        )
    return steps, current_key, current_label


# --- Tracker extras: details, history, next action -------------------------------------------

_EVENT_TEXT = {
    "VALIDATE": "Validated (stock reserved, memo number given)",
    "VALIDATE_WITH_EXCEPTION": "Validated, waiting for a manager's approval",
    "APPROVE_EXCEPTION": "Approved by a manager",
    "VALIDATION_FAILED": "Validation failed",
    "REJECT": "Rejected",
    "EDIT": "Order changed (to be validated again)",
    "PRINT_MEMO": "Memo printed",
    "ASSIGN": "Put on a loading",
    "DISPATCH": "Van left the depot",
    "ACCEPT_ASSIGNMENT": "Delivery person accepted the memo in the app",
    "CHECK_IN": "Delivery person checked in at the shop",
    "DELIVER_FULL": "Delivered in full",
    "DELIVER_PARTIAL": "Partly delivered",
    "POSTPONE": "Delivery postponed",
    "REFUSE": "Not delivered (refused)",
    "CANCEL": "Cancelled",
    "APPROVE_DELIVERY": "Delivery approved by the depot",
}


def _event_text(row) -> str:
    code = row.event_code or ""
    if code.startswith("COLLECTION_"):
        from app.services import status_service as st

        return f"Collection: {st.collection_label(row.to_collection_status) or row.to_collection_status}"
    return _EVENT_TEXT.get(code, code.replace("_", " ").capitalize())


def _person(db: Session, employee_id: Optional[int], cache: dict) -> Optional[str]:
    if not employee_id:
        return None
    if employee_id not in cache:
        emp = db.query(models.Employee).filter(models.Employee.id == employee_id).first()
        cache[employee_id] = f"{emp.first_name} {emp.last_name or ''}".strip() if emp else None
    return cache[employee_id]


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def build_tracking_extras(order: models.Order, db: Session) -> dict:
    """Details, history, event times and the next action of one order (for GET /order-deliveries/tracking)."""
    from app.models_platform import OrderStatusHistory
    from app.services import pricing_service as pricing
    from app.services import status_service as st

    names: dict = {}
    rows = (
        db.query(OrderStatusHistory)
        .filter(OrderStatusHistory.order_id == order.id)
        .order_by(OrderStatusHistory.changed_at.asc(), OrderStatusHistory.id.asc())
        .all()
    )
    history = [
        {
            "at": _iso(order.created_at),
            "text": "Order created",
            "by": order.pso_name,
            "detail": None,
        }
    ]
    event_times: dict = {}
    for row in rows:
        history.append(
            {
                "at": _iso(row.changed_at),
                "text": _event_text(row),
                "by": _person(db, row.changed_by, names) or (row.source_system or None),
                "detail": row.reason or row.remarks or None,
            }
        )
        code = row.event_code or ""
        if code in ("VALIDATE", "APPROVE_EXCEPTION"):
            event_times["validation"] = row.changed_at
        elif code == "PRINT_MEMO" and "route_wise" not in event_times:
            event_times["route_wise"] = row.changed_at
        elif code == "ASSIGN":
            event_times["assignment"] = row.changed_at
        elif code in ("DELIVER_FULL", "DELIVER_PARTIAL", "REFUSE"):
            event_times["delivery"] = row.changed_at
    if order.delivery_approved_at:
        history.append(
            {
                "at": _iso(order.delivery_approved_at),
                "text": "Delivery approved by the depot",
                "by": _person(db, getattr(order, "delivery_approved_by", None), names),
                "detail": None,
            }
        )

    deposits = []
    txns = db.query(models.CollectionTransaction).filter(models.CollectionTransaction.order_id == order.id).all()
    deposit_ids = {t.deposit_id for t in txns if t.deposit_id}
    if deposit_ids:
        for dep in db.query(models.CollectionDeposit).filter(models.CollectionDeposit.id.in_(deposit_ids)).all():
            deposits.append(
                {
                    "deposit_number": dep.deposit_number,
                    "deposit_date": _iso(dep.deposit_date),
                    "approved": bool(dep.approved),
                }
            )
            history.append(
                {
                    "at": _iso(dep.created_at) if getattr(dep, "created_at", None) else _iso(dep.deposit_date),
                    "text": f"Cash deposited ({dep.deposit_number})",
                    "by": None,
                    "detail": None,
                }
            )
            if dep.approved and dep.approved_at:
                history.append(
                    {"at": _iso(dep.approved_at), "text": f"Deposit {dep.deposit_number} approved", "by": None, "detail": None}
                )
                event_times["billing"] = max(event_times.get("billing") or dep.approved_at, dep.approved_at)
    history.sort(key=lambda h: h["at"] or "")

    employee = getattr(order, "assigned_employee", None)
    vehicle = getattr(order, "assigned_vehicle_rel", None)
    delivery_code = st.delivery_code(order)
    collection_code = st.collection_code(order)
    total = pricing.order_amount(order)
    due = pricing.cash_due(order) if order.delivery_approved_at else None
    collected = pricing.to_decimal(order.collected_amount)
    details = {
        "customer_name": order.customer_name,
        "customer_code": order.customer_code,
        "depot_name": order.depot_name,
        "depot_code": order.depot_code,
        "route_code": order.route_code,
        "route_name": order.route_name,
        "pso_name": order.pso_name,
        "pso_code": order.pso_code,
        "order_date": _iso(order.created_at),
        "delivery_date": _iso(order.delivery_date),
        "order_amount": float(total),
        "products": len([i for i in (order.items or []) if getattr(i, "selected", True) is not False]),
        "delivery_status": st.delivery_label(delivery_code),
        "collection_status": st.collection_label(collection_code) if order.delivery_approved_at else None,
        "loading_number": order.loading_number,
        "delivery_person": f"{employee.first_name} {employee.last_name or ''}".strip() if employee else None,
        "vehicle": vehicle.registration_number if vehicle else None,
        "cash_due": float(due) if due is not None else None,
        "collected_amount": float(collected) if order.delivery_approved_at else None,
        "still_owed": float(max(due - collected, 0)) if due is not None and order.collection_approved else None,
        "deposits": deposits,
        "cancel_reason": next((h["detail"] for h in reversed(history) if h["text"] == "Cancelled"), None),
    }
    return {
        "details": details,
        "history": history,
        "event_times": event_times,
        "next_action": _next_action(order, delivery_code, collection_code, details),
    }


def _next_action(order: models.Order, delivery_code: str, collection_code: str, details: dict) -> dict:
    """What has to happen next, who does it, and on which screen."""
    def act(text, who=None, path=None, label=None, done=False, problem=False):
        return {"text": text, "who": who, "path": path, "path_label": label, "done": done, "problem": problem}

    if delivery_code == "CANCELLED":
        reason = details.get("cancel_reason")
        return act(f"This order was cancelled{': ' + reason if reason else ''}. Its stock was released; nothing more to do.", done=True, problem=True)
    if not order.validated:
        if delivery_code == "PENDING_APPROVAL" or (order.validation_status or "").upper() == "PENDING_APPROVAL":
            return act("Validated with an exception (credit limit or high value). A manager must approve it.",
                       "Depot manager", "/orders", "2. Review & Validate")
        if delivery_code == "REJECTED":
            return act("The order was rejected. Change it and validate it again, or cancel it.",
                       "Manager or billing", "/orders", "2. Review & Validate", problem=True)
        if (order.validation_status or "").upper() == "FAILED":
            return act("Validation failed (for example short stock or credit limit). Open it in Review & Validate to see why, fix it and validate again.",
                       "Manager or billing", "/orders", "2. Review & Validate", problem=True)
        return act("Waiting to be validated. Validation checks stock and credit, reserves the stock and gives the memo number.",
                   "Manager or billing", "/orders", "2. Review & Validate")
    if delivery_code == "POSTPONED" and not order.loaded:
        return act("The delivery was postponed. The memo keeps its printed copy; put it on a new loading.",
                   "Transport desk or manager", "/orders/route-wise", "3. Print Memos & Assign")
    if not order.printed:
        return act("Validated. Print the memo and the packing list.",
                   "Transport desk or manager", "/orders/route-wise", "3. Print Memos & Assign")
    if not (order.loaded or order.loading_number):
        return act("Memo printed. Put it on a loading with a delivery person and a van.",
                   "Transport desk or manager", "/orders/route-wise", "3. Print Memos & Assign")
    if not order.delivery_approved_at:
        person = details.get("delivery_person") or "the delivery person"
        if delivery_code in RECORDED_OUTCOMES:
            return act(f"{person} recorded the delivery ({details.get('delivery_status')}). The depot must check and approve it.",
                       "Depot manager", "/orders/assigned", "4. Approve Deliveries")
        return act(f"Out for delivery with {person} on loading {order.loading_number}. Waiting for the delivery in the app.",
                   "Delivery person (app)")
    if not order.collection_approved:
        if (order.collection_source or "").lower() == "mobile":
            return act("The delivery person recorded the cash in the app. Check it and approve the collection.",
                       "Billing or manager", "/orders/collection-approval", "5. Approve Collections")
        return act("Delivery approved. Take the cash for this loading from the delivery person.",
                   "Billing or manager", "/orders/remaining-cash-list", "6. Cash Still Due")
    owed = details.get("still_owed") or 0
    deposits = details.get("deposits") or []
    if (details.get("collected_amount") or 0) > 0 and (not deposits or not all(d["approved"] for d in deposits)):
        if deposits:
            return act("The cash is in a deposit waiting for approval.", "Finance or manager", "/billing/deposits", "Deposits")
        return act("Cash collected. Put it in a bank deposit.", "Billing", "/billing/deposits", "Deposits")
    if owed > 0.004:
        return act(f"Tk {owed:,.2f} is still owed by the shop. It is followed up in Receivables.",
                   "Billing", "/billing/receivables", "Receivables")
    return act("Complete: delivered, cash collected and deposited.", done=True)
