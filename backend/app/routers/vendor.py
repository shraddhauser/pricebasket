"""Vendor routes: own product CRUD with inventory, own order items, status updates, earnings.

Ownership is always part of the query (WHERE vendor_id = current vendor), so another
vendor's product or order item returns 404, never someone else's data.
"""
from decimal import Decimal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_approved_vendor
from app.errors import BadRequest, NotFound
from app.models import Category, Inventory, OrderItem, Product, Vendor
from app.schemas import ProductOut, VendorProductIn, VendorProductUpdate
from app.serializers import product_out

router = APIRouter(prefix="/api/vendor", tags=["vendor"])


def _own_product(db: Session, vendor: Vendor, product_id: int) -> Product:
    product = db.scalar(select(Product).where(Product.id == product_id, Product.vendor_id == vendor.id))
    if product is None:
        raise NotFound("Product not found", "PRODUCT_NOT_FOUND")
    return product


def _check_category(db: Session, category_id: int) -> None:
    if db.get(Category, category_id) is None:
        raise BadRequest("Category does not exist", "INVALID_CATEGORY")


@router.get("/products", response_model=list[ProductOut])
def my_products(vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    rows = db.scalars(select(Product).where(Product.vendor_id == vendor.id).order_by(Product.id)).all()
    return [product_out(p) for p in rows]


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(body: VendorProductIn, vendor: Vendor = Depends(get_approved_vendor),
                   db: Session = Depends(get_db)):
    _check_category(db, body.category_id)
    data = body.model_dump(exclude={"stock", "low_stock_threshold"})
    product = Product(**data, vendor_id=vendor.id)
    product.inventory = Inventory(quantity=body.stock, low_stock_threshold=body.low_stock_threshold)
    db.add(product)
    db.commit()
    db.refresh(product)
    return product_out(product)


@router.put("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: VendorProductUpdate, vendor: Vendor = Depends(get_approved_vendor),
                   db: Session = Depends(get_db)):
    product = _own_product(db, vendor, product_id)
    changes = body.model_dump(exclude_unset=True)
    if "category_id" in changes:
        _check_category(db, changes["category_id"])

    new_price = changes.get("price", product.price)
    new_mrp = changes.get("mrp", product.mrp)
    if new_price is not None and new_mrp is not None and Decimal(new_price) > Decimal(new_mrp):
        raise BadRequest("price cannot be higher than MRP", "PRICE_ABOVE_MRP")

    stock = changes.pop("stock", None)
    threshold = changes.pop("low_stock_threshold", None)
    for field, value in changes.items():
        setattr(product, field, value)
    if product.inventory is None:
        product.inventory = Inventory(quantity=0)
    if stock is not None:
        product.inventory.quantity = stock
    if threshold is not None:
        product.inventory.low_stock_threshold = threshold
    db.commit()
    db.refresh(product)
    return product_out(product)


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, vendor: Vendor = Depends(get_approved_vendor), db: Session = Depends(get_db)):
    """Hard delete if never ordered; otherwise soft delete (is_active=false) to keep order history."""
    product = _own_product(db, vendor, product_id)
    has_orders = db.scalar(select(OrderItem.id).where(OrderItem.product_id == product.id).limit(1))
    if has_orders or product.prices:
        product.is_active = False
    else:
        db.delete(product)
    db.commit()
    return Response(status_code=204)
