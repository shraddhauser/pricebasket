"""Idempotent seed script: safe to run any number of times.

Creates demo users (passwords from SEED_*_PASSWORD env vars, never hardcoded),
vendors, categories, marketplace + catalogue products, inventory, platforms and
the first platform prices from data/mock_prices.json (plus 7 days of simulated
price history so the price-trend chart has something to show), and one demo order.

Run from the backend/ folder:  python -m scripts.seed
"""

import json
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, create_tables
from app.models import (
    Category,
    Inventory,
    Order,
    PaymentMethod,
    Platform,
    Product,
    ProductPrice,
    QuantityUnit,
    User,
    UserRole,
    Vendor,
    VendorStatus,
)
from app.schemas import CartItemIn, CheckoutIn
from app.security import hash_password
from app.services.orders import checkout

MOCK_FILE = Path(__file__).resolve().parent.parent / "data" / "mock_prices.json"

CATEGORIES = ["Dairy", "Staples", "Oils & Ghee", "Snacks & Instant Food"]

# Demo accounts. The emails are fake demo addresses; passwords come from the environment.
USERS = [
    {"key": "admin", "name": "Admin", "email": "admin@pricebasket.demo", "role": UserRole.admin},
    {"key": "customer", "name": "Riya Customer", "email": "customer@pricebasket.demo", "role": UserRole.customer},
    {"key": "sharma", "name": "Ramesh Sharma", "email": "sharma@pricebasket.demo", "role": UserRole.vendor},
    {"key": "freshfarm", "name": "Anita Verma", "email": "freshfarm@pricebasket.demo", "role": UserRole.vendor},
    {"key": "greenvalley", "name": "Vikram Rao", "email": "greenvalley@pricebasket.demo", "role": UserRole.vendor},
]

VENDORS = [
    {
        "user": "sharma",
        "store_name": "Sharma Kirana Store",
        "phone": "9000000001",
        "status": VendorStatus.approved,
        "commission_rate": Decimal("10.00"),
    },
    {
        "user": "freshfarm",
        "store_name": "FreshFarm Dairy",
        "phone": "9000000002",
        "status": VendorStatus.approved,
        "commission_rate": Decimal("8.00"),
    },
    {
        "user": "greenvalley",
        "store_name": "Green Valley Organics",
        "phone": "9000000003",
        "status": VendorStatus.pending,
        "commission_rate": Decimal("10.00"),
    },
]

# key, name, brand, qty, unit, category, vendor store (None = catalogue-only), price, mrp, stock
PRODUCTS = [
    ("amul-milk-500ml", "Amul Milk 500ml", "Amul", 500, "ml", "Dairy", "FreshFarm Dairy", 33, 34, 120),
    ("amul-butter-100g", "Amul Butter 100g", "Amul", 100, "g", "Dairy", "FreshFarm Dairy", 58, 60, 40),
    ("amul-paneer-200g", "Amul Paneer 200g", "Amul", 200, "g", "Dairy", "FreshFarm Dairy", 94, 100, 25),
    ("freshfarm-dahi-500g", "FreshFarm Fresh Dahi 500g", "FreshFarm", 500, "g", "Dairy", "FreshFarm Dairy", 40, 45, 30),
    ("tata-salt-1kg", "Tata Salt 1kg", "Tata", 1, "kg", "Staples", "Sharma Kirana Store", 27, 30, 80),
    (
        "aashirvaad-atta-5kg",
        "Aashirvaad Atta 5kg",
        "Aashirvaad",
        5,
        "kg",
        "Staples",
        "Sharma Kirana Store",
        260,
        312,
        30,
    ),
    ("fortune-oil-1l", "Fortune Oil 1L", "Fortune", 1, "l", "Oils & Ghee", "Sharma Kirana Store", 146, 175, 35),
    ("maggi-70g", "Maggi 70g", "Maggi", 70, "g", "Snacks & Instant Food", "Sharma Kirana Store", 14, 15, 200),
    (
        "india-gate-basmati-1kg",
        "India Gate Basmati Rice 1kg",
        "India Gate",
        1,
        "kg",
        "Staples",
        "Sharma Kirana Store",
        180,
        210,
        20,
    ),
    (
        "lays-classic-salted-52g",
        "Lays Classic Salted 52g",
        "Lays",
        52,
        "g",
        "Snacks & Instant Food",
        "Sharma Kirana Store",
        20,
        20,
        3,
    ),
    ("madhur-sugar-1kg", "Madhur Sugar 1kg", "Madhur", 1, "kg", "Staples", "Sharma Kirana Store", 56, 65, 60),
    # Catalogue-only products (no vendor): exist only for price comparison
    ("amul-milk-1l", "Amul Milk 1L", "Amul", 1, "l", "Dairy", None, None, None, None),
    ("amul-ghee-1l", "Amul Ghee 1L", "Amul", 1, "l", "Oils & Ghee", None, None, None, None),
    ("mother-dairy-curd-400g", "Mother Dairy Curd 400g", "Mother Dairy", 400, "g", "Dairy", None, None, None, None),
    (
        "tata-sampann-toor-dal-1kg",
        "Tata Sampann Toor Dal 1kg",
        "Tata Sampann",
        1,
        "kg",
        "Staples",
        None,
        None,
        None,
        None,
    ),
    ("fortune-besan-500g", "Fortune Besan 500g", "Fortune", 500, "g", "Staples", None, None, None, None),
    ("saffola-gold-oil-1l", "Saffola Gold Oil 1L", "Saffola", 1, "l", "Oils & Ghee", None, None, None, None),
    ("parle-g-800g", "Parle-G Biscuits 800g", "Parle", 800, "g", "Snacks & Instant Food", None, None, None, None),
    (
        "haldirams-aloo-bhujia-200g",
        "Haldirams Aloo Bhujia 200g",
        "Haldirams",
        200,
        "g",
        "Snacks & Instant Food",
        None,
        None,
        None,
        None,
    ),
]


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def discount_pct(price: Decimal, mrp: Decimal | None) -> Decimal | None:
    if not mrp or mrp <= 0:
        return None
    return ((mrp - price) / mrp * 100).quantize(Decimal("0.01"))


def seed_users(db: Session, passwords: dict[str, str]) -> dict[str, User]:
    users = {}
    for spec in USERS:
        user = db.scalar(select(User).where(User.email == spec["email"]))
        if user is None:
            password = passwords["admin" if spec["role"] == UserRole.admin else spec["role"].value]
            user = User(
                name=spec["name"], email=spec["email"], role=spec["role"], password_hash=hash_password(password)
            )
            db.add(user)
            db.flush()
        users[spec["key"]] = user
    return users


def seed_vendors(db: Session, users: dict[str, User]) -> dict[str, Vendor]:
    vendors = {}
    for spec in VENDORS:
        vendor = db.scalar(select(Vendor).where(Vendor.store_name == spec["store_name"]))
        if vendor is None:
            vendor = Vendor(
                user_id=users[spec["user"]].id,
                store_name=spec["store_name"],
                phone=spec["phone"],
                status=spec["status"],
                commission_rate=spec["commission_rate"],
            )
            db.add(vendor)
            db.flush()
        vendors[spec["store_name"]] = vendor
    return vendors


def seed_categories(db: Session) -> dict[str, Category]:
    categories = {}
    for name in CATEGORIES:
        category = db.scalar(select(Category).where(Category.name == name))
        if category is None:
            category = Category(name=name, slug=slugify(name))
            db.add(category)
            db.flush()
        categories[name] = category
    return categories


def seed_products(db: Session, categories, vendors) -> dict[str, Product]:
    products = {}
    for key, name, brand, qty, unit, cat, store, price, mrp, stock in PRODUCTS:
        vendor = vendors[store] if store else None
        product = db.scalar(
            select(Product).where(Product.name == name, Product.vendor_id == (vendor.id if vendor else None))
        )
        if product is None:
            product = Product(
                name=name,
                brand=brand,
                quantity_value=Decimal(qty),
                quantity_unit=QuantityUnit(unit),
                category_id=categories[cat].id,
                vendor_id=vendor.id if vendor else None,
                description=f"{name} from {brand}.",
                image_url=f"/images/{key}.svg",
                price=Decimal(price) if price is not None else None,
                mrp=Decimal(mrp) if mrp is not None else None,
            )
            db.add(product)
            db.flush()
            if vendor is not None:
                db.add(Inventory(product_id=product.id, quantity=stock))
        products[key] = product
    return products


def seed_platforms(db: Session, mock: dict) -> dict[str, Platform]:
    platforms = {}
    for spec in mock["platforms"]:
        platform = db.scalar(select(Platform).where(Platform.slug == spec["slug"]))
        if platform is None:
            platform = Platform(
                name=spec["name"],
                slug=spec["slug"],
                base_url=spec["base_url"],
                delivery_fee=Decimal(str(spec["delivery_fee"])),
            )
            db.add(platform)
            db.flush()
        platforms[spec["slug"]] = platform
    return platforms


HISTORY_DAYS = 7
HISTORY_STEP_HOURS = 12


def simulated_history(base: Decimal, mrp: Decimal, seed: str, now: datetime) -> list[tuple[datetime, Decimal]]:
    """Past (time, price) points for the trend chart: a deterministic ±1-3% random walk, never above MRP.

    This is clearly simulated demo history (same idea as MockAdapter), oldest first.
    """
    rng = random.Random(seed)
    steps = HISTORY_DAYS * 24 // HISTORY_STEP_HOURS
    points, price = [], base
    for step in range(steps, 0, -1):
        if rng.random() < 0.4:
            factor = Decimal(str(1 + rng.choice([-1, 1]) * rng.uniform(0.01, 0.03)))
            price = min((price * factor).quantize(Decimal("1")), mrp)
        points.append((now - timedelta(hours=step * HISTORY_STEP_HOURS), max(price, Decimal("1"))))
    return points


def seed_prices(db: Session, mock: dict, products, platforms, pincode: str) -> int:
    """Insert current price rows (plus simulated history), only for products that have no prices yet."""
    created = 0
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)  # shared clock: rows line up
    for item in mock["items"]:
        if not item["product_key"]:
            continue  # left for the pipeline's matcher (review / new-product demo)
        product = products[item["product_key"]]
        if db.scalar(select(ProductPrice.id).where(ProductPrice.product_id == product.id).limit(1)):
            continue
        for slug, listing in item["listings"].items():
            price, mrp = Decimal(str(listing["price"])), Decimal(str(listing["mrp"]))
            for moment, old_price in simulated_history(price, mrp, f"{item['product_key']}:{slug}", now):
                db.add(
                    ProductPrice(
                        product_id=product.id,
                        platform_id=platforms[slug].id,
                        platform_product_name=listing["name"],
                        platform_product_url=None,
                        price=old_price,
                        mrp=mrp,
                        discount_pct=discount_pct(old_price, mrp),
                        in_stock=listing["in_stock"],
                        delivery_eta_min=listing["delivery_eta_min"],
                        pincode=pincode,
                        scraped_at=moment,
                    )
                )
                created += 1
            db.add(
                ProductPrice(
                    product_id=product.id,
                    platform_id=platforms[slug].id,
                    platform_product_name=listing["name"],
                    platform_product_url=None,
                    price=price,
                    mrp=mrp,
                    discount_pct=discount_pct(price, mrp),
                    in_stock=listing["in_stock"],
                    delivery_eta_min=listing["delivery_eta_min"],
                    pincode=pincode,
                )
            )
            created += 1
    return created


def seed_demo_order(db: Session, users, products) -> int:
    """One demo order from both approved vendors (uses the real checkout service), only if none exist."""
    customer = users["customer"]
    if db.scalar(select(Order.id).where(Order.customer_id == customer.id).limit(1)):
        return 0
    body = CheckoutIn(
        items=[
            CartItemIn(product_id=products["amul-milk-500ml"].id, quantity=2),
            CartItemIn(product_id=products["maggi-70g"].id, quantity=4),
            CartItemIn(product_id=products["tata-salt-1kg"].id, quantity=1),
        ],
        shipping_address="Flat 4B, Green Park Society, Kanpur, UP 208012",
        payment_method=PaymentMethod.mock_upi,
    )
    checkout(db, customer, body)
    return 1


def read_seed_passwords() -> dict[str, str]:
    settings = get_settings()
    passwords = {
        "admin": settings.seed_admin_password,
        "vendor": settings.seed_vendor_password,
        "customer": settings.seed_customer_password,
    }
    missing = [f"SEED_{k.upper()}_PASSWORD" for k, v in passwords.items() if len(v) < 8]
    if missing:
        sys.exit(f"Set these env vars (min 8 characters) before seeding: {', '.join(missing)}")
    return passwords


def main() -> None:
    passwords = read_seed_passwords()
    mock = json.loads(MOCK_FILE.read_text(encoding="utf-8"))
    create_tables()
    with SessionLocal() as db:
        users = seed_users(db, passwords)
        vendors = seed_vendors(db, users)
        categories = seed_categories(db)
        products = seed_products(db, categories, vendors)
        platforms = seed_platforms(db, mock)
        prices = seed_prices(db, mock, products, platforms, get_settings().scrape_pincode)
        db.commit()
        orders = seed_demo_order(db, users, products)
    print(
        f"Seed complete: {len(users)} users, {len(vendors)} vendors, {len(categories)} categories, "
        f"{len(products)} products, {len(platforms)} platforms, {prices} new price rows, {orders} new demo order."
    )


if __name__ == "__main__":
    main()
