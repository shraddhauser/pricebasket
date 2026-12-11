"""Basket comparison tests: per-platform totals with delivery fee, missing items, cheapest rule, history seed."""

from datetime import datetime, timezone
from decimal import Decimal

from scripts.seed import simulated_history
from tests.test_compare import add_price, make_catalogue_product, make_platforms


def setup_basket(db):
    p = make_platforms(db)  # every platform: delivery fee 25
    p["zepto"].delivery_fee = Decimal(30)
    db.commit()
    milk = make_catalogue_product(db, "Amul Milk 500ml", "Amul", 500, "ml")
    salt = make_catalogue_product(db, "Tata Salt 1kg", "Tata", 1, "kg", "Staples")
    add_price(db, milk, p["blinkit"], 28)
    add_price(db, milk, p["zepto"], 27)
    add_price(db, milk, p["instamart"], 29)
    add_price(db, salt, p["blinkit"], 28, age_minutes=60)  # older row: must be ignored
    add_price(db, salt, p["blinkit"], 30)
    add_price(db, salt, p["zepto"], 26, in_stock=False)
    add_price(db, salt, p["instamart"], 28)
    return milk, salt


def test_basket_totals_include_delivery_fee_and_quantity(client, db):
    milk, salt = setup_basket(db)
    r = client.post(
        "/api/compare/basket", json={"items": [{"product_id": milk.id, "quantity": 2}, {"product_id": salt.id}]}
    )
    assert r.status_code == 200
    body = r.json()
    by_slug = {row["platform_slug"]: row for row in body["platforms"]}
    assert by_slug["blinkit"]["items_total"] == 86  # 2*28 + 30 (latest salt price)
    assert by_slug["blinkit"]["grand_total"] == 111  # + 25 delivery
    assert by_slug["instamart"]["grand_total"] == 2 * 29 + 28 + 25  # 111: a tie
    assert by_slug["blinkit"]["is_cheapest"] and by_slug["instamart"]["is_cheapest"]
    assert body["cheapest_total"] == 111
    assert body["savings_vs_costliest"] == 0


def test_out_of_stock_item_makes_platform_incomplete(client, db):
    milk, salt = setup_basket(db)
    body = client.post("/api/compare/basket", json={"items": [{"product_id": milk.id}, {"product_id": salt.id}]}).json()
    zepto = next(row for row in body["platforms"] if row["platform_slug"] == "zepto")
    assert zepto["is_complete"] is False and zepto["is_cheapest"] is False
    assert zepto["missing"] == ["Tata Salt 1kg"]
    assert zepto["grand_total"] == 27 + 30  # only what it has, plus its delivery fee
    assert body["platforms"][-1]["platform_slug"] == "zepto"  # incomplete platforms listed last


def test_duplicate_lines_merge_and_unknown_ids_reported(client, db):
    milk, _ = setup_basket(db)
    body = client.post(
        "/api/compare/basket",
        json={"items": [{"product_id": milk.id}, {"product_id": milk.id, "quantity": 2}, {"product_id": 9999}]},
    ).json()
    assert body["item_count"] == 1
    assert body["unknown_product_ids"] == [9999]
    zepto = next(row for row in body["platforms"] if row["platform_slug"] == "zepto")
    assert zepto["lines"][0]["quantity"] == 3 and zepto["items_total"] == 81


def test_basket_validation(client, db):
    assert client.post("/api/compare/basket", json={"items": []}).status_code == 422
    assert client.post("/api/compare/basket", json={"items": [{"product_id": 1, "quantity": 0}]}).status_code == 422
    assert client.post("/api/compare/basket", json={"items": [{"product_id": 1, "quantity": 21}]}).status_code == 422


def test_simulated_history_is_deterministic_and_capped_at_mrp():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    first = simulated_history(Decimal(28), Decimal(30), "amul:blinkit", now)
    second = simulated_history(Decimal(28), Decimal(30), "amul:blinkit", now)
    assert [p for _, p in first] == [p for _, p in second]
    assert len(first) == 14
    assert all(Decimal(1) <= price <= Decimal(30) for _, price in first)
    assert [t for t, _ in first] == sorted(t for t, _ in first)
