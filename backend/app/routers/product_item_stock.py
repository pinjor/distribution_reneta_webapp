from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from decimal import Decimal
from app.database import get_db
from app.models import ProductItemStock, ProductItemStockDetail, Product, Depot, Employee
from app.schemas import (
    ProductItemStock as ProductItemStockSchema,
    ProductItemStockCreate,
    ProductItemStockUpdate,
    ProductItemStockDetail as ProductItemStockDetailSchema,
    ProductItemStockDetailCreate
)
from app.core.deps import require_permission
from app.core.depot_scope import apply_depot_id_filter, assign_depot_for_write, coerce_depot_id_param, hide_foreign_depot
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_id_filter, coerce_depot_id_param, ensure_depot_id_visible
from app.services.stock_movement_service import StockMovementService

# Quantities change only through StockMovementService (receipts, adjustments, transfers, delivery).
_QUANTITY_FIELDS = ("gross_stock_receive", "issue", "stock_qty", "adjusted_stock_in_qty", "adjusted_stock_out_qty")

router = APIRouter()

@router.get("/", response_model=List[ProductItemStockSchema])
def get_product_item_stock(
    skip: int = 0,
    limit: int = 10000,
    product_id: Optional[int] = Query(None),
    depot_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.read")),
):
    """Get all product item stock records"""
    query = db.query(ProductItemStock)
    
    if product_id:
        query = query.filter(ProductItemStock.product_id == product_id)
    effective_depot = coerce_depot_id_param(user, depot_id)
    if effective_depot:
        query = query.filter(ProductItemStock.depot_id == effective_depot)
    else:
        query = apply_depot_id_filter(query, user, ProductItemStock.depot_id)
    
    stock_records = query.offset(skip).limit(limit).all()
    return stock_records

@router.get("/{stock_id}", response_model=ProductItemStockSchema)
def get_product_item_stock_by_id(
    stock_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.read")),
):
    """Get a specific product item stock record with details"""
    stock = db.query(ProductItemStock).filter(ProductItemStock.id == stock_id).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Product item stock not found")
    hide_foreign_depot(user, stock.depot_id)
    return stock

@router.post("/", response_model=ProductItemStockSchema)
def create_product_item_stock(
    stock_data: ProductItemStockCreate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.write")),
):
    """Create a new product item stock record"""
    stock_data = stock_data.model_copy(update={
        "depot_id": assign_depot_for_write(user, stock_data.depot_id),
    })
    # Verify product exists
    product = db.query(Product).filter(Product.id == stock_data.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Check if stock record already exists for this product and depot
    existing = db.query(ProductItemStock).filter(
        ProductItemStock.product_id == stock_data.product_id,
        ProductItemStock.depot_id == stock_data.depot_id
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Stock record already exists for this product and depot")
    
    if stock_data.depot_id is None:
        raise HTTPException(status_code=400, detail="Depot is required")
    data = stock_data.dict()
    for field in _QUANTITY_FIELDS:
        data[field] = Decimal("0")  # stock is added by receiving batches, never typed in
    stock = ProductItemStock(**data)
    db.add(stock)
    db.commit()
    db.refresh(stock)
    return stock

@router.put("/{stock_id}", response_model=ProductItemStockSchema)
def update_product_item_stock(
    stock_id: int,
    stock_data: ProductItemStockUpdate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.write")),
):
    """Update a product item stock record"""
    stock = db.query(ProductItemStock).filter(ProductItemStock.id == stock_id).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Product item stock not found")
    hide_foreign_depot(user, stock.depot_id)
    changes = stock_data.model_dump(exclude_unset=True)
    if "depot_id" in changes:
        changes["depot_id"] = assign_depot_for_write(user, changes.get("depot_id"))
        stock_data = stock_data.model_copy(update={"depot_id": changes["depot_id"]})
    
    data = stock_data.dict()
    changed = [f for f in _QUANTITY_FIELDS if Decimal(str(data.get(f) or 0)) != Decimal(str(getattr(stock, f) or 0))]
    if changed:
        raise HTTPException(
            status_code=400,
            detail="Stock quantities can only change through receipts, adjustments or transfers",
        )
    if data.get("product_id") != stock.product_id or data.get("depot_id") != stock.depot_id:
        raise HTTPException(status_code=400, detail="Product and depot of a stock record cannot change")
    stock.product_code = data["product_code"]
    stock.sku_code = data["sku_code"]
    
    db.commit()
    db.refresh(stock)
    return stock

@router.get("/{stock_id}/details", response_model=List[ProductItemStockDetailSchema])
def get_stock_details(
    stock_id: int,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.read")),
):
    """Get all batch details for a product item stock"""
    stock = db.query(ProductItemStock).filter(ProductItemStock.id == stock_id).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Product item stock not found")
    hide_foreign_depot(user, stock.depot_id)
    
    return stock.details

@router.post("/{stock_id}/details", response_model=ProductItemStockDetailSchema)
def create_stock_detail(
    stock_id: int,
    detail_data: ProductItemStockDetailCreate,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.write")),
):
    """Create a new batch detail for product item stock"""
    stock = db.query(ProductItemStock).filter(ProductItemStock.id == stock_id).first()
    if stock:
        hide_foreign_depot(user, stock.depot_id)
    if not stock:
        raise HTTPException(status_code=404, detail="Product item stock not found")
    
    # Validate batch number is numeric
    batch_no_clean = (detail_data.batch_no or "").strip()
    if not batch_no_clean:
        raise HTTPException(status_code=400, detail="Batch number is required")
    
    if not batch_no_clean.isdigit():
        raise HTTPException(
            status_code=400, 
            detail=f"Batch number '{batch_no_clean}' must be numeric only (digits only)"
        )
    
    # Validate quantity is positive
    if detail_data.quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than zero")
    
    # Check if batch already exists
    existing = db.query(ProductItemStockDetail).filter(
        ProductItemStockDetail.item_code == stock_id,
        ProductItemStockDetail.batch_no == batch_no_clean
    ).first()
    
    if existing:
        raise HTTPException(status_code=400, detail="Batch already exists for this stock record")
    
    if stock.depot_id is None:
        raise HTTPException(status_code=400, detail="Stock record has no depot")
    # Opening/received stock goes through the movement service (batch, header and ledger together).
    detail = StockMovementService.receive(
        db,
        product_id=stock.product_id,
        depot_id=stock.depot_id,
        batch_no=batch_no_clean,
        quantity=detail_data.quantity,
        expiry_date=detail_data.expiry_date,
    )
    if detail_data.manufacturing_date:
        detail.manufacturing_date = detail_data.manufacturing_date

    db.commit()
    db.refresh(detail)
    return detail

@router.get("/product/{product_id}/summary", response_model=dict)
def get_product_stock_summary(
    product_id: int,
    depot_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_permission("inventory.read")),
):
    """Get stock summary for a product across all depots or specific depot"""
    query = db.query(ProductItemStock).filter(ProductItemStock.product_id == product_id)
    effective_depot = coerce_depot_id_param(user, depot_id)
    if effective_depot:
        query = query.filter(ProductItemStock.depot_id == effective_depot)
    else:
        query = apply_depot_id_filter(query, user, ProductItemStock.depot_id)
    
    stock_records = query.all()
    
    total_stock = sum(float(record.stock_qty) for record in stock_records)
    total_receive = sum(float(record.gross_stock_receive) for record in stock_records)
    total_issue = sum(float(record.issue) for record in stock_records)
    total_adjusted_in = sum(float(record.adjusted_stock_in_qty) for record in stock_records)
    total_adjusted_out = sum(float(record.adjusted_stock_out_qty) for record in stock_records)
    
    # Count batches
    total_batches = 0
    for record in stock_records:
        total_batches += len(record.details)
    
    return {
        "product_id": product_id,
        "depot_id": depot_id,
        "total_stock_qty": total_stock,
        "total_gross_receive": total_receive,
        "total_issue": total_issue,
        "total_adjusted_in": total_adjusted_in,
        "total_adjusted_out": total_adjusted_out,
        "total_batches": total_batches,
        "depot_count": len(set(record.depot_id for record in stock_records if record.depot_id))
    }

