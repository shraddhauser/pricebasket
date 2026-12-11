"""Public marketplace routes: product listing (search, filter, sort, pagination), detail, categories."""

import math
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import NotFound
from app.models import Category, Product, Vendor, VendorStatus
from app.schemas import CategoryOut, ProductDetailOut, ProductPage
from app.serializers import product_out
from app.services.pricing import external_prices_for

router = APIRouter(prefix="/api", tags=["products"])

SORTS = {
    "price_asc": Product.price.asc(),
    "price_desc": Product.price.desc(),
    "newest": Product.created_at.desc(),
    "name": Product.name.asc(),
}


def marketplace_query():
    """Products customers can buy: active, sold by an approved vendor."""
    return (
        select(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .where(Product.is_active.is_(True), Vendor.status == VendorStatus.approved)
    )


@router.get("/products", response_model=ProductPage)
def list_products(
    q: str | None = Query(None, max_length=100, description="Search in name and brand"),
    category: str | None = Query(None, description="Category slug, e.g. dairy"),
    min_price: Decimal | None = Query(None, alias="min", ge=0, description="Minimum price"),
    max_price: Decimal | None = Query(None, alias="max", ge=0, description="Maximum price"),
    sort: Literal["price_asc", "price_desc", "newest", "name"] = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    query = marketplace_query()
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Product.name.ilike(like), Product.brand.ilike(like)))
    if category:
        query = query.join(Category).where(Category.slug == category)
    if min_price is not None:
        query = query.where(Product.price >= min_price)
    if max_price is not None:
        query = query.where(Product.price <= max_price)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(SORTS[sort], Product.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [product_out(p) for p in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": page_count(total, page_size),
    }


def page_count(total: int, page_size: int) -> int:
    return math.ceil(total / page_size) if total else 0


@router.get("/products/{product_id}", response_model=ProductDetailOut)
def product_detail(product_id: int, db: Session = Depends(get_db)):
    """Product detail, plus quick-commerce platform prices if this product is tracked."""
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise NotFound("Product not found", "PRODUCT_NOT_FOUND")
    if product.vendor is not None and product.vendor.status != VendorStatus.approved:
        raise NotFound("Product not found", "PRODUCT_NOT_FOUND")
    return {**product_out(product), "external_prices": external_prices_for(db, product.id)}


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name)).all()
