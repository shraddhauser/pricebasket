"""Price comparison logic: latest price per platform, cheapest badge, staleness, filters and sorting.

Rules:
- lowest = cheapest IN-STOCK price; out-of-stock prices never win.
- ties: every platform with the lowest price gets the badge.
- a price older than 2 refresh intervals is flagged is_stale ("may be outdated").
- platform filter hides other platforms' rows; sorting uses lowest_price.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Category, Platform, Product, ProductPrice


def as_utc(moment: datetime) -> datetime:
    """SQLite returns naive datetimes; everything we store is UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def stale_after() -> timedelta:
    return timedelta(minutes=2 * get_settings().refresh_interval_minutes)


def latest_price_rows(db: Session, product_ids: list[int]) -> dict[int, list[ProductPrice]]:
    """For each product, the newest ProductPrice row of every active platform."""
    if not product_ids:
        return {}
    newest = (
        select(ProductPrice.product_id, ProductPrice.platform_id, func.max(ProductPrice.scraped_at).label("latest"))
        .where(ProductPrice.product_id.in_(product_ids))
        .group_by(ProductPrice.product_id, ProductPrice.platform_id)
        .subquery()
    )
    rows = db.scalars(
        select(ProductPrice)
        .join(
            newest,
            (ProductPrice.product_id == newest.c.product_id)
            & (ProductPrice.platform_id == newest.c.platform_id)
            & (ProductPrice.scraped_at == newest.c.latest),
        )
        .join(Platform)
        .where(Platform.is_active.is_(True))
    ).all()
    grouped: dict[int, dict[int, ProductPrice]] = {}
    for row in rows:  # if two rows share the same timestamp keep the newest id
        current = grouped.setdefault(row.product_id, {}).get(row.platform_id)
        if current is None or row.id > current.id:
            grouped[row.product_id][row.platform_id] = row
    return {pid: list(by_platform.values()) for pid, by_platform in grouped.items()}


def price_entries(rows: list[ProductPrice], now: datetime | None = None) -> list[dict]:
    """Turn price rows into response entries with is_lowest / is_stale flags, cheapest first."""
    now = now or datetime.now(timezone.utc)
    in_stock_prices = [r.price for r in rows if r.in_stock]
    lowest = min(in_stock_prices) if in_stock_prices else None
    entries = [
        {
            "platform": r.platform.name,
            "platform_slug": r.platform.slug,
            "platform_product_name": r.platform_product_name,
            "platform_product_url": r.platform_product_url,
            "price": r.price,
            "mrp": r.mrp,
            "discount_pct": r.discount_pct.quantize(Decimal("0.1")) if r.discount_pct is not None else None,
            "in_stock": r.in_stock,
            "delivery_eta_min": r.delivery_eta_min,
            "delivery_fee": r.platform.delivery_fee,
            "scraped_at": as_utc(r.scraped_at),
            "is_lowest": r.in_stock and lowest is not None and r.price == lowest,
            "is_stale": now - as_utc(r.scraped_at) > stale_after(),
        }
        for r in rows
    ]
    # in-stock first, then cheapest
    return sorted(entries, key=lambda e: (not e["in_stock"], e["price"], e["platform"]))


def summarise(product: Product, entries: list[dict]) -> dict:
    in_stock = [e["price"] for e in entries if e["in_stock"]]
    lowest = min(in_stock) if in_stock else None
    winners = [e["platform"] for e in entries if e["is_lowest"]]
    return {
        "product_id": product.id,
        "name": product.name,
        "brand": product.brand,
        "quantity": f"{product.quantity_value.normalize():f} {product.quantity_unit.value}",
        "category": product.category.name,
        "image_url": product.image_url,
        "sold_in_marketplace": product.vendor_id is not None,
        "lowest_price": lowest,
        "lowest_platform": ", ".join(winners) if winners else None,
        "savings_vs_highest": (max(in_stock) - lowest) if in_stock else None,
        "prices": entries,
    }


def search(
    db: Session,
    q: str | None,
    platforms: list[str] | None = None,
    in_stock: bool = False,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort: str = "relevance",
) -> list[dict]:
    query = (
        select(Product)
        .join(Category)
        .where(Product.is_active.is_(True), Product.id.in_(select(ProductPrice.product_id)))
    )
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.where(or_(Product.name.ilike(like), Product.brand.ilike(like), Category.name.ilike(like)))
    products = db.scalars(query.order_by(Product.name)).all()
    rows_by_product = latest_price_rows(db, [p.id for p in products])

    results = []
    for product in products:
        rows = rows_by_product.get(product.id, [])
        if platforms:
            rows = [r for r in rows if r.platform.slug in platforms]
        if in_stock:
            rows = [r for r in rows if r.in_stock]
        if not rows:
            continue
        result = summarise(product, price_entries(rows))
        lowest = result["lowest_price"]
        if (min_price is not None or max_price is not None) and lowest is None:
            continue
        if min_price is not None and lowest < min_price:
            continue
        if max_price is not None and lowest > max_price:
            continue
        results.append(result)

    if sort in ("price_asc", "price_desc"):
        priced = [r for r in results if r["lowest_price"] is not None]
        unpriced = [r for r in results if r["lowest_price"] is None]  # all out of stock: always last
        priced.sort(key=lambda r: r["lowest_price"], reverse=sort == "price_desc")
        results = priced + unpriced
    elif sort == "savings":
        results.sort(key=lambda r: r["savings_vs_highest"] or 0, reverse=True)
    return results


def external_prices_for(db: Session, product_id: int) -> list[dict]:
    return price_entries(latest_price_rows(db, [product_id]).get(product_id, []))


def price_history(db: Session, product_id: int, days: int = 7) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(
        select(ProductPrice)
        .where(ProductPrice.product_id == product_id, ProductPrice.scraped_at >= since)
        .order_by(ProductPrice.scraped_at)
    ).all()
    series: dict[str, dict] = {}
    for r in rows:
        entry = series.setdefault(
            r.platform.slug, {"platform": r.platform.name, "platform_slug": r.platform.slug, "points": []}
        )
        entry["points"].append({"scraped_at": as_utc(r.scraped_at), "price": r.price, "in_stock": r.in_stock})
    return list(series.values())


def last_refreshed_at(db: Session) -> datetime | None:
    latest = db.scalar(select(func.max(ProductPrice.scraped_at)))
    return as_utc(latest) if latest else None


def basket_totals(db: Session, items: list[tuple[int, int]]) -> dict:
    """Total cost of a whole basket on each platform, including that platform's delivery fee.

    items = [(product_id, quantity)]. Rules:
    - a line counts only if the platform lists the product AND it is in stock;
      otherwise the item is reported in that platform's `missing` list.
    - only platforms that have every item ("complete") can be the cheapest; if no
      platform has everything there is no winner and the UI says so.
    """
    quantities: dict[int, int] = {}
    for product_id, quantity in items:  # merge duplicate lines
        quantities[product_id] = quantities.get(product_id, 0) + quantity
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(quantities))).all()}
    unknown = [pid for pid in quantities if pid not in products]
    rows_by_product = latest_price_rows(db, list(products))
    platforms = db.scalars(select(Platform).where(Platform.is_active.is_(True)).order_by(Platform.name)).all()

    results = []
    for platform in platforms:
        lines, missing, items_total = [], [], Decimal("0")
        for pid, product in products.items():
            row = next((r for r in rows_by_product.get(pid, []) if r.platform_id == platform.id), None)
            if row is None or not row.in_stock:
                missing.append(product.name)
                continue
            line_total = row.price * quantities[pid]
            items_total += line_total
            lines.append(
                {
                    "product_id": pid,
                    "name": product.name,
                    "quantity": quantities[pid],
                    "unit_price": row.price,
                    "line_total": line_total,
                }
            )
        results.append(
            {
                "platform": platform.name,
                "platform_slug": platform.slug,
                "delivery_fee": platform.delivery_fee,
                "items_total": items_total,
                "grand_total": items_total + (platform.delivery_fee if lines else Decimal("0")),
                "available_count": len(lines),
                "missing": missing,
                "is_complete": not missing and bool(lines),
                "is_cheapest": False,
                "lines": lines,
            }
        )

    complete = [r for r in results if r["is_complete"]]
    cheapest = min((r["grand_total"] for r in complete), default=None)
    for r in complete:
        r["is_cheapest"] = r["grand_total"] == cheapest
    # complete platforms first (cheapest first), then by how much of the basket they have
    results.sort(key=lambda r: (not r["is_complete"], -r["available_count"], r["grand_total"]))
    return {
        "item_count": len(products),
        "unknown_product_ids": unknown,
        "cheapest_total": cheapest,
        "savings_vs_costliest": (max(r["grand_total"] for r in complete) - cheapest) if complete else None,
        "platforms": results,
    }
