"""Price comparison tests: lowest price rules, ties, staleness, filters, pipeline and refresh."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app.models import Category, MatchMethod, Platform, Product, ProductMatch, ProductPrice, QuantityUnit, UserRole
from app.scraping.base import RawListing, validate_listing
from app.scraping.pipeline import run_pipeline
from app.services.pricing import price_entries
from tests.conftest import login, make_user


def make_platforms(db):
    platforms = {}
    for slug, name in (("blinkit", "Blinkit"), ("zepto", "Zepto"), ("instamart", "Swiggy Instamart")):
        platforms[slug] = Platform(name=name, slug=slug, base_url=f"https://{slug}.example", delivery_fee=Decimal(25))
        db.add(platforms[slug])
    db.commit()
    return platforms


def make_catalogue_product(db, name, brand, qty, unit, category="Dairy"):
    cat = db.scalar(select(Category).where(Category.name == category))
    if cat is None:
        cat = Category(name=category, slug=category.lower().replace(" ", "-"))
        db.add(cat)
        db.flush()
    product = Product(
        name=name, brand=brand, quantity_value=Decimal(qty), quantity_unit=QuantityUnit(unit), category_id=cat.id
    )
    db.add(product)
    db.commit()
    return product


def add_price(db, product, platform, price, in_stock=True, age_minutes=0, mrp=None):
    db.add(
        ProductPrice(
            product_id=product.id,
            platform_id=platform.id,
            platform_product_name=product.name,
            price=Decimal(str(price)),
            mrp=Decimal(str(mrp or price)),
            in_stock=in_stock,
            scraped_at=datetime.now(timezone.utc) - timedelta(minutes=age_minutes),
        )
    )
    db.commit()


def entries_for(db, product):
    rows = db.scalars(select(ProductPrice).where(ProductPrice.product_id == product.id)).all()
    return {e["platform_slug"]: e for e in price_entries(rows)}


def test_lowest_price_ignores_out_of_stock(db):
    p = make_platforms(db)
    salt = make_catalogue_product(db, "Tata Salt 1kg", "Tata", 1, "kg", "Staples")
    add_price(db, salt, p["blinkit"], 28)
    add_price(db, salt, p["zepto"], 26, in_stock=False)  # cheapest, but out of stock
    add_price(db, salt, p["instamart"], 29)
    e = entries_for(db, salt)
    assert e["blinkit"]["is_lowest"] and not e["zepto"]["is_lowest"] and not e["instamart"]["is_lowest"]


def test_tie_gives_two_badges(client, db):
    p = make_platforms(db)
    maggi = make_catalogue_product(db, "Maggi 70g", "Maggi", 70, "g", "Snacks")
    add_price(db, maggi, p["blinkit"], 14)
    add_price(db, maggi, p["zepto"], 15)
    add_price(db, maggi, p["instamart"], 14)
    result = client.get("/api/compare/search?q=maggi").json()["results"][0]
    assert result["lowest_price"] == 14.0 and result["savings_vs_highest"] == 1.0
    assert sorted(x["platform"] for x in result["prices"] if x["is_lowest"]) == ["Blinkit", "Swiggy Instamart"]


def test_stale_flag_after_two_refresh_intervals(db):
    p = make_platforms(db)
    milk = make_catalogue_product(db, "Amul Milk 500ml", "Amul", 500, "ml")
    add_price(db, milk, p["blinkit"], 34, age_minutes=59)  # interval is 30 min -> stale after 60
    add_price(db, milk, p["zepto"], 32, age_minutes=61)
    e = entries_for(db, milk)
    assert e["blinkit"]["is_stale"] is False and e["zepto"]["is_stale"] is True


def test_latest_row_is_current_price_and_shape(client, db):
    p = make_platforms(db)
    milk = make_catalogue_product(db, "Amul Milk 500ml", "Amul", 500, "ml")
    add_price(db, milk, p["zepto"], 35, age_minutes=40)  # older row = history
    add_price(db, milk, p["zepto"], 32, mrp=34)
    add_price(db, milk, p["blinkit"], 34)
    body = client.get("/api/compare/search?q=milk").json()
    assert body["query"] == "milk" and body["count"] == 1
    r = body["results"][0]
    assert (r["lowest_price"], r["lowest_platform"], r["savings_vs_highest"]) == (32.0, "Zepto", 2.0)
    zepto = r["prices"][0]
    assert zepto["platform"] == "Zepto" and zepto["price"] == 32.0 and zepto["mrp"] == 34.0
    assert set(zepto) >= {
        "platform",
        "price",
        "mrp",
        "discount_pct",
        "in_stock",
        "delivery_eta_min",
        "scraped_at",
        "is_lowest",
        "is_stale",
    }
    history = client.get(f"/api/compare/products/{milk.id}/history").json()
    assert len({x["platform_slug"]: x for x in history}["zepto"]["points"]) == 2


def test_filters_and_sorting(client, db):
    p = make_platforms(db)
    milk = make_catalogue_product(db, "Amul Milk 500ml", "Amul", 500, "ml")
    atta = make_catalogue_product(db, "Aashirvaad Atta 5kg", "Aashirvaad", 5, "kg", "Staples")
    add_price(db, milk, p["blinkit"], 34)
    add_price(db, milk, p["zepto"], 32, in_stock=False)
    add_price(db, atta, p["blinkit"], 265)
    add_price(db, atta, p["zepto"], 259)

    names = lambda url: [r["name"] for r in client.get(url).json()["results"]]  # noqa: E731
    assert names("/api/compare/search?sort=price_desc") == ["Aashirvaad Atta 5kg", "Amul Milk 500ml"]
    assert names("/api/compare/search?sort=price_asc") == ["Amul Milk 500ml", "Aashirvaad Atta 5kg"]
    assert names("/api/compare/search?max=100") == ["Amul Milk 500ml"]
    assert names("/api/compare/search?q=staples") == ["Aashirvaad Atta 5kg"]  # category search
    # platform filter hides other platforms' rows; milk on Zepto is out of stock -> no lowest
    zepto_only = client.get("/api/compare/search?platform=zepto").json()["results"]
    assert all(len(r["prices"]) == 1 and r["prices"][0]["platform"] == "Zepto" for r in zepto_only)
    assert names("/api/compare/search?platform=zepto&in_stock=true") == ["Aashirvaad Atta 5kg"]


def test_validate_listing_drops_broken_rows():
    assert validate_listing(RawListing(name="", price=Decimal(10), mrp=None, in_stock=True)) is None
    assert validate_listing(RawListing(name="X", price=Decimal(0), mrp=None, in_stock=True)) is None
    fixed = validate_listing(RawListing(name="  Amul   Milk ", price=Decimal(40), mrp=Decimal(30), in_stock=True))
    assert fixed.name == "Amul Milk" and fixed.mrp is None


class FakeAdapter:
    def __init__(self, slug, listings, fail=False):
        self.platform_slug, self.listings, self.fail = slug, listings, fail

    def search(self, query, pincode):
        if self.fail:
            raise RuntimeError("site changed its layout")
        return [x for x in self.listings if query.lower() in x.name.lower()]


def test_pipeline_matches_remembers_and_isolates_failures(db):
    make_platforms(db)
    milk = make_catalogue_product(db, "Amul Milk 500ml", "Amul", 500, "ml")
    make_catalogue_product(db, "Saffola Gold Oil 1L", "Saffola", 1, "l", "Oils & Ghee")
    listings = [
        RawListing("Amul Taaza Toned Milk 500 ml", Decimal(34), Decimal(34), True),  # match
        RawListing("Saffola Active Oil 1 L", Decimal(175), Decimal(199), True),  # needs review
        RawListing("Amul Gold Full Cream Milk 1 L", Decimal(70), Decimal(72), True),  # new product
        RawListing("", Decimal(10), None, True),  # broken -> dropped
    ]
    adapters = [FakeAdapter("blinkit", listings), FakeAdapter("zepto", [], fail=True)]

    summary = run_pipeline(adapters)
    blinkit, zepto = summary["platforms"]
    assert (blinkit["ok"], blinkit["needs_review"], blinkit["new_products"]) == (2, 1, 1)
    assert zepto["error"] == "site changed its layout"  # failure isolated, Blinkit still saved

    db.expire_all()
    assert db.scalar(select(func.count(ProductPrice.id)).where(ProductPrice.product_id == milk.id)) == 1
    assert db.scalar(select(Product).where(Product.name == "Amul Gold Full Cream Milk 1 L")).vendor_id is None
    review = db.scalar(select(ProductMatch).where(ProductMatch.platform_product_name == "Saffola Active Oil 1 L"))
    assert review.method == MatchMethod.fuzzy and review.match_score < 85

    run_pipeline(adapters)  # second run uses remembered matches: no duplicates in product_matches
    assert db.scalar(select(func.count(ProductMatch.id))) == 3


def test_admin_refresh_and_review_fix(client, db, monkeypatch):
    make_platforms(db)
    saffola = make_catalogue_product(db, "Saffola Gold Oil 1L", "Saffola", 1, "l", "Oils & Ghee")
    adapters = [FakeAdapter("blinkit", [RawListing("Saffola Active Oil 1 L", Decimal(175), Decimal(199), True)])]
    monkeypatch.setattr("app.scraping.pipeline.build_adapters", lambda: adapters)
    make_user(db, "admin@example.com", UserRole.admin)
    admin = login(client, "admin@example.com")

    assert client.post("/api/admin/prices/refresh", headers=admin).json()["platforms"][0]["needs_review"] == 1
    review = client.get("/api/admin/prices/review", headers=admin).json()
    assert len(review) == 1 and client.get("/api/admin/prices/status", headers=admin).json()["needs_review"] == 1

    # admin says: this listing is a different product -> create it and point the match there
    other = make_catalogue_product(db, "Saffola Active Oil 1L", "Saffola", 1, "l", "Oils & Ghee")
    fixed = client.patch(
        f"/api/admin/product-matches/{review[0]['id']}", headers=admin, json={"product_id": other.id}
    ).json()
    assert fixed["method"] == "manual"
    client.post("/api/admin/prices/refresh", headers=admin)
    db.expire_all()
    assert db.scalar(select(func.count(ProductPrice.id)).where(ProductPrice.product_id == other.id)) == 1
    assert db.scalar(select(func.count(ProductPrice.id)).where(ProductPrice.product_id == saffola.id)) == 0
