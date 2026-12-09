"""Order status model: delivery axis + collection axis (docs/STATUS_MODEL.md).

Every write of ``orders.delivery_status`` / ``orders.collection_status`` goes through this module.
The database stores canonical codes. Responses for the existing web screens use the display
labels (``delivery_label`` / ``collection_label``), which are the strings those screens already show.
"""
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Employee, Order
from app.models_platform import OrderStatusHistory
from app.services.audit_service import AuditService


# --------------------------------------------------------------------------- delivery axis
class Delivery:
    ORDER_CREATED = "ORDER_CREATED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    VALIDATED = "VALIDATED"
    REJECTED = "REJECTED"
    MEMO_PRINTED = "MEMO_PRINTED"
    ASSIGNED = "ASSIGNED"
    IN_DELIVERY = "IN_DELIVERY"
    DELIVERY_IN_PROGRESS = "DELIVERY_IN_PROGRESS"
    DELIVERED = "DELIVERED"
    PARTIALLY_DELIVERED = "PARTIALLY_DELIVERED"
    POSTPONED = "POSTPONED"
    NOT_DELIVERED = "NOT_DELIVERED"
    CANCELLED = "CANCELLED"


DELIVERY_LABELS: dict[str, str] = {
    Delivery.ORDER_CREATED: "Order Created",
    Delivery.PENDING_APPROVAL: "Pending Approval",
    Delivery.VALIDATED: "Validated",
    Delivery.REJECTED: "Rejected",
    Delivery.MEMO_PRINTED: "Memo Printed",
    Delivery.ASSIGNED: "Assigned",
    Delivery.IN_DELIVERY: "Out for Delivery",
    Delivery.DELIVERY_IN_PROGRESS: "At Customer",
    Delivery.DELIVERED: "Fully Delivered",
    Delivery.PARTIALLY_DELIVERED: "Partial Delivered",
    Delivery.POSTPONED: "Postponed",
    Delivery.NOT_DELIVERED: "Not Delivered",
    Delivery.CANCELLED: "Cancelled",
}
DELIVERY_CODES = tuple(DELIVERY_LABELS.keys())

# Delivery outcomes a depot can approve (stock posts at approval, see delivery_approved_at).
FINAL_DELIVERY_OUTCOMES = frozenset({
    Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED, Delivery.POSTPONED, Delivery.NOT_DELIVERED,
})

# (from, event) -> to. Anything not listed is rejected.
DELIVERY_TRANSITIONS: dict[tuple[str, str], str] = {
    (Delivery.ORDER_CREATED, "VALIDATE"): Delivery.VALIDATED,
    (Delivery.ORDER_CREATED, "VALIDATE_WITH_EXCEPTION"): Delivery.PENDING_APPROVAL,
    (Delivery.ORDER_CREATED, "REJECT"): Delivery.REJECTED,
    (Delivery.REJECTED, "VALIDATE"): Delivery.VALIDATED,          # fixed and re-validated
    (Delivery.REJECTED, "VALIDATE_WITH_EXCEPTION"): Delivery.PENDING_APPROVAL,
    (Delivery.PENDING_APPROVAL, "APPROVE_EXCEPTION"): Delivery.VALIDATED,
    (Delivery.PENDING_APPROVAL, "REJECT"): Delivery.REJECTED,
    (Delivery.PENDING_APPROVAL, "VALIDATE"): Delivery.VALIDATED,  # stock arrived; re-validated cleanly
    (Delivery.PENDING_APPROVAL, "VALIDATE_WITH_EXCEPTION"): Delivery.PENDING_APPROVAL,
    (Delivery.VALIDATED, "VALIDATE"): Delivery.VALIDATED,          # re-run (reservations are re-made, not doubled)
    (Delivery.VALIDATED, "VALIDATE_WITH_EXCEPTION"): Delivery.PENDING_APPROVAL,
    (Delivery.VALIDATED, "REJECT"): Delivery.REJECTED,
    # A validation run that fails (short stock, missing master data) leaves no reservations,
    # so the order goes back to "created" until it is fixed and validated again.
    (Delivery.ORDER_CREATED, "VALIDATION_FAILED"): Delivery.ORDER_CREATED,
    (Delivery.VALIDATED, "VALIDATION_FAILED"): Delivery.ORDER_CREATED,
    (Delivery.PENDING_APPROVAL, "VALIDATION_FAILED"): Delivery.ORDER_CREATED,
    (Delivery.REJECTED, "VALIDATION_FAILED"): Delivery.REJECTED,
    # Editing items of a validated order drops its reservations; it must be validated again.
    (Delivery.VALIDATED, "EDIT"): Delivery.ORDER_CREATED,
    (Delivery.PENDING_APPROVAL, "EDIT"): Delivery.ORDER_CREATED,
    (Delivery.VALIDATED, "PRINT_MEMO"): Delivery.MEMO_PRINTED,
    (Delivery.MEMO_PRINTED, "PRINT_MEMO"): Delivery.MEMO_PRINTED,  # reprint
    (Delivery.MEMO_PRINTED, "ASSIGN"): Delivery.ASSIGNED,
    (Delivery.ASSIGNED, "ACCEPT_ASSIGNMENT"): Delivery.IN_DELIVERY,
    (Delivery.ASSIGNED, "DISPATCH"): Delivery.IN_DELIVERY,
    (Delivery.IN_DELIVERY, "ACCEPT_ASSIGNMENT"): Delivery.IN_DELIVERY,
    (Delivery.IN_DELIVERY, "CHECK_IN"): Delivery.DELIVERY_IN_PROGRESS,
    (Delivery.POSTPONED, "ASSIGN"): Delivery.ASSIGNED,             # re-attempt on a new loading
}
for _from in (Delivery.ASSIGNED, Delivery.IN_DELIVERY, Delivery.DELIVERY_IN_PROGRESS):
    # The depot may record the outcome directly from the van's return sheet (web), so
    # outcomes are allowed from ASSIGNED as well as from the mobile states.
    DELIVERY_TRANSITIONS[(_from, "DELIVER_FULL")] = Delivery.DELIVERED
    DELIVERY_TRANSITIONS[(_from, "DELIVER_PARTIAL")] = Delivery.PARTIALLY_DELIVERED
    DELIVERY_TRANSITIONS[(_from, "POSTPONE")] = Delivery.POSTPONED
    DELIVERY_TRANSITIONS[(_from, "REFUSE")] = Delivery.NOT_DELIVERED
# Until the depot approves the delivery, the recorded outcome can be corrected.
for _from in FINAL_DELIVERY_OUTCOMES:
    DELIVERY_TRANSITIONS[(_from, "DELIVER_FULL")] = Delivery.DELIVERED
    DELIVERY_TRANSITIONS[(_from, "DELIVER_PARTIAL")] = Delivery.PARTIALLY_DELIVERED
    DELIVERY_TRANSITIONS[(_from, "POSTPONE")] = Delivery.POSTPONED
    DELIVERY_TRANSITIONS[(_from, "REFUSE")] = Delivery.NOT_DELIVERED
for _from in (Delivery.ORDER_CREATED, Delivery.PENDING_APPROVAL, Delivery.VALIDATED,
              Delivery.MEMO_PRINTED, Delivery.ASSIGNED, Delivery.REJECTED, Delivery.POSTPONED):
    DELIVERY_TRANSITIONS[(_from, "CANCEL")] = Delivery.CANCELLED

EVENT_PERMISSIONS: dict[str, set[str]] = {
    "VALIDATE": {"orders.validate", "orders.approve_exception"},
    "VALIDATE_WITH_EXCEPTION": {"orders.validate"},
    "VALIDATION_FAILED": {"orders.validate"},
    "EDIT": {"orders.write"},
    "APPROVE_EXCEPTION": {"orders.approve_exception"},
    "REJECT": {"orders.validate"},
    "PRINT_MEMO": {"orders.print"},
    "ASSIGN": {"orders.assign"},
    "DISPATCH": {"orders.assign", "orders.status"},
    "ACCEPT_ASSIGNMENT": {"mobile.access"},
    "CHECK_IN": {"mobile.access", "orders.status"},
    "DELIVER_FULL": {"mobile.access", "orders.status", "delivery.approve"},
    "DELIVER_PARTIAL": {"mobile.access", "orders.status", "delivery.approve"},
    "POSTPONE": {"mobile.access", "orders.status", "delivery.approve"},
    "REFUSE": {"mobile.access", "orders.status", "delivery.approve"},
    "CANCEL": {"orders.status"},
}

# Older values found in existing rows, mapped to the canonical model.
_LEGACY_DELIVERY: dict[str, str] = {
    "PICKING_IN_PROGRESS": Delivery.VALIDATED,
    "PACKING_IN_PROGRESS": Delivery.VALIDATED,
    "PLANNED_FOR_DELIVERY": Delivery.ASSIGNED,
    "READY_TO_DISPATCH": Delivery.ASSIGNED,
    "Fully Delivered": Delivery.DELIVERED,
    "Partial Delivered": Delivery.PARTIALLY_DELIVERED,
    "Postponed": Delivery.POSTPONED,
    "Rejected": Delivery.REJECTED,
}


def delivery_code(order: Order) -> str:
    """Canonical delivery code for an order, inferring it from the legacy flags when needed."""
    raw = (getattr(order, "delivery_status", None) or "").strip()
    code = raw if raw in DELIVERY_LABELS else _LEGACY_DELIVERY.get(raw)
    progress = [code] if code else []
    # Legacy rows were advanced only through boolean flags; never report less than they show.
    if getattr(order, "loaded", False) or getattr(order, "loading_number", None):
        progress.append(Delivery.ASSIGNED)
    elif getattr(order, "printed", False):
        progress.append(Delivery.MEMO_PRINTED)
    elif getattr(order, "validated", False):
        progress.append(Delivery.VALIDATED)
    if not progress:
        return Delivery.ORDER_CREATED
    order_rank = {c: i for i, c in enumerate((
        Delivery.ORDER_CREATED, Delivery.PENDING_APPROVAL, Delivery.REJECTED, Delivery.VALIDATED,
        Delivery.MEMO_PRINTED, Delivery.ASSIGNED, Delivery.IN_DELIVERY, Delivery.DELIVERY_IN_PROGRESS,
        Delivery.POSTPONED, Delivery.NOT_DELIVERED, Delivery.PARTIALLY_DELIVERED, Delivery.DELIVERED,
        Delivery.CANCELLED,
    ))}
    return max(progress, key=lambda c: order_rank.get(c, 0))


def delivery_label(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    code = value if value in DELIVERY_LABELS else _LEGACY_DELIVERY.get(value)
    return DELIVERY_LABELS.get(code, value) if code else value


# --------------------------------------------------------------------------- collection axis
class Collection:
    NOT_DUE = "NOT_DUE"
    DUE = "DUE"
    PARTIALLY_COLLECTED = "PARTIALLY_COLLECTED"
    COLLECTED = "COLLECTED"
    POSTPONED = "POSTPONED"
    CREDIT = "CREDIT"
    CANCELLED = "CANCELLED"


COLLECTION_LABELS: dict[str, str] = {
    Collection.NOT_DUE: "Not Due",
    Collection.DUE: "Pending",
    Collection.PARTIALLY_COLLECTED: "Partially Collected",
    Collection.COLLECTED: "Fully Collected",
    Collection.POSTPONED: "Postponed",
    Collection.CREDIT: "Credit",
    Collection.CANCELLED: "Cancelled",
}
COLLECTION_CODES = tuple(COLLECTION_LABELS.keys())
# Statuses that still have money outstanding (awaiting collection approval / follow-up).
OPEN_COLLECTION_CODES = (Collection.DUE, Collection.PARTIALLY_COLLECTED, Collection.POSTPONED, Collection.CREDIT)

_LEGACY_COLLECTION: dict[str, str] = {
    "Pending": Collection.DUE,
    "Partially Collected": Collection.PARTIALLY_COLLECTED,
    "Partial Collection": Collection.PARTIALLY_COLLECTED,
    "Partial": Collection.PARTIALLY_COLLECTED,
    "Fully Collected": Collection.COLLECTED,
    "Full": Collection.COLLECTED,
    "Postponed": Collection.POSTPONED,
    "Credit": Collection.CREDIT,
    "Cancelled": Collection.CANCELLED,
    # values of the retired CollectionStatusEnum
    "NOT_YET_DELIVERED": Collection.NOT_DUE,
    "DELIVERED_NOT_COLLECTED": Collection.DUE,
    "COLLECTION_IN_PROGRESS": Collection.DUE,
    "DUE_COLLECTION": Collection.PARTIALLY_COLLECTED,
}


def collection_code_of(value: Optional[str]) -> Optional[str]:
    """Canonical collection code for a stored or legacy value (None stays None)."""
    if value is None:
        return None
    value = str(value).strip()
    if not value:
        return None
    if value in COLLECTION_LABELS:
        return value
    return _LEGACY_COLLECTION.get(value)


def collection_code(order: Order) -> str:
    code = collection_code_of(getattr(order, "collection_status", None))
    if code:
        return code
    return Collection.DUE if getattr(order, "delivery_approved_at", None) else Collection.NOT_DUE


def collection_label(value: Optional[str]) -> Optional[str]:
    """Display label for the web screens ("Pending", "Fully Collected", ...)."""
    code = collection_code_of(value)
    if code is None:
        return value or None
    return COLLECTION_LABELS[code]


def collection_filter_values(*codes: str) -> list[str]:
    """Stored values matching the given codes, including legacy spellings (for SQL IN filters)."""
    wanted = set(codes)
    values = set(wanted)
    values.update(legacy for legacy, code in _LEGACY_COLLECTION.items() if code in wanted)
    return sorted(values)


def collection_from_amounts(total: "Decimal", collected: "Decimal", *, postponed: bool = False) -> str:  # noqa: F821
    """Collection status implied by money: nothing owed, fully paid, partly paid, or nothing yet."""
    from decimal import Decimal

    total = Decimal(str(total or 0))
    collected = Decimal(str(collected or 0))
    if total <= 0:
        return Collection.CANCELLED
    if collected >= total:
        return Collection.COLLECTED
    if collected > 0:
        return Collection.PARTIALLY_COLLECTED
    return Collection.POSTPONED if postponed else Collection.DUE


def set_collection_status(order: Order, code: str) -> None:
    if code not in COLLECTION_LABELS:
        raise ValueError(f"Unknown collection status: {code}")
    order.collection_status = code


# --------------------------------------------------------------------------- transitions
class StatusTransitionService:
    @staticmethod
    def can_transition(user: Employee, event_code: str) -> bool:
        from app.core.permissions import permissions_for_role

        required = EVENT_PERMISSIONS.get(event_code, {"orders.status"})
        perms = permissions_for_role(user.role or "user")
        return bool(required.intersection(perms))

    @staticmethod
    def next_status(order: Order, event_code: str) -> Optional[str]:
        return DELIVERY_TRANSITIONS.get((delivery_code(order), event_code))

    @staticmethod
    def ensure_allowed(order: Order, event_code: str) -> str:
        """Raise 400 if the event is not allowed from the order's current delivery status."""
        current = delivery_code(order)
        target = DELIVERY_TRANSITIONS.get((current, event_code))
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Order {getattr(order, 'memo_number', None) or getattr(order, 'order_number', None) or order.id} "
                    f"is {DELIVERY_LABELS.get(current, current)}; cannot {event_code.replace('_', ' ').lower()}"
                ),
            )
        return target

    @staticmethod
    def transition(
        db: Session,
        order: Order,
        event_code: str,
        user: Employee,
        *,
        reason: Optional[str] = None,
        remarks: Optional[str] = None,
        source_system: str = "DMS_WEB",
        geo_latitude: Optional[float] = None,
        geo_longitude: Optional[float] = None,
        force: bool = False,
        collection_status: Optional[str] = None,
    ) -> Order:
        """Apply a delivery event (and optionally a new collection status) and record history.

        ``force`` skips only the event-permission check (used by internal flows whose
        endpoint already checked a stronger permission), never the transition table.
        """
        if not force and not StatusTransitionService.can_transition(user, event_code):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Not allowed to perform: {event_code}")

        old_delivery = delivery_code(order)
        old_collection = collection_code(order)
        new_delivery = StatusTransitionService.ensure_allowed(order, event_code)

        if event_code in ("CANCEL", "REJECT"):
            # Stock held for this order goes back to available.
            from app.services.stock_reservation_service import StockReservationService

            StockReservationService.release_for_order(db, order.id, user)
            if event_code == "CANCEL" and not collection_status:
                collection_status = Collection.CANCELLED

        order.delivery_status = new_delivery
        _sync_flags(order, new_delivery)
        if collection_status:
            set_collection_status(order, collection_status)
        new_collection = collection_code(order)

        db.add(OrderStatusHistory(
            order_id=order.id,
            from_delivery_status=old_delivery,
            to_delivery_status=new_delivery,
            from_collection_status=old_collection,
            to_collection_status=new_collection,
            event_code=event_code,
            changed_by=user.id if user else None,
            reason=reason,
            remarks=remarks,
            geo_latitude=geo_latitude,
            geo_longitude=geo_longitude,
            source_system=source_system,
        ))
        AuditService.log_status_change(
            db, "order", str(order.id), old_delivery, new_delivery, user,
            reason=reason, remarks=remarks,
        )
        if new_collection != old_collection:
            AuditService.log_action(
                db, entity_type="order", entity_id=str(order.id), action="COLLECTION_STATUS_CHANGE",
                user=user, old_value={"collection_status": old_collection},
                new_value={"collection_status": new_collection},
            )
        return order

    @staticmethod
    def change_collection(
        db: Session,
        order: Order,
        code: str,
        user: Optional[Employee],
        *,
        reason: Optional[str] = None,
        source_system: str = "DMS_WEB",
    ) -> Order:
        """Change only the collection axis (collection entry, approval, deposit)."""
        old_collection = collection_code(order)
        set_collection_status(order, code)
        if code != old_collection:
            delivery = delivery_code(order)
            db.add(OrderStatusHistory(
                order_id=order.id,
                from_delivery_status=delivery,
                to_delivery_status=delivery,
                from_collection_status=old_collection,
                to_collection_status=code,
                event_code=f"COLLECTION_{code}",
                changed_by=user.id if user else None,
                reason=reason,
                source_system=source_system,
            ))
            AuditService.log_action(
                db, entity_type="order", entity_id=str(order.id), action="COLLECTION_STATUS_CHANGE",
                user=user, old_value={"collection_status": old_collection},
                new_value={"collection_status": code},
            )
        return order

    @staticmethod
    def get_allowed_events(order: Order) -> list[str]:
        current = delivery_code(order)
        return sorted({event for (frm, event) in DELIVERY_TRANSITIONS if frm == current})


def _sync_flags(order: Order, delivery: str) -> None:
    """Keep the legacy boolean columns consistent with the delivery status (they are read by old screens)."""
    if delivery in (Delivery.VALIDATED, Delivery.MEMO_PRINTED, Delivery.ASSIGNED):
        order.validated = True
    if delivery in (Delivery.ORDER_CREATED, Delivery.REJECTED, Delivery.PENDING_APPROVAL, Delivery.CANCELLED):
        order.validated = False
    if delivery == Delivery.MEMO_PRINTED:
        order.printed = True
    if delivery == Delivery.POSTPONED:
        order.postponed = True
    elif delivery in (Delivery.DELIVERED, Delivery.PARTIALLY_DELIVERED, Delivery.ASSIGNED):
        order.postponed = False


# Backwards-compatible helpers (older imports).
def get_order_delivery_status(order: Order) -> str:
    return delivery_code(order)


def get_order_collection_status(order: Order) -> str:
    return collection_code(order)
