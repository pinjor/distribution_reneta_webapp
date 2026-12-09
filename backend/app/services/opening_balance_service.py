"""Opening balance: the first stock of a batch in a depot (go-live count).

One posting path for both ways of loading opening stock:
- Data Import, kind ``opening_stock`` (app/services/import_service.py)
- the Opening Stock request screens, on approval (app/services/opening_stock.py)

Stock goes in through StockMovementService.receive (same as an approved receipt) and the
batch is marked OPENING. The caller commits.
"""
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.models import Employee, ProductItemStockDetail
from app.services.audit_service import AuditService
from app.services.stock_movement_service import StockMovementService


def post(
    db: Session,
    user: Employee,
    *,
    product_id: int,
    product_code: Optional[str],
    depot_id: int,
    batch_number: str,
    quantity,
    expiry_date: Optional[date],
    manufacturing_date: Optional[date] = None,
    reference: Optional[str] = None,
) -> ProductItemStockDetail:
    detail = StockMovementService.receive(
        db,
        product_id=product_id,
        depot_id=depot_id,
        batch_no=batch_number,
        quantity=quantity,
        expiry_date=expiry_date,
    )
    detail.source_type = "OPENING"
    if manufacturing_date:
        detail.manufacturing_date = manufacturing_date
    AuditService.log_action(
        db, entity_type="stock", entity_id=f"{product_id}:{depot_id}:{batch_number}",
        action="OPENING_BALANCE", user=user, depot_id=depot_id,
        new_value={"product_code": product_code, "batch": batch_number, "quantity": quantity,
                   "expiry_date": expiry_date, "reference": reference},
    )
    return detail
