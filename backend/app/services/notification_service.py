"""Header notifications: what the signed-in user should act on, from live data.

Each entry is shown only to roles that can act on it (permission codes from
app/core/permissions.py) and is limited to the user's depot (administrators see all depots).
Entries with nothing pending are left out.
"""
from datetime import timedelta
from typing import Callable, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.business_date import business_today
from app.core.depot_scope import apply_depot_code_filter, is_admin
from app.core.permissions import permissions_for_role
from app.models import (
    CollectionDeposit, DepotTransfer, DepotTransferStatusEnum, Employee, ExportDelivery, Order, ProductItemStock,
    ProductItemStockDetail, ProductReceipt, ProductReceiptStatus, SampleGiftDelivery, StockAdjustment,
)
from app.models_platform import ReconciliationRun, ReconciliationStatusEnum, ReturnVerification

EXPIRY_ALERT_DAYS = 7
# Same filter as the Approval for Collection list (app/routers/orders.py)
COLLECTION_APPROVAL_SOURCE = "Mobile App"


def _depot(user: Employee) -> Optional[int]:
    return None if is_admin(user) else (user.depot_id or -1)


def _entry(key: str, kind: str, title: str, count: int, description: str, path: str) -> dict:
    return {"id": key, "type": kind, "title": title, "count": count, "description": description, "path": path}


def build(db: Session, user: Employee) -> list[dict]:
    perms = set(permissions_for_role(user.role or "user"))
    depot_id = _depot(user)
    out: list[dict] = []

    def add(perm: Optional[str], counter: Callable[[], int], key: str, kind: str, title: str, text: str, path: str):
        if perm and perm not in perms:
            return
        count = int(counter() or 0)
        if count:
            out.append(_entry(key, kind, title, count, text.format(n=count), path))

    def by_depot(query, column):
        return query.filter(column == depot_id) if depot_id is not None else query

    today = business_today()

    def expiring() -> int:
        query = (
            db.query(func.count(ProductItemStockDetail.id))
            .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
            .filter(
                ProductItemStockDetail.quantity > 0,
                ProductItemStockDetail.expiry_date.isnot(None),
                ProductItemStockDetail.expiry_date <= today + timedelta(days=EXPIRY_ALERT_DAYS),
            )
        )
        return by_depot(query, ProductItemStock.depot_id).scalar()

    add("inventory.read", expiring, "expiry", "expiry", "Expiry alert",
        f"{{n}} batch(es) with stock expired or expiring within {EXPIRY_ALERT_DAYS} days", "/warehouse/maintenance")

    # ---- stock approvals
    add("inventory.approve",
        lambda: by_depot(db.query(func.count(ProductReceipt.id)).filter(ProductReceipt.status == ProductReceiptStatus.DRAFT),
                         ProductReceipt.target_depot_id).scalar(),
        "receipts", "approval", "Receipts to approve", "{n} saved receipt(s) waiting for approval", "/receive/list")
    add("inventory.approve",
        lambda: by_depot(db.query(func.count(StockAdjustment.id)).filter(func.lower(StockAdjustment.status) == "pending"),
                         StockAdjustment.depot_id).scalar(),
        "adjustments", "approval", "Adjustments to approve", "{n} stock adjustment(s) pending", "/warehouse/adjustment/request")
    add("inventory.approve",
        lambda: by_depot(db.query(func.count(DepotTransfer.id)).filter(DepotTransfer.status == DepotTransferStatusEnum.PENDING),
                         DepotTransfer.from_depot_id).scalar(),
        "transfers", "approval", "Transfers to approve", "{n} depot transfer(s) pending", "/receive/depot")
    add("inventory.approve",
        lambda: by_depot(db.query(func.count(ReturnVerification.id)).filter(ReturnVerification.status == "REQUESTED"),
                         ReturnVerification.depot_id).scalar(),
        "returns", "stock", "Returns to count", "{n} returned line(s) waiting for the depot count", "/receive/delivery-returns")
    add("inventory.approve",
        lambda: by_depot(db.query(func.count(SampleGiftDelivery.id)).filter(SampleGiftDelivery.status == "Submitted"),
                         SampleGiftDelivery.depot_id).scalar(),
        "sample-gift", "approval", "Sample/Gift to approve", "{n} sample/gift document(s) submitted", "/delivery/sample-gift")
    add("inventory.approve",
        lambda: by_depot(db.query(func.count(ExportDelivery.id)).filter(ExportDelivery.status == "Submitted"),
                         ExportDelivery.depot_id).scalar(),
        "export", "approval", "Exports to approve", "{n} export document(s) submitted", "/delivery/export")
    if is_admin(user):
        add(None, lambda: _opening_pending(db), "opening-stock", "approval", "Opening stock to approve",
            "{n} opening stock request(s) pending", "/receive/opening-stock")

    # ---- delivery and money
    def orders():
        return apply_depot_code_filter(db.query(func.count(Order.id)), user, Order.depot_code, db)

    add("delivery.approve",
        lambda: orders().filter(
            Order.field_outcome.isnot(None), Order.delivery_approved_at.is_(None),
            or_(Order.delivery_rejected.is_(None), Order.delivery_rejected == False),  # noqa: E712
        ).scalar(),
        "deliveries", "approval", "Deliveries to approve", "{n} memo(s) reported by the delivery app", "/orders/assigned")

    from app.routers.orders import APP_COLLECTION_APPROVAL_CODES

    add("billing.approve",
        lambda: orders().filter(
            Order.collection_status.in_(APP_COLLECTION_APPROVAL_CODES),
            Order.collection_source == COLLECTION_APPROVAL_SOURCE,
            Order.collection_approved == False,  # noqa: E712
        ).scalar(),
        "collections", "approval", "Collections to approve", "{n} memo(s) waiting for collection approval",
        "/orders/collection-approval")

    def deposits() -> int:
        query = db.query(func.count(CollectionDeposit.id)).filter(
            CollectionDeposit.approved == False, CollectionDeposit.rejected == False  # noqa: E712
        )
        if depot_id is not None:
            query = query.join(Employee, Employee.id == CollectionDeposit.collection_person_id).filter(
                Employee.depot_id == depot_id
            )
        return query.scalar()

    add("billing.approve", deposits, "deposits", "approval", "Deposits to approve",
        "{n} deposit(s) waiting for approval", "/billing/deposits")
    add("reconciliation.write",
        lambda: by_depot(db.query(func.count(ReconciliationRun.id)).filter(
            ReconciliationRun.status == ReconciliationStatusEnum.PENDING_VERIFICATION), ReconciliationRun.depot_id).scalar(),
        "reconciliation-verify", "approval", "Reconciliations to verify", "{n} reconciliation(s) to verify",
        "/distribution/reconciliation")
    add("reconciliation.approve",
        lambda: by_depot(db.query(func.count(ReconciliationRun.id)).filter(
            ReconciliationRun.status == ReconciliationStatusEnum.PENDING_APPROVAL), ReconciliationRun.depot_id).scalar(),
        "reconciliation-approve", "approval", "Reconciliations to approve", "{n} reconciliation(s) to approve",
        "/distribution/reconciliation")
    return out


def _opening_pending(db: Session) -> int:
    from app.services.opening_stock import tables_ready
    from app.models_opening_stock import OpeningStockRequest

    if not tables_ready(db):
        return 0
    return db.query(func.count(OpeningStockRequest.id)).filter(OpeningStockRequest.status == "Pending Approval").scalar()
