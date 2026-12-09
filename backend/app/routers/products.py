from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from app.core.deps import require_role
from app.database import get_db
from app.models import Product
from app.schemas import ProductCreate, ProductUpdate, Product as ProductSchema

router = APIRouter()
WRITE_ROLES = require_role("admin", "manager")

def generate_product_sku(db: Session) -> str:
    """Generate a unique product SKU in format PRD-XXXX"""
    existing_products = db.query(Product).filter(
        Product.sku.like("PRD-%")
    ).all()
    
    if existing_products:
        code_numbers = []
        for product in existing_products:
            if product.sku:
                try:
                    num = int(product.sku.split("-")[1])
                    code_numbers.append(num)
                except (ValueError, IndexError):
                    continue
        
        if code_numbers:
            new_num = max(code_numbers) + 1
        else:
            new_num = 1
    else:
        new_num = 1
    
    sku = f"PRD-{new_num:04d}"
    
    while db.query(Product).filter(Product.sku == sku).first():
        new_num += 1
        sku = f"PRD-{new_num:04d}"
    
    return sku

@router.get("/", response_model=List[ProductSchema])
def get_products(
    skip: int = 0,
    limit: int = 10000,
    include_inactive: bool = False,
    db: Session = Depends(get_db),
):
    query = db.query(Product)
    if not include_inactive:
        query = query.filter(Product.is_active == True)
    products = query.order_by(Product.name.asc(), Product.code.asc()).offset(skip).limit(limit).all()
    return products

@router.get("/{product_id}", response_model=ProductSchema)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@router.post("/", response_model=ProductSchema)
def create_product(product: ProductCreate, db: Session = Depends(get_db), _user=Depends(WRITE_ROLES)):
    # Auto-generate SKU if not provided
    if not product.sku:
        product.sku = generate_product_sku(db)
    
    # Use SKU as code if code not provided
    if not product.code:
        product.code = product.sku
    
    db_product = Product(**product.model_dump())
    db.add(db_product)
    db.commit()
    db.refresh(db_product)
    return db_product

@router.put("/{product_id}", response_model=ProductSchema)
def update_product(product_id: int, product: ProductUpdate, db: Session = Depends(get_db), _user=Depends(WRITE_ROLES)):
    db_product = db.query(Product).filter(Product.id == product_id).first()
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    update_data = product.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_product, field, value)
    
    db.commit()
    db.refresh(db_product)
    return db_product

@router.delete("/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db), _user=Depends(WRITE_ROLES)):
    db_product = db.query(Product).filter(Product.id == product_id).first()
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")

    # A product with stock or order history is deactivated, never deleted (deleting it would
    # cascade away its stock records and orphan old orders).
    from app.models import OrderItem, ProductItemStock, StockLedger

    codes = [c for c in (db_product.code, db_product.sku, getattr(db_product, "old_code", None)) if c]
    has_history = (
        db.query(ProductItemStock.id).filter(ProductItemStock.product_id == product_id).first() is not None
        or db.query(StockLedger.id).filter(StockLedger.product_id == product_id).first() is not None
        or (codes and db.query(OrderItem.id).filter(OrderItem.product_code.in_(codes)).first() is not None)
    )
    if has_history:
        db_product.is_active = False
        db.commit()
        return {"message": "Product has stock or order history, so it was deactivated instead of deleted", "deactivated": True}

    db.delete(db_product)
    db.commit()
    return {"message": "Product deleted successfully"}

