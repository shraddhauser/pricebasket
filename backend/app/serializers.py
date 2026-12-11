"""Turn ORM objects into response dicts (keeps routers short and responses consistent)."""

from decimal import Decimal

from app.models import Commission, Order, OrderItem, Product


def discount_pct(price: Decimal | None, mrp: Decimal | None) -> Decimal | None:
    if price is None or not mrp:
        return None
    return ((mrp - price) / mrp * 100).quantize(Decimal("0.1"))


def product_out(p: Product) -> dict:
    stock = p.inventory.quantity if p.inventory else None
    return {
        "id": p.id,
        "name": p.name,
        "brand": p.brand,
        "quantity_value": p.quantity_value,
        "quantity_unit": p.quantity_unit,
        "category": p.category,
        "vendor": {"id": p.vendor.id, "store_name": p.vendor.store_name} if p.vendor else None,
        "description": p.description,
        "image_url": p.image_url,
        "price": p.price,
        "mrp": p.mrp,
        "discount_pct": discount_pct(p.price, p.mrp),
        "stock": stock,
        "in_stock": bool(stock and stock > 0),
        "is_active": p.is_active,
        "created_at": p.created_at,
    }


def order_item_out(i: OrderItem) -> dict:
    return {
        "id": i.id,
        "product_id": i.product_id,
        "product_name": i.product.name,
        "image_url": i.product.image_url,
        "vendor_id": i.vendor_id,
        "vendor_name": i.vendor.store_name,
        "quantity": i.quantity,
        "unit_price": i.unit_price,
        "line_total": i.line_total,
        "status": i.status,
    }


def commission_out(c: Commission) -> dict:
    return {
        "vendor_id": c.vendor_id,
        "vendor_name": c.vendor.store_name,
        "gross_amount": c.gross_amount,
        "commission_rate": c.commission_rate,
        "commission_amount": c.commission_amount,
        "vendor_payout": c.vendor_payout,
        "settlement_status": c.settlement_status,
        "settled_at": c.settled_at,
    }


def order_out(o: Order, include_commissions: bool = False) -> dict:
    return {
        "id": o.id,
        "status": o.status,
        "subtotal": o.subtotal,
        "total": o.total,
        "shipping_address": o.shipping_address,
        "created_at": o.created_at,
        "customer_name": o.customer.name,
        "items": [order_item_out(i) for i in o.items],
        "payment": o.payment,
        "commissions": [commission_out(c) for c in o.commissions] if include_commissions else None,
    }


def vendor_order_item_out(i: OrderItem) -> dict:
    return {
        **order_item_out(i),
        "order_id": i.order_id,
        "order_created_at": i.order.created_at,
        "customer_name": i.order.customer.name,
        "shipping_address": i.order.shipping_address,
    }
