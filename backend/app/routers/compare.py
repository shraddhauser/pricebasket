"""Public price-comparison routes: search across platforms, platform list, price history, basket totals."""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.errors import NotFound
from app.models import Platform, Product
from app.schemas import BasketIn, BasketOut, CompareResponse, HistorySeries, PlatformOut
from app.services import pricing

router = APIRouter(prefix="/api/compare", tags=["compare"])


@router.get("/search", response_model=CompareResponse)
def compare_search(
    q: str = Query("", max_length=100, description="Product name, brand or category. Empty = all tracked products"),
    platform: list[str] | None = Query(None, description="Platform slug(s) to show, e.g. platform=zepto"),
    in_stock: bool = Query(False, description="Only show in-stock prices"),
    min_price: Decimal | None = Query(None, alias="min", ge=0),
    max_price: Decimal | None = Query(None, alias="max", ge=0),
    sort: Literal["relevance", "price_asc", "price_desc", "savings"] = "relevance",
    db: Session = Depends(get_db),
):
    results = pricing.search(db, q, platform, in_stock, min_price, max_price, sort)
    return {
        "query": q,
        "count": len(results),
        "refresh_interval_minutes": get_settings().refresh_interval_minutes,
        "last_refreshed_at": pricing.last_refreshed_at(db),
        "results": results,
    }


@router.get("/platforms", response_model=list[PlatformOut])
def list_platforms(db: Session = Depends(get_db)):
    return db.scalars(select(Platform).where(Platform.is_active.is_(True)).order_by(Platform.name)).all()


@router.get("/products/{product_id}/history", response_model=list[HistorySeries])
def product_history(product_id: int, days: int = Query(7, ge=1, le=90), db: Session = Depends(get_db)):
    if db.get(Product, product_id) is None:
        raise NotFound("Product not found", "PRODUCT_NOT_FOUND")
    return pricing.price_history(db, product_id, days)


@router.post("/basket", response_model=BasketOut)
def basket(body: BasketIn, db: Session = Depends(get_db)):
    """Total for a whole basket on each platform, delivery fee included. Read-only, so no login needed."""
    return pricing.basket_totals(db, [(i.product_id, i.quantity) for i in body.items])
