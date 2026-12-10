from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_id_filter, assign_depot_for_write, hide_foreign_depot
from app.core.depot_scope import apply_depot_id_filter, ensure_depot_id_visible
from app.models_platform import OrderBatchAllocation
from app.services import numbering_service as numbering
from app.services import receivable_service
from app.services.stock_movement_service import StockMovementService

router = APIRouter()


def generate_receipt_number(db: Session) -> str:
    return numbering.next_receipt_number(db)


def map_item_payload(item: schemas.ProductReceiptItemCreate, receipt: models.ProductReceipt) -> models.ProductReceiptItem:
    return models.ProductReceiptItem(
        receipt=receipt,
        legacy_code=item.legacy_code,
        item_code=item.item_code,
        item_name=item.item_name,
        pack_size=item.pack_size,
        uom=item.uom,
        expiry_date=item.expiry_date,
        batch_number=item.batch_number,
        number_of_ifc=item.number_of_ifc,
        depot_quantity=item.depot_quantity,
        ifc_per_full_mc=item.ifc_per_full_mc,
        number_of_full_mc=item.number_of_full_mc,
        ifc_in_loose_mc=item.ifc_in_loose_mc,
    )


@router.get("", response_model=schemas.ProductReceiptListResponse)
def list_receipts(
    source_type: Optional[models.ReceiptSourceEnum] = Query(None),
    status_filter: Optional[models.ProductReceiptStatus] = Query(None),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
) -> schemas.ProductReceiptListResponse:
    query = db.query(models.ProductReceipt)
    query = apply_depot_id_filter(query, user, models.ProductReceipt.target_depot_id)
    if source_type:
        query = query.filter(models.ProductReceipt.source_type == source_type)
    if status_filter:
        query = query.filter(models.ProductReceipt.status == status_filter)

    receipts = query.order_by(models.ProductReceipt.created_at.desc()).all()
    return schemas.ProductReceiptListResponse(data=receipts, total=len(receipts))


@router.get("/{receipt_id}", response_model=schemas.ProductReceipt)
def get_receipt(
    receipt_id: int,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
) -> schemas.ProductReceipt:
    receipt = db.query(models.ProductReceipt).filter(models.ProductReceipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    hide_foreign_depot(user, receipt.target_depot_id)
    return receipt


@router.post("", response_model=schemas.ProductReceipt, status_code=status.HTTP_201_CREATED)
def create_receipt(
    payload: schemas.ProductReceiptCreate,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
) -> schemas.ProductReceipt:
    if not payload.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Receipt requires at least one item")

    receipt_number = (payload.receipt_number or "").strip() or generate_receipt_number(db)
    if db.query(models.ProductReceipt.id).filter(models.ProductReceipt.receipt_number == receipt_number).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Receipt number {receipt_number} already exists")

    receipt = models.ProductReceipt(
        receipt_number=receipt_number,
        source_type=payload.source_type,
        target_depot_id=assign_depot_for_write(user, payload.target_depot_id),
        to_address=payload.to_address,
        tfa_number=payload.tfa_number,
        iso_number=payload.iso_number,
        shipment_mode=payload.shipment_mode,
        delivery_person=payload.delivery_person,
        vehicle_info=payload.vehicle_info,
        issued_date=payload.issued_date,
        vat_number=payload.vat_number,
        remarks=payload.remarks,
        status=models.ProductReceiptStatus.DRAFT,
    )

    for item_payload in payload.items:
        receipt.items.append(map_item_payload(item_payload, receipt))

    db.add(receipt)
    db.commit()
    db.refresh(receipt)
    return receipt


@router.put("/{receipt_id}", response_model=schemas.ProductReceipt)
def update_receipt(
    receipt_id: int,
    payload: schemas.ProductReceiptUpdate,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
) -> schemas.ProductReceipt:
    receipt = db.query(models.ProductReceipt).filter(models.ProductReceipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    hide_foreign_depot(user, receipt.target_depot_id)
    if receipt.status != models.ProductReceiptStatus.DRAFT:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only draft receipts can be edited")

    changes = payload.model_dump(exclude={"items"}, exclude_unset=True)
    if "target_depot_id" in changes:
        changes["target_depot_id"] = assign_depot_for_write(user, changes.get("target_depot_id"))
    for field, value in changes.items():
        setattr(receipt, field, value)

    if payload.items is not None:
        existing_items = {item.id: item for item in receipt.items}
        keep_ids = set()
        for item_payload in payload.items:
            if item_payload.id and item_payload.id in existing_items:
                item = existing_items[item_payload.id]
                for field, value in item_payload.model_dump(exclude_unset=True).items():
                    setattr(item, field, value)
                keep_ids.add(item.id)
            else:
                new_item = map_item_payload(item_payload, receipt)
                db.add(new_item)
                db.flush()
                keep_ids.add(new_item.id)
        for existing_id, existing_item in list(existing_items.items()):
            if existing_id not in keep_ids:
                receipt.items.remove(existing_item)
                db.delete(existing_item)

    db.commit()
    db.refresh(receipt)
    return receipt


@router.delete("/{receipt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_receipt(
    receipt_id: int,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
) -> None:
    receipt = db.query(models.ProductReceipt).filter(models.ProductReceipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    hide_foreign_depot(user, receipt.target_depot_id)
    if receipt.status != models.ProductReceiptStatus.DRAFT:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only draft receipts can be deleted")
    db.delete(receipt)
    db.commit()


def _resolve_receipt_product(db: Session, item_code: Optional[str]) -> models.Product:
    code = (item_code or "").strip()
    if not code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown product")
    products = (
        db.query(models.Product)
        .filter(
            (models.Product.code == code)
            | (models.Product.new_code == code)
            | (models.Product.old_code == code)
        )
        .order_by(models.Product.id)
        .all()
    )
    if len(products) != 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown product")
    return products[0]


def _receipt_postings(db: Session, receipt: models.ProductReceipt) -> list[tuple]:
    if not receipt.target_depot_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid depot")
    depot = db.query(models.Depot).filter(models.Depot.id == receipt.target_depot_id).first()
    if depot is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid depot")

    postings = []
    for item in receipt.items:
        product = _resolve_receipt_product(db, item.item_code)
        batch = (item.batch_number or "").strip()
        if not batch:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid batch")
        quantity = Decimal(str(item.depot_quantity or 0))
        if quantity <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid quantity")
        postings.append((product.id, depot.id, batch, quantity, item.expiry_date))
    return postings


def _check_market_return(db: Session, receipt: models.ProductReceipt, postings: list[tuple]):
    """A customer return must name the memo it was delivered on and cannot exceed what that memo delivered.

    Goods that came back undelivered on a loading are not received here: they are counted in on the
    Delivery Returns screen (their stock is still held for the order). This blocks returning the same
    goods twice: every approved return against the memo counts.
    Returns (order, quantities returned earlier per (product_id, batch)) for the credit note.
    """
    memo = (receipt.iso_number or "").strip()
    if not memo:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter the memo (invoice) number the goods were delivered on")
    order = (
        db.query(models.Order)
        .filter(models.Order.memo_number == memo)
        .order_by(models.Order.id)
        .with_for_update()
        .first()
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Memo {memo} not found")
    if not order.delivery_approved_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Memo {memo} has no approved delivery; undelivered goods are counted in Stock In → Undelivered Returns",
        )
    depot = db.query(models.Depot).filter(models.Depot.id == receipt.target_depot_id).first()
    if depot is None or depot.code != order.depot_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Return the goods to the depot that delivered memo {memo}")

    delivered: dict = {}
    for alloc in db.query(OrderBatchAllocation).filter(
        OrderBatchAllocation.order_id == order.id, OrderBatchAllocation.allocation_status == "ISSUED",
    ).all():
        key = (alloc.product_id, (alloc.batch_no or "").strip())
        delivered[key] = delivered.get(key, Decimal("0")) + Decimal(str(alloc.allocated_qty or 0))

    returned: dict = {}
    earlier = db.query(models.ProductReceipt).filter(
        models.ProductReceipt.source_type == models.ReceiptSourceEnum.RETURN,
        models.ProductReceipt.status == models.ProductReceiptStatus.APPROVED,
        models.ProductReceipt.iso_number == receipt.iso_number,
        models.ProductReceipt.id != receipt.id,
    ).all()
    for other in earlier:
        for product_id, _depot_id, batch, quantity, _expiry in _receipt_postings(db, other):
            returned[(product_id, batch)] = returned.get((product_id, batch), Decimal("0")) + quantity

    wanted: dict = {}
    for product_id, _depot_id, batch, quantity, _expiry in postings:
        wanted[(product_id, batch)] = wanted.get((product_id, batch), Decimal("0")) + quantity
    for key, quantity in wanted.items():
        allowed = delivered.get(key, Decimal("0")) - returned.get(key, Decimal("0"))
        if quantity > allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Batch {key[1]}: memo {memo} delivered {delivered.get(key, Decimal('0'))}, "
                    f"already returned {returned.get(key, Decimal('0'))}; cannot return {quantity}"
                ),
            )
    return order, returned


@router.post("/{receipt_id}/approve", response_model=schemas.ProductReceiptApprovalResponse)
def approve_receipt(
    receipt_id: int,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
) -> schemas.ProductReceiptApprovalResponse:
    receipt = (
        db.query(models.ProductReceipt)
        .filter(models.ProductReceipt.id == receipt_id)
        .with_for_update()
        .first()
    )
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    hide_foreign_depot(user, receipt.target_depot_id)
    if receipt.status == models.ProductReceiptStatus.APPROVED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Receipt already approved")
    if receipt.status != models.ProductReceiptStatus.DRAFT:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid receipt status")
    if not receipt.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Receipt has no items")

    ensure_depot_id_visible(user, receipt.target_depot_id, "Receipt not found")
    postings = _receipt_postings(db, receipt)
    market_return = None
    if receipt.source_type == models.ReceiptSourceEnum.RETURN:
        market_return = _check_market_return(db, receipt, postings)
    try:
        for product_id, depot_id, batch, quantity, expiry_date in postings:
            StockMovementService.receive(
                db,
                product_id=product_id,
                depot_id=depot_id,
                batch_no=batch,
                quantity=quantity,
                expiry_date=expiry_date,
            )
        if market_return is not None:
            # The customer no longer owes for paid goods they sent back (receivables).
            order, returned_before = market_return
            note = receivable_service.create_return_credit_note(
                db, receipt=receipt, order=order, postings=postings, returned_before=returned_before, user=user,
            )
            if note is not None:
                # Set it against what the customer still owes, oldest memo first.
                receivable_service.apply_credit_notes(db, note.customer_code, user)
        receipt.status = models.ProductReceiptStatus.APPROVED
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Receipt approval failed")

    db.refresh(receipt)
    return schemas.ProductReceiptApprovalResponse(
        id=receipt.id,
        receipt_number=receipt.receipt_number,
        status=receipt.status,
        approved_at=datetime.utcnow(),
    )


@router.get("/{receipt_id}/report", response_model=schemas.ProductReceipt)
def get_receipt_report(
    receipt_id: int,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
) -> schemas.ProductReceipt:
    receipt = db.query(models.ProductReceipt).filter(models.ProductReceipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    hide_foreign_depot(user, receipt.target_depot_id)
    return receipt
