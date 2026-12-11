"""Admin routes: vendors (approve/reject, commission), categories, products, orders, settlements, stats."""

import re
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role
from app.errors import Conflict, NotFound
from app.models import (
    Category,
    Commission,
    MatchMethod,
    Order,
    Product,
    ProductMatch,
    SettlementStatus,
    User,
    UserRole,
    Vendor,
    VendorStatus,
)
from app.schemas import (
    AdminProductUpdate,
    AdminVendorOut,
    AdminVendorUpdate,
    CategoryIn,
    CategoryOut,
    MatchFixIn,
    MatchReviewOut,
    OrderOut,
    ProductOut,
    SettlementOut,
    StatsOut,
)
from app.scraping import pipeline
from app.scraping.matcher import MATCH_THRESHOLD
from app.scraping.scheduler import next_run_time
from app.serializers import order_out, product_out
from app.services.orders import settle_vendor
from app.services.pricing import last_refreshed_at

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_role(UserRole.admin))])


# ---------- Vendors ----------


def _vendor_out(db: Session, v: Vendor) -> dict:
    count = db.scalar(select(func.count(Product.id)).where(Product.vendor_id == v.id))
    return {
        "id": v.id,
        "store_name": v.store_name,
        "gstin": v.gstin,
        "phone": v.phone,
        "status": v.status,
        "commission_rate": v.commission_rate,
        "created_at": v.created_at,
        "owner_name": v.user.name,
        "owner_email": v.user.email,
        "products_count": count,
    }


@router.get("/vendors", response_model=list[AdminVendorOut])
def list_vendors(status: VendorStatus | None = None, db: Session = Depends(get_db)):
    query = select(Vendor).order_by(Vendor.created_at.desc(), Vendor.id.desc())
    if status:
        query = query.where(Vendor.status == status)
    return [_vendor_out(db, v) for v in db.scalars(query).all()]


@router.patch("/vendors/{vendor_id}", response_model=AdminVendorOut)
def update_vendor(vendor_id: int, body: AdminVendorUpdate, db: Session = Depends(get_db)):
    """Approve / reject a vendor, or change its commission rate (applies to future orders only)."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise NotFound("Vendor not found", "VENDOR_NOT_FOUND")
    if body.status is not None:
        vendor.status = body.status
    if body.commission_rate is not None:
        vendor.commission_rate = body.commission_rate
    db.commit()
    return _vendor_out(db, vendor)


# ---------- Categories ----------


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _ensure_category_name_free(db: Session, name: str, exclude_id: int | None = None) -> None:
    query = select(Category.id).where(or_(func.lower(Category.name) == name.lower(), Category.slug == _slugify(name)))
    if exclude_id is not None:
        query = query.where(Category.id != exclude_id)
    if db.scalar(query):
        raise Conflict("A category with this name already exists", "CATEGORY_EXISTS")


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    name = body.name.strip()
    _ensure_category_name_free(db, name)
    category = Category(name=name, slug=_slugify(name))
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.put("/categories/{category_id}", response_model=CategoryOut)
def rename_category(category_id: int, body: CategoryIn, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if category is None:
        raise NotFound("Category not found", "CATEGORY_NOT_FOUND")
    name = body.name.strip()
    _ensure_category_name_free(db, name, exclude_id=category_id)
    category.name, category.slug = name, _slugify(name)
    db.commit()
    return category


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if category is None:
        raise NotFound("Category not found", "CATEGORY_NOT_FOUND")
    if db.scalar(select(Product.id).where(Product.category_id == category_id).limit(1)):
        raise Conflict("Move or delete this category's products first", "CATEGORY_IN_USE")
    db.delete(category)
    db.commit()
    return Response(status_code=204)


# ---------- Products ----------


@router.get("/products", response_model=list[ProductOut])
def list_all_products(
    q: str | None = Query(None, max_length=100),
    marketplace_only: bool = Query(False, description="Hide catalogue-only products"),
    db: Session = Depends(get_db),
):
    query = select(Product).order_by(Product.id)
    if q:
        query = query.where(or_(Product.name.ilike(f"%{q}%"), Product.brand.ilike(f"%{q}%")))
    if marketplace_only:
        query = query.where(Product.vendor_id.is_not(None))
    return [product_out(p) for p in db.scalars(query).all()]


@router.patch("/products/{product_id}", response_model=ProductOut)
def set_product_active(product_id: int, body: AdminProductUpdate, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if product is None:
        raise NotFound("Product not found", "PRODUCT_NOT_FOUND")
    product.is_active = body.is_active
    db.commit()
    return product_out(product)


# ---------- Orders, settlements, stats ----------


@router.get("/orders", response_model=list[OrderOut])
def list_all_orders(db: Session = Depends(get_db)):
    """Every order with its vendor split and commission rows."""
    orders = db.scalars(select(Order).order_by(Order.created_at.desc(), Order.id.desc())).all()
    return [order_out(o, include_commissions=True) for o in orders]


@router.get("/settlements", response_model=list[SettlementOut])
def list_settlements(db: Session = Depends(get_db)):
    """Per vendor: what we still owe (pending) and what was already paid out (settled)."""
    result = []
    for vendor in db.scalars(select(Vendor).order_by(Vendor.store_name)).all():
        rows = db.scalars(select(Commission).where(Commission.vendor_id == vendor.id)).all()
        pending = [r for r in rows if r.settlement_status == SettlementStatus.pending]
        settled = [r for r in rows if r.settlement_status == SettlementStatus.settled]
        if not rows:
            continue
        result.append(
            {
                "vendor_id": vendor.id,
                "store_name": vendor.store_name,
                "pending_orders": len(pending),
                "pending_gross": sum((r.gross_amount for r in pending), Decimal(0)),
                "pending_commission": sum((r.commission_amount for r in pending), Decimal(0)),
                "pending_payout": sum((r.vendor_payout for r in pending), Decimal(0)),
                "settled_payout": sum((r.vendor_payout for r in settled), Decimal(0)),
            }
        )
    return result


@router.post("/settlements/{vendor_id}/settle")
def settle(vendor_id: int, db: Session = Depends(get_db)):
    if db.get(Vendor, vendor_id) is None:
        raise NotFound("Vendor not found", "VENDOR_NOT_FOUND")
    return {"vendor_id": vendor_id, "settled_rows": settle_vendor(db, vendor_id)}


@router.get("/stats", response_model=StatsOut)
def stats(db: Session = Depends(get_db)):
    def count(query):
        return db.scalar(select(func.count()).select_from(query.subquery()))

    return {
        "users": count(select(User.id)),
        "vendors_approved": count(select(Vendor.id).where(Vendor.status == VendorStatus.approved)),
        "vendors_pending": count(select(Vendor.id).where(Vendor.status == VendorStatus.pending)),
        "products_active": count(select(Product.id).where(Product.is_active.is_(True), Product.vendor_id.is_not(None))),
        "orders": count(select(Order.id)),
        "gross_sales": db.scalar(select(func.coalesce(func.sum(Commission.gross_amount), 0))),
        "commission_earned": db.scalar(select(func.coalesce(func.sum(Commission.commission_amount), 0))),
    }


# ---------- Price data ----------


@router.post("/prices/refresh")
def refresh_prices_now():
    """Run the price pipeline right now (same job the scheduler runs)."""
    try:
        return pipeline.run_pipeline()
    except pipeline.PipelineBusy as exc:
        raise Conflict(str(exc), "REFRESH_RUNNING")


@router.get("/prices/status")
def price_status(db: Session = Depends(get_db)):
    review_count = db.scalar(
        select(func.count(ProductMatch.id)).where(
            ProductMatch.method != MatchMethod.manual, ProductMatch.match_score < MATCH_THRESHOLD
        )
    )
    return {
        "last_run": pipeline.LAST_RUN,
        "last_refreshed_at": last_refreshed_at(db),
        "next_run_at": next_run_time(),
        "needs_review": review_count,
    }


@router.get("/prices/review", response_model=list[MatchReviewOut])
def matches_needing_review(db: Session = Depends(get_db)):
    """Listings the matcher was unsure about (score 70-84): their prices are not shown until confirmed."""
    rows = db.scalars(
        select(ProductMatch).where(
            ProductMatch.method != MatchMethod.manual, ProductMatch.match_score < MATCH_THRESHOLD
        )
    ).all()
    return [
        {
            "id": m.id,
            "platform": m.platform.name,
            "platform_product_name": m.platform_product_name,
            "match_score": m.match_score,
            "method": m.method.value,
            "product_id": m.product_id,
            "product_name": m.product.name,
        }
        for m in rows
    ]


@router.patch("/product-matches/{match_id}", response_model=MatchReviewOut)
def fix_match(match_id: int, body: MatchFixIn, db: Session = Depends(get_db)):
    """Confirm or correct a match. It becomes 'manual' and is trusted from the next refresh on."""
    match = db.get(ProductMatch, match_id)
    if match is None:
        raise NotFound("Match not found", "MATCH_NOT_FOUND")
    if db.get(Product, body.product_id) is None:
        raise NotFound("Product not found", "PRODUCT_NOT_FOUND")
    match.product_id, match.method = body.product_id, MatchMethod.manual
    db.commit()
    return {
        "id": match.id,
        "platform": match.platform.name,
        "platform_product_name": match.platform_product_name,
        "match_score": match.match_score,
        "method": match.method.value,
        "product_id": match.product_id,
        "product_name": match.product.name,
    }
