"""Marketplace tests: checkout splitting, commission maths, stock checks, ownership, statuses, settlement."""

from decimal import Decimal

from sqlalchemy import func, select

from app.models import Commission, Inventory, Order, OrderItem, Payment, UserRole
from app.services.orders import split_commission
from tests.conftest import login, make_user
from tests.factories import make_category, make_product

ADDRESS = "12 MG Road, Kanpur, UP 208001"


def setup_two_vendors(db):
    """Vendor A (10%) sells a Rs 250 item, Vendor B (8%) sells a Rs 150 item. Matches the README example."""
    cat = make_category(db)
    vendor_a = make_user(db, "a@example.com", UserRole.vendor, store="Vendor A", commission_rate="10.00").vendor
    vendor_b = make_user(db, "b@example.com", UserRole.vendor, store="Vendor B", commission_rate="8.00").vendor
    make_user(db, "cust@example.com", UserRole.customer)
    pa = make_product(db, vendor_a.id, cat.id, "Atta Bag", "250.00", stock=10)
    pb = make_product(db, vendor_b.id, cat.id, "Ghee Tin", "150.00", stock=5)
    return vendor_a, vendor_b, pa, pb, cat


def checkout(client, headers, items, method="cod"):
    return client.post(
        "/api/orders/checkout",
        headers=headers,
        json={"items": items, "shipping_address": ADDRESS, "payment_method": method},
    )


def test_commission_maths():
    assert split_commission(Decimal("500"), Decimal("10")) == (Decimal("50.00"), Decimal("450.00"))
    assert split_commission(Decimal("300"), Decimal("8")) == (Decimal("24.00"), Decimal("276.00"))
    assert split_commission(Decimal("99.99"), Decimal("7.5")) == (Decimal("7.50"), Decimal("92.49"))


def test_checkout_with_two_vendors_splits_and_creates_two_commissions(client, db):
    va, vb, pa, pb, _ = setup_two_vendors(db)
    headers = login(client, "cust@example.com")
    # Rs 500 from A (2 x 250) + Rs 300 from B (2 x 150)
    res = checkout(
        client, headers, [{"product_id": pa.id, "quantity": 2}, {"product_id": pb.id, "quantity": 2}], method="mock_upi"
    )
    assert res.status_code == 201, res.text
    order = res.json()
    assert order["total"] == 800.0 and order["status"] == "placed"
    assert {i["vendor_name"] for i in order["items"]} == {"Vendor A", "Vendor B"}
    assert order["payment"]["status"] == "paid" and order["payment"]["transaction_ref"].startswith("MOCKUPI-")

    rows = {c.vendor_id: c for c in db.scalars(select(Commission)).all()}
    assert len(rows) == 2
    assert (rows[va.id].gross_amount, rows[va.id].commission_amount, rows[va.id].vendor_payout) == (
        Decimal("500.00"),
        Decimal("50.00"),
        Decimal("450.00"),
    )
    assert (rows[vb.id].gross_amount, rows[vb.id].commission_amount, rows[vb.id].vendor_payout) == (
        Decimal("300.00"),
        Decimal("24.00"),
        Decimal("276.00"),
    )
    # platform earns 50 + 24 = 74
    assert sum(r.commission_amount for r in rows.values()) == Decimal("74.00")
    # stock decremented
    assert db.scalar(select(Inventory.quantity).where(Inventory.product_id == pa.id)) == 8


def test_out_of_stock_returns_409_and_saves_nothing(client, db):
    _, _, pa, pb, _ = setup_two_vendors(db)
    headers = login(client, "cust@example.com")
    res = checkout(client, headers, [{"product_id": pa.id, "quantity": 1}, {"product_id": pb.id, "quantity": 6}])
    assert res.status_code == 409
    assert res.json()["code"] == "OUT_OF_STOCK" and "Ghee Tin" in res.json()["detail"]

    db.expire_all()
    for model in (Order, OrderItem, Payment, Commission):
        assert db.scalar(select(func.count()).select_from(model)) == 0
    # the first item's stock was NOT decremented (rolled back)
    assert db.scalar(select(Inventory.quantity).where(Inventory.product_id == pa.id)) == 10


def test_vendor_cannot_edit_another_vendors_product(client, db):
    _, _, pa, _, _ = setup_two_vendors(db)
    headers_b = login(client, "b@example.com")
    res = client.put(f"/api/vendor/products/{pa.id}", headers=headers_b, json={"price": 1})
    assert res.status_code == 404
    res = client.delete(f"/api/vendor/products/{pa.id}", headers=headers_b)
    assert res.status_code == 404


def test_vendor_product_crud_and_price_rule(client, db):
    _, _, _, _, cat = setup_two_vendors(db)
    headers = login(client, "a@example.com")
    body = {
        "name": "Toor Dal 1kg",
        "brand": "Local",
        "quantity_value": 1,
        "quantity_unit": "kg",
        "category_id": cat.id,
        "price": 120,
        "mrp": 140,
        "stock": 9,
    }
    res = client.post("/api/vendor/products", headers=headers, json=body)
    assert res.status_code == 201 and res.json()["stock"] == 9 and res.json()["discount_pct"] == 14.3
    pid = res.json()["id"]

    assert client.post("/api/vendor/products", headers=headers, json={**body, "price": 200}).status_code == 422
    assert (
        client.put(f"/api/vendor/products/{pid}", headers=headers, json={"price": 150}).json()["code"]
        == "PRICE_ABOVE_MRP"
    )
    res = client.put(f"/api/vendor/products/{pid}", headers=headers, json={"price": 110, "stock": 4})
    assert res.json()["price"] == 110.0 and res.json()["stock"] == 4
    assert client.delete(f"/api/vendor/products/{pid}", headers=headers).status_code == 204


def test_soft_delete_when_product_has_orders(client, db):
    _, _, pa, _, _ = setup_two_vendors(db)
    checkout(client, login(client, "cust@example.com"), [{"product_id": pa.id, "quantity": 1}])
    assert client.delete(f"/api/vendor/products/{pa.id}", headers=login(client, "a@example.com")).status_code == 204
    products = client.get("/api/vendor/products", headers=login(client, "a@example.com")).json()
    assert products[0]["is_active"] is False
    assert client.get("/api/products").json()["total"] == 1  # only Vendor B's product left in the shop


def test_each_vendor_sees_only_its_items_and_status_flow(client, db):
    _, _, pa, pb, _ = setup_two_vendors(db)
    cust = login(client, "cust@example.com")
    order = checkout(client, cust, [{"product_id": pa.id, "quantity": 1}, {"product_id": pb.id, "quantity": 1}]).json()

    ha, hb = login(client, "a@example.com"), login(client, "b@example.com")
    items_a = client.get("/api/vendor/orders", headers=ha).json()
    assert len(items_a) == 1 and items_a[0]["product_name"] == "Atta Bag"
    item_a, item_b = items_a[0]["id"], client.get("/api/vendor/orders", headers=hb).json()[0]["id"]

    # Vendor B cannot touch Vendor A's item
    assert (
        client.patch(f"/api/vendor/order-items/{item_a}/status", headers=hb, json={"status": "confirmed"}).status_code
        == 404
    )
    # skipping a step is not allowed
    res = client.patch(f"/api/vendor/order-items/{item_a}/status", headers=ha, json={"status": "delivered"})
    assert res.status_code == 400 and res.json()["code"] == "INVALID_STATUS_TRANSITION"

    for status in ("confirmed", "shipped"):
        client.patch(f"/api/vendor/order-items/{item_a}/status", headers=ha, json={"status": status})
    assert client.get("/api/orders/me", headers=cust).json()[0]["status"] == "partially_shipped"

    client.patch(f"/api/vendor/order-items/{item_a}/status", headers=ha, json={"status": "delivered"})
    for status in ("confirmed", "shipped", "delivered"):
        client.patch(f"/api/vendor/order-items/{item_b}/status", headers=hb, json={"status": status})
    final = client.get("/api/orders/me", headers=cust).json()[0]
    assert final["id"] == order["id"] and final["status"] == "completed"
    assert final["payment"]["status"] == "paid"  # COD collected on delivery


def test_cancel_restores_stock_and_adjusts_commission(client, db):
    va, _, pa, pb, _ = setup_two_vendors(db)
    checkout(
        client,
        login(client, "cust@example.com"),
        [{"product_id": pa.id, "quantity": 3}, {"product_id": pb.id, "quantity": 1}],
    )
    ha = login(client, "a@example.com")
    item_a = client.get("/api/vendor/orders", headers=ha).json()[0]["id"]
    assert (
        client.patch(f"/api/vendor/order-items/{item_a}/status", headers=ha, json={"status": "cancelled"}).status_code
        == 200
    )

    db.expire_all()
    assert db.scalar(select(Inventory.quantity).where(Inventory.product_id == pa.id)) == 10
    row = db.scalar(select(Commission).where(Commission.vendor_id == va.id))
    assert row.gross_amount == Decimal("0.00") and row.vendor_payout == Decimal("0.00")


def test_admin_vendor_approval_settlement_and_orders(client, db):
    va, vb, pa, pb, _ = setup_two_vendors(db)
    make_user(db, "admin@example.com", UserRole.admin)
    pending = make_user(db, "new@example.com", UserRole.vendor, store="New Store", status="pending").vendor
    admin = login(client, "admin@example.com")

    assert [v["store_name"] for v in client.get("/api/admin/vendors?status=pending", headers=admin).json()] == [
        "New Store"
    ]
    res = client.patch(
        f"/api/admin/vendors/{pending.id}", headers=admin, json={"status": "approved", "commission_rate": 12.5}
    )
    assert res.json()["status"] == "approved" and res.json()["commission_rate"] == 12.5

    checkout(
        client,
        login(client, "cust@example.com"),
        [{"product_id": pa.id, "quantity": 2}, {"product_id": pb.id, "quantity": 2}],
    )
    orders = client.get("/api/admin/orders", headers=admin).json()
    assert len(orders[0]["commissions"]) == 2

    settlements = {s["store_name"]: s for s in client.get("/api/admin/settlements", headers=admin).json()}
    assert settlements["Vendor A"]["pending_payout"] == 450.0 and settlements["Vendor B"]["pending_payout"] == 276.0
    assert client.post(f"/api/admin/settlements/{va.id}/settle", headers=admin).json()["settled_rows"] == 1
    settlements = {s["store_name"]: s for s in client.get("/api/admin/settlements", headers=admin).json()}
    assert settlements["Vendor A"]["pending_payout"] == 0 and settlements["Vendor A"]["settled_payout"] == 450.0

    earnings = client.get("/api/vendor/earnings", headers=login(client, "a@example.com")).json()
    assert earnings["settled"] == 450.0 and earnings["pending"] == 0
    stats = client.get("/api/admin/stats", headers=admin).json()
    assert stats["gross_sales"] == 800.0 and stats["commission_earned"] == 74.0


def test_admin_categories_crud(client, db):
    make_user(db, "admin@example.com", UserRole.admin)
    admin = login(client, "admin@example.com")
    res = client.post("/api/admin/categories", headers=admin, json={"name": "Beverages"})
    assert res.status_code == 201 and res.json()["slug"] == "beverages"
    assert client.post("/api/admin/categories", headers=admin, json={"name": "beverages"}).status_code == 409
    cid = res.json()["id"]
    assert (
        client.put(f"/api/admin/categories/{cid}", headers=admin, json={"name": "Cold Drinks"}).json()["slug"]
        == "cold-drinks"
    )
    assert client.delete(f"/api/admin/categories/{cid}", headers=admin).status_code == 204


def test_public_listing_search_filter_sort_paginate(client, db):
    _, _, pa, pb, _ = setup_two_vendors(db)
    res = client.get("/api/products?sort=price_asc").json()
    assert [p["name"] for p in res["items"]] == ["Ghee Tin", "Atta Bag"] and res["total"] == 2
    assert client.get("/api/products?q=atta").json()["total"] == 1
    assert client.get("/api/products?min=200").json()["items"][0]["name"] == "Atta Bag"
    assert client.get("/api/products?category=dairy&page_size=1&page=2").json()["pages"] == 2
    assert client.get(f"/api/products/{pa.id}").json()["vendor"]["store_name"] == "Vendor A"
    assert client.get("/api/products/9999").status_code == 404
