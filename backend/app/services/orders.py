"""Order logic: transactional checkout, vendor-wise splitting, commission and status rules.

Checkout in one database transaction:
    1. load every product and check it can be sold
    2. decrement stock with a conditional UPDATE (safe when two customers buy the last item)
    3. create the order, one order_item per product (each stores its vendor_id = the split)
    4. create the mock payment
    5. create one commission row per vendor
If anything fails, the whole transaction is rolled back and nothing is saved.
"""

import secrets
from collections import defaultdict
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import BadRequest, Conflict, NotFound
from app.models import (
    Commission,
    Inventory,
    Order,
    OrderItem,
    OrderItemStatus,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Product,
    SettlementStatus,
    User,
    Vendor,
    VendorStatus,
)
from app.schemas import CheckoutIn

CENT = Decimal("0.01")

# Allowed item status moves. Cancel is only possible before the item ships.
ALLOWED_TRANSITIONS = {
    OrderItemStatus.pending: {OrderItemStatus.confirmed, OrderItemStatus.cancelled},
    OrderItemStatus.confirmed: {OrderItemStatus.shipped, OrderItemStatus.cancelled},
    OrderItemStatus.shipped: {OrderItemStatus.delivered},
    OrderItemStatus.delivered: set(),
    OrderItemStatus.cancelled: set(),
}


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def split_commission(gross: Decimal, rate: Decimal) -> tuple[Decimal, Decimal]:
    """Return (commission, payout). commission = gross x rate / 100, rounded to 2 decimals."""
    commission = money(gross * rate / Decimal(100))
    return commission, money(gross - commission)


def _merge_cart(body: CheckoutIn) -> dict[int, int]:
    """Same product twice in the cart -> one line with the summed quantity."""
    merged: dict[int, int] = defaultdict(int)
    for item in body.items:
        merged[item.product_id] += item.quantity
    return dict(merged)


def _load_sellable_product(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise NotFound(f"Product {product_id} is not available", "PRODUCT_NOT_FOUND")
    if product.vendor is None or product.price is None or product.inventory is None:
        raise BadRequest(f"'{product.name}' is not sold in our marketplace", "NOT_SELLABLE")
    if product.vendor.status != VendorStatus.approved:
        raise BadRequest(f"'{product.name}' is not available right now", "VENDOR_NOT_ACTIVE")
    return product


def _reserve_stock(db: Session, product: Product, quantity: int) -> None:
    """Atomic 'decrement only if enough stock'. 0 rows updated = someone else got there first."""
    result = db.execute(
        update(Inventory)
        .where(Inventory.product_id == product.id, Inventory.quantity >= quantity)
        .values(quantity=Inventory.quantity - quantity)
    )
    if result.rowcount == 0:
        available = db.scalar(select(Inventory.quantity).where(Inventory.product_id == product.id)) or 0
        raise Conflict(f"Only {available} left of '{product.name}' (you asked for {quantity})", "OUT_OF_STOCK")


def _create_payment(order: Order, method: PaymentMethod) -> Payment:
    """Mock payment: Mock UPI is paid instantly; COD is paid when the order is completed."""
    if method == PaymentMethod.mock_upi:
        return Payment(
            method=method,
            amount=order.total,
            status=PaymentStatus.paid,
            transaction_ref=f"MOCKUPI-{secrets.token_hex(6).upper()}",
        )
    return Payment(method=method, amount=order.total, status=PaymentStatus.pending)


def _create_commissions(order: Order) -> list[Commission]:
    """One commission row per vendor in the order (this is the settlement record)."""
    gross_by_vendor: dict[int, Decimal] = defaultdict(Decimal)
    vendors: dict[int, Vendor] = {}
    for item in order.items:
        # Use item.vendor.id, not item.vendor_id: the FK column is only filled in at flush time.
        gross_by_vendor[item.vendor.id] += item.line_total
        vendors[item.vendor.id] = item.vendor
    rows = []
    for vendor_id, gross in gross_by_vendor.items():
        rate = vendors[vendor_id].commission_rate
        commission, payout = split_commission(gross, rate)
        rows.append(
            Commission(
                vendor_id=vendor_id,
                gross_amount=money(gross),
                commission_rate=rate,
                commission_amount=commission,
                vendor_payout=payout,
            )
        )
    return rows


def checkout(db: Session, customer: User, body: CheckoutIn) -> Order:
    try:
        order = Order(
            customer_id=customer.id,
            shipping_address=body.shipping_address.strip(),
            subtotal=Decimal(0),
            total=Decimal(0),
        )
        for product_id, quantity in _merge_cart(body).items():
            product = _load_sellable_product(db, product_id)
            _reserve_stock(db, product, quantity)
            order.items.append(
                OrderItem(
                    product=product,
                    vendor=product.vendor,
                    quantity=quantity,
                    unit_price=product.price,
                    line_total=money(product.price * quantity),
                )
            )
        order.subtotal = money(sum((i.line_total for i in order.items), Decimal(0)))
        order.total = order.subtotal  # marketplace delivery is free in this demo
        order.payment = _create_payment(order, body.payment_method)
        order.commissions = _create_commissions(order)
        db.add(order)
        db.commit()
    except Exception:
        db.rollback()  # nothing from this checkout is saved
        raise
    db.refresh(order)
    return order


# ---------- Status updates ----------


def recompute_order_status(order: Order) -> None:
    """Order status follows its items: all delivered -> completed, any shipped -> partially_shipped."""
    live = [i for i in order.items if i.status != OrderItemStatus.cancelled]
    if not live:
        order.status = OrderStatus.cancelled
    elif all(i.status == OrderItemStatus.delivered for i in live):
        order.status = OrderStatus.completed
    elif any(i.status in (OrderItemStatus.shipped, OrderItemStatus.delivered) for i in live):
        order.status = OrderStatus.partially_shipped
    else:
        order.status = OrderStatus.placed

    payment = order.payment
    if payment and payment.method == PaymentMethod.cod and order.status == OrderStatus.completed:
        payment.status = PaymentStatus.paid  # cash collected on delivery


def _recompute_vendor_commission(db: Session, order: Order, vendor_id: int) -> None:
    """After a cancellation, the vendor's commission only counts items that were not cancelled."""
    row = db.scalar(select(Commission).where(Commission.order_id == order.id, Commission.vendor_id == vendor_id))
    if row is None or row.settlement_status == SettlementStatus.settled:
        return
    gross = sum(
        (i.line_total for i in order.items if i.vendor_id == vendor_id and i.status != OrderItemStatus.cancelled),
        Decimal(0),
    )
    row.gross_amount = money(gross)
    row.commission_amount, row.vendor_payout = split_commission(gross, row.commission_rate)


def update_item_status(db: Session, vendor: Vendor, item_id: int, new_status: OrderItemStatus) -> OrderItem:
    # Ownership is part of the query: another vendor's item is simply "not found".
    item = db.scalar(select(OrderItem).where(OrderItem.id == item_id, OrderItem.vendor_id == vendor.id))
    if item is None:
        raise NotFound("Order item not found", "ORDER_ITEM_NOT_FOUND")
    if new_status not in ALLOWED_TRANSITIONS[item.status]:
        raise BadRequest(
            f"Cannot change status from {item.status.value} to {new_status.value}", "INVALID_STATUS_TRANSITION"
        )

    item.status = new_status
    if new_status == OrderItemStatus.cancelled:
        db.execute(
            update(Inventory)
            .where(Inventory.product_id == item.product_id)
            .values(quantity=Inventory.quantity + item.quantity)
        )  # restore stock
        _recompute_vendor_commission(db, item.order, vendor.id)
    recompute_order_status(item.order)
    db.commit()
    db.refresh(item)
    return item


# ---------- Settlement ----------


def settle_vendor(db: Session, vendor_id: int) -> int:
    """Mark all pending commission rows of a vendor as settled (real life: a bank payout)."""
    rows = db.scalars(
        select(Commission).where(
            Commission.vendor_id == vendor_id, Commission.settlement_status == SettlementStatus.pending
        )
    ).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        row.settlement_status = SettlementStatus.settled
        row.settled_at = now
    db.commit()
    return len(rows)
