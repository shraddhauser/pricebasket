"""Price refresh pipeline.

For every enabled adapter:
    search each tracked query -> validate listings -> match to our products -> save a product_prices row.

- One failing platform never stops the others (try/except per platform).
- Matches are remembered in product_matches, so a listing is matched only once.
- Listings scoring 70-84 are parked for admin review; their prices are not saved until confirmed.
- Listings scoring < 70 become new catalogue-only products.
- A summary is logged, e.g. "Blinkit: 18 ok, 0 failed, 1 needs review".
"""

import logging
import re
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    Category,
    MatchMethod,
    Platform,
    Product,
    ProductMatch,
    ProductPrice,
    QuantityUnit,
)
from app.scraping.base import BaseAdapter, BlockedError, RawListing, validate_listing
from app.scraping.matcher import MATCH_THRESHOLD, Candidate, extract_quantity, match_listing, normalise
from app.scraping.mock_adapter import MockAdapter, tracked_queries

logger = logging.getLogger("pricebasket.pipeline")

_run_lock = threading.Lock()
LAST_RUN: dict | None = None  # summary of the most recent run, shown on the admin Price Data tab


class PipelineBusy(Exception):
    """A refresh is already running."""


@dataclass
class PlatformSummary:
    platform: str
    ok: int = 0
    failed: int = 0
    needs_review: int = 0
    new_products: int = 0
    error: str | None = None


@dataclass
class RunSummary:
    started_at: str
    finished_at: str | None = None
    platforms: list[PlatformSummary] = field(default_factory=list)


def build_adapters() -> list[BaseAdapter]:
    """Mock adapters for all platforms; live Blinkit/Zepto adapters only if ENABLE_LIVE_SCRAPING=true."""
    adapters: dict[str, BaseAdapter] = {slug: MockAdapter(slug) for slug in ("blinkit", "zepto", "instamart")}
    if get_settings().enable_live_scraping:
        from app.scraping.blinkit_adapter import BlinkitAdapter
        from app.scraping.zepto_adapter import ZeptoAdapter

        adapters["blinkit"], adapters["zepto"] = BlinkitAdapter(), ZeptoAdapter()
    return list(adapters.values())


def collect_listings(adapter: BaseAdapter, pincode: str, summary: PlatformSummary) -> list[tuple[RawListing, str]]:
    """Run every tracked query; returns unique (listing, category name) pairs. Broken rows are dropped."""
    seen: dict[str, tuple[RawListing, str]] = {}
    for query in tracked_queries():
        for raw in adapter.search(query["q"], pincode):
            listing = validate_listing(raw)
            if listing is None:
                summary.failed += 1
                logger.warning("[%s] dropped invalid listing: %r", adapter.platform_slug, raw)
                continue
            seen.setdefault(listing.name.lower(), (listing, query["category"]))
    return list(seen.values())


def load_candidates(db: Session) -> list[Candidate]:
    products = db.scalars(select(Product).where(Product.is_active.is_(True))).all()
    return [Candidate(p.id, p.name, p.brand, p.quantity_value, p.quantity_unit.value) for p in products]


def create_catalogue_product(db: Session, listing: RawListing, category_name: str) -> Product | None:
    """A listing that matched nothing becomes a new catalogue-only product (vendor_id NULL)."""
    qty = extract_quantity(listing.name)
    category = db.scalar(select(Category).where(Category.name == category_name))
    if qty is None or category is None:
        return None
    # store in a friendly unit: 1000 g -> 1 kg, 1000 ml -> 1 l
    value, unit = qty.value, qty.unit
    if unit in ("g", "ml") and value >= 1000 and value % 1000 == 0:
        value, unit = value / 1000, {"g": "kg", "ml": "l"}[unit]
    name = re.sub(r"\s*\(([^)]*)\)", r" \1", listing.name).strip()
    product = Product(
        name=name,
        brand=listing.name.split()[0],
        quantity_value=Decimal(value),
        quantity_unit=QuantityUnit(unit),
        category_id=category.id,
        vendor_id=None,
        description="Added automatically by the price pipeline.",
        image_url=listing.image_url,
    )
    db.add(product)
    db.flush()
    return product


def resolve_product(
    db: Session,
    platform: Platform,
    listing: RawListing,
    category: str,
    candidates: list[Candidate],
    summary: PlatformSummary,
) -> int | None:
    """Return the product id for a listing, using the remembered match when there is one."""
    remembered = db.scalar(
        select(ProductMatch).where(
            ProductMatch.platform_id == platform.id, ProductMatch.platform_product_name == listing.name
        )
    )
    if remembered is not None:
        if remembered.method == MatchMethod.manual or remembered.match_score >= MATCH_THRESHOLD:
            return remembered.product_id
        summary.needs_review += 1  # still waiting for an admin decision
        return None

    result = match_listing(listing.name, candidates)
    if result.decision == "new":
        product = create_catalogue_product(db, listing, category)
        if product is None:
            summary.failed += 1
            logger.warning("[%s] could not create product for %r", platform.slug, listing.name)
            return None
        summary.new_products += 1
        candidates.append(
            Candidate(product.id, product.name, product.brand, product.quantity_value, product.quantity_unit.value)
        )
        product_id, score, method = product.id, Decimal(100), MatchMethod.exact
    else:
        product_id, score = result.product_id, Decimal(str(result.score))
        exact = normalise(listing.name) == normalise(db.get(Product, product_id).name)
        method = MatchMethod.exact if exact else MatchMethod.fuzzy

    db.add(
        ProductMatch(
            platform_id=platform.id,
            platform_product_name=listing.name,
            product_id=product_id,
            match_score=score,
            method=method,
        )
    )
    if result.decision == "review":
        summary.needs_review += 1
        logger.info("[%s] needs review (%.1f): %r", platform.slug, result.score, listing.name)
        return None
    return product_id


def discount_pct(price: Decimal, mrp: Decimal | None) -> Decimal | None:
    return ((mrp - price) / mrp * 100).quantize(Decimal("0.01")) if mrp else None


def refresh_platform(db: Session, adapter: BaseAdapter, pincode: str, now: datetime) -> PlatformSummary:
    platform = db.scalar(select(Platform).where(Platform.slug == adapter.platform_slug))
    summary = PlatformSummary(platform=platform.name if platform else adapter.platform_slug)
    if platform is None or not platform.is_active:
        summary.error = "platform missing or inactive"
        return summary

    candidates = load_candidates(db)
    for listing, category in collect_listings(adapter, pincode, summary):
        product_id = resolve_product(db, platform, listing, category, candidates, summary)
        if product_id is None:
            continue
        db.add(
            ProductPrice(
                product_id=product_id,
                platform_id=platform.id,
                platform_product_name=listing.name,
                platform_product_url=listing.url,
                price=listing.price,
                mrp=listing.mrp,
                discount_pct=discount_pct(listing.price, listing.mrp),
                in_stock=listing.in_stock,
                delivery_eta_min=listing.delivery_eta_min,
                pincode=pincode,
                scraped_at=now,
            )
        )
        summary.ok += 1
    return summary


def run_pipeline(adapters: list[BaseAdapter] | None = None) -> dict:
    """Run one full refresh. Safe to call from the scheduler and from the admin 'Refresh now' button."""
    global LAST_RUN
    if not _run_lock.acquire(blocking=False):
        raise PipelineBusy("A price refresh is already running")
    try:
        pincode = get_settings().scrape_pincode
        run = RunSummary(started_at=datetime.now(timezone.utc).isoformat())
        for adapter in adapters or build_adapters():
            with SessionLocal() as db:
                try:
                    summary = refresh_platform(db, adapter, pincode, datetime.now(timezone.utc))
                    db.commit()
                except BlockedError as exc:
                    db.rollback()
                    summary = PlatformSummary(platform=adapter.platform_slug, error=f"blocked: {exc}")
                except Exception as exc:  # noqa: BLE001  one platform failing must not stop the others
                    db.rollback()
                    logger.exception("[%s] refresh failed", adapter.platform_slug)
                    summary = PlatformSummary(platform=adapter.platform_slug, error=str(exc)[:200])
            logger.info(
                "%s: %d ok, %d failed, %d needs review, %d new%s",
                summary.platform,
                summary.ok,
                summary.failed,
                summary.needs_review,
                summary.new_products,
                f" (error: {summary.error})" if summary.error else "",
            )
            run.platforms.append(summary)
        run.finished_at = datetime.now(timezone.utc).isoformat()
        LAST_RUN = asdict(run)
        return LAST_RUN
    finally:
        _run_lock.release()
