from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from datetime import date, datetime
from decimal import Decimal
from app.services import numbering_service as numbering
from app.database import get_db
from app.models import (
    DepotTransfer, DepotTransferItem, Depot, Product, 
    ProductItemStock, ProductItemStockDetail, Employee,
    DepotTransferStatusEnum
)
from app.core.deps import require_permission
from app.core.depot_scope import apply_depot_transfer_filter, coerce_depot_id_param, hide_transfer, is_admin
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_transfer_filter, coerce_depot_id_param, ensure_depot_id_visible
from app.services.stock_movement_service import StockMovementService
from pydantic import BaseModel
from typing import Optional as Opt

router = APIRouter(prefix="/depot-transfers", tags=["Depot Transfers"])


# Schemas
class DepotTransferItemCreate(BaseModel):
    product_id: int
    batch_number: Optional[str] = None
    expiry_date: Optional[date] = None
    quantity: Decimal
    unit_price: Decimal = Decimal("0")


class DepotTransferCreate(BaseModel):
    transfer_number: Optional[str] = None
    transfer_date: date
    from_depot_id: int
    to_depot_id: int
    vehicle_id: Optional[int] = None
    driver_name: Optional[str] = None
    transfer_note: Optional[str] = None
    remarks: Optional[str] = None
    items: List[DepotTransferItemCreate]


class DepotTransferResponse(BaseModel):
    id: int
    transfer_number: str
    transfer_date: date
    from_depot_id: int
    from_depot_name: Optional[str] = None
    to_depot_id: int
    to_depot_name: Optional[str] = None
    vehicle_id: Optional[int] = None
    vehicle_registration: Optional[str] = None
    driver_name: Optional[str] = None
    status: str
    transfer_note: Optional[str] = None
    remarks: Optional[str] = None
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    received_by: Optional[int] = None
    received_at: Optional[datetime] = None
    total_items: int
    total_quantity: Decimal
    total_value: Decimal
    created_at: datetime
    
    class Config:
        from_attributes = True


class DepotTransferItemResponse(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    product_code: Optional[str] = None
    batch_number: Optional[str] = None
    expiry_date: Optional[date] = None
    quantity: Decimal
    unit_price: Decimal
    
    class Config:
        from_attributes = True


class DepotTransferDetailResponse(DepotTransferResponse):
    items: List[DepotTransferItemResponse]


def generate_transfer_number(db: Session) -> str:
    """Next transfer number DT-YYYYMMDD-NNNN (collision-free)."""
    return numbering.next_transfer_number(db)


@router.post("/", response_model=DepotTransferDetailResponse, status_code=status.HTTP_201_CREATED)
def create_depot_transfer(
    transfer: DepotTransferCreate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.write")),
):
    """Create a new depot transfer request"""
    if not is_admin(user) and (
        not user.depot_id or user.depot_id not in (transfer.from_depot_id, transfer.to_depot_id)
    ):
        raise HTTPException(status_code=403, detail="Access denied for this depot")
    # Validate depots
    from_depot = db.query(Depot).filter(Depot.id == transfer.from_depot_id).first()
    if not from_depot:
        raise HTTPException(status_code=404, detail="Source depot not found")
    
    to_depot = db.query(Depot).filter(Depot.id == transfer.to_depot_id).first()
    if not to_depot:
        raise HTTPException(status_code=404, detail="Destination depot not found")
    
    if transfer.from_depot_id == transfer.to_depot_id:
        raise HTTPException(status_code=400, detail="Source and destination depots cannot be the same")
    
    # Generate transfer number if not provided
    transfer_number = transfer.transfer_number or generate_transfer_number(db)
    
    # Check if transfer number already exists
    existing = db.query(DepotTransfer).filter(DepotTransfer.transfer_number == transfer_number).first()
    if existing:
        raise HTTPException(status_code=400, detail="Transfer number already exists")
    
    # Validate items
    if not transfer.items:
        raise HTTPException(status_code=400, detail="At least one item is required")
    
    # Check stock availability for each item
    for item in transfer.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        
        # Check stock in source depot
        stock = db.query(ProductItemStock).filter(
            ProductItemStock.product_id == item.product_id,
            ProductItemStock.depot_id == transfer.from_depot_id
        ).first()
        
        if not stock or stock.stock_qty < item.quantity:
            raise HTTPException(
                status_code=400, 
                detail=f"Insufficient stock for product {product.name or product.code}. Available: {stock.stock_qty if stock else 0}, Required: {item.quantity}"
            )
    
    # Create transfer - set status to PENDING so it's ready for approval
    db_transfer = DepotTransfer(
        transfer_number=transfer_number,
        transfer_date=transfer.transfer_date,
        from_depot_id=transfer.from_depot_id,
        to_depot_id=transfer.to_depot_id,
        vehicle_id=transfer.vehicle_id,
        driver_name=transfer.driver_name,
        transfer_note=transfer.transfer_note,
        remarks=transfer.remarks,
        status=DepotTransferStatusEnum.PENDING
    )
    db.add(db_transfer)
    db.flush()
    
    # Create transfer items
    total_quantity = Decimal("0")
    total_value = Decimal("0")
    for item in transfer.items:
        db_item = DepotTransferItem(
            transfer_id=db_transfer.id,
            product_id=item.product_id,
            batch_number=item.batch_number,
            expiry_date=item.expiry_date,
            quantity=item.quantity,
            unit_price=item.unit_price
        )
        db.add(db_item)
        total_quantity += item.quantity
        total_value += item.quantity * item.unit_price
    
    db.commit()
    
    # Reload transfer with items relationship
    db.refresh(db_transfer)
    # Query again to ensure items are loaded
    db_transfer = db.query(DepotTransfer).filter(DepotTransfer.id == db_transfer.id).first()
    
    # Build detailed response with items
    return build_transfer_detail_response(db_transfer, db)


@router.get("/", response_model=List[DepotTransferResponse])
def get_depot_transfers(
    status_filter: Optional[str] = Query(None, alias="status_filter"),
    from_depot_id: Optional[int] = Query(None, alias="from_depot_id"),
    to_depot_id: Optional[int] = Query(None, alias="to_depot_id"),
    skip: int = 0,
    limit: int = 10000,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.read")),
):
    """Get list of depot transfers"""
    query = db.query(DepotTransfer)
    query = apply_depot_transfer_filter(query, user, DepotTransfer)
    
    if status_filter:
        query = query.filter(DepotTransfer.status == status_filter)
    
    effective_from = coerce_depot_id_param(user, from_depot_id)
    effective_to = coerce_depot_id_param(user, to_depot_id)
    if effective_from:
        query = query.filter(DepotTransfer.from_depot_id == effective_from)
    
    if effective_to:
        query = query.filter(DepotTransfer.to_depot_id == effective_to)
    
    transfers = query.order_by(DepotTransfer.created_at.desc()).offset(skip).limit(limit).all()
    
    return [build_transfer_response(transfer, db) for transfer in transfers]


@router.get("/{transfer_id}", response_model=DepotTransferDetailResponse)
def get_depot_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.read")),
):
    """Get depot transfer details"""
    transfer = apply_depot_transfer_filter(
        db.query(DepotTransfer), user, DepotTransfer
    ).filter(DepotTransfer.id == transfer_id).first()
    if not transfer:
        raise HTTPException(status_code=404, detail="Depot transfer not found")
    hide_transfer(user, transfer.from_depot_id, transfer.to_depot_id)
    
    return build_transfer_detail_response(transfer, db)


class ApproveRequest(BaseModel):
    # Ignored: the approver is always the logged-in user. Kept so older clients still validate.
    approved_by: Optional[int] = None


@router.post("/{transfer_id}/approve", response_model=DepotTransferDetailResponse)
def approve_depot_transfer(
    transfer_id: int,
    request: Optional[ApproveRequest] = None,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_auth),
):
    """Approve depot transfer - stock leaves the source depot (batch-wise, through the stock ledger)."""
    transfer = db.query(DepotTransfer).filter(DepotTransfer.id == transfer_id).with_for_update().first()
    if not transfer:
        raise HTTPException(status_code=404, detail="Depot transfer not found")
    hide_transfer(current_user, transfer.from_depot_id, transfer.to_depot_id)

    status_value = transfer.status.value if hasattr(transfer.status, 'value') else str(transfer.status)
    if status_value != "Pending":
        raise HTTPException(status_code=400, detail=f"Cannot approve transfer with status: {status_value}. Only Pending transfers can be approved.")

    missing_batch = [str(item.product_id) for item in transfer.items if not (item.batch_number or "").strip()]
    if missing_batch:
        raise HTTPException(
            status_code=400,
            detail="Every transfer line needs a batch number (products: " + ", ".join(missing_batch) + ")",
        )

    for item in transfer.items:
        StockMovementService.transfer_out(
            db,
            product_id=item.product_id,
            depot_id=transfer.from_depot_id,
            batch_no=item.batch_number,
            quantity=item.quantity,
        )

    # Update transfer status - set to IN_TRANSIT after approval (ready for receive)
    transfer.status = DepotTransferStatusEnum.IN_TRANSIT
    transfer.approved_by = current_user.id
    transfer.approved_at = datetime.utcnow()
    
    db.commit()
    db.refresh(transfer)
    
    return build_transfer_detail_response(transfer, db)


class ReceiveRequest(BaseModel):
    # Ignored: the receiver is always the logged-in user. Kept so older clients still validate.
    received_by: Optional[int] = None


@router.post("/{transfer_id}/receive", response_model=DepotTransferDetailResponse)
def receive_depot_transfer(
    transfer_id: int,
    request: Optional[ReceiveRequest] = None,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_auth),
):
    """Receive depot transfer - stock arrives at the destination depot (batch-wise, through the stock ledger)."""
    transfer = db.query(DepotTransfer).filter(DepotTransfer.id == transfer_id).with_for_update().first()
    if transfer:
        hide_transfer(current_user, transfer.from_depot_id, transfer.to_depot_id)
    if not transfer:
        raise HTTPException(status_code=404, detail="Depot transfer not found")
    ensure_depot_id_visible(current_user, transfer.to_depot_id, "Depot transfer not found")

    status_value = transfer.status.value if hasattr(transfer.status, 'value') else str(transfer.status)
    if status_value != "In Transit":
        raise HTTPException(status_code=400, detail=f"Cannot receive transfer with status: {status_value}. Only In Transit transfers can be received.")

    for item in transfer.items:
        StockMovementService.transfer_in(
            db,
            product_id=item.product_id,
            depot_id=transfer.to_depot_id,
            batch_no=item.batch_number,
            quantity=item.quantity,
            expiry_date=item.expiry_date,
        )

    # Update transfer status
    transfer.status = DepotTransferStatusEnum.RECEIVED
    transfer.received_by = current_user.id
    transfer.received_at = datetime.utcnow()
    
    db.commit()
    db.refresh(transfer)
    
    return build_transfer_detail_response(transfer, db)


def build_transfer_response(transfer: DepotTransfer, db: Session) -> DepotTransferResponse:
    """Build transfer response with aggregated data"""
    from_depot = db.query(Depot).filter(Depot.id == transfer.from_depot_id).first()
    to_depot = db.query(Depot).filter(Depot.id == transfer.to_depot_id).first()
    
    # Calculate totals
    total_items = len(transfer.items)
    total_quantity = sum(item.quantity for item in transfer.items)
    total_value = sum(item.quantity * item.unit_price for item in transfer.items)
    
    vehicle_registration = None
    if transfer.vehicle_id:
        from app.models import Vehicle
        vehicle = db.query(Vehicle).filter(Vehicle.id == transfer.vehicle_id).first()
        if vehicle:
            vehicle_registration = vehicle.registration_number
    
    return DepotTransferResponse(
        id=transfer.id,
        transfer_number=transfer.transfer_number,
        transfer_date=transfer.transfer_date,
        from_depot_id=transfer.from_depot_id,
        from_depot_name=from_depot.name if from_depot else None,
        to_depot_id=transfer.to_depot_id,
        to_depot_name=to_depot.name if to_depot else None,
        vehicle_id=transfer.vehicle_id,
        vehicle_registration=vehicle_registration,
        driver_name=transfer.driver_name,
        status=transfer.status.value if hasattr(transfer.status, 'value') else str(transfer.status),
        transfer_note=transfer.transfer_note,
        remarks=transfer.remarks,
        approved_by=transfer.approved_by,
        approved_at=transfer.approved_at,
        received_by=transfer.received_by,
        received_at=transfer.received_at,
        total_items=total_items,
        total_quantity=total_quantity,
        total_value=total_value,
        created_at=transfer.created_at
    )


def build_transfer_detail_response(transfer: DepotTransfer, db: Session) -> DepotTransferDetailResponse:
    """Build detailed transfer response with items"""
    base_response = build_transfer_response(transfer, db)
    
    items = []
    for item in transfer.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        items.append(DepotTransferItemResponse(
            id=item.id,
            product_id=item.product_id,
            product_name=product.name if product else None,
            product_code=product.code if product else None,
            batch_number=item.batch_number,
            expiry_date=item.expiry_date,
            quantity=item.quantity,
            unit_price=item.unit_price
        ))
    
    return DepotTransferDetailResponse(
        **base_response.model_dump(),
        items=items
    )

