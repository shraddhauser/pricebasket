"""SQLAlchemy models: the 11 assessment tables plus one helper table.

Two "worlds" share one database:
- Marketplace: users, vendors, categories, products, inventory, orders,
  order_items, payments, commissions.
- Price intelligence: platforms, product_prices (+ product_matches helper).

`products` is shared: a marketplace product can also have external platform prices.
Money is always Numeric(10, 2), never float.
"""
import enum
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

Money = Numeric(10, 2)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def str_enum(enum_cls):
    """Store enums as plain strings (portable across SQLite and Postgres)."""
    return Enum(enum_cls, native_enum=False, length=30, values_callable=lambda e: [m.value for m in e])


# ---------- Enums ----------


class UserRole(str, enum.Enum):
    customer = "customer"
    vendor = "vendor"
    admin = "admin"


class VendorStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class QuantityUnit(str, enum.Enum):
    g = "g"
    kg = "kg"
    ml = "ml"
    l = "l"  # noqa: E741
    pcs = "pcs"


class OrderStatus(str, enum.Enum):
    placed = "placed"
    partially_shipped = "partially_shipped"
    completed = "completed"
    cancelled = "cancelled"


class OrderItemStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"


class PaymentMethod(str, enum.Enum):
    cod = "cod"
    mock_upi = "mock_upi"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    paid = "paid"
    failed = "failed"


class SettlementStatus(str, enum.Enum):
    pending = "pending"
    settled = "settled"


class MatchMethod(str, enum.Enum):
    exact = "exact"
    fuzzy = "fuzzy"
    manual = "manual"


# ---------- Marketplace ----------


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole), default=UserRole.customer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    vendor: Mapped["Vendor | None"] = relationship(back_populates="user", uselist=False)
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    store_name: Mapped[str] = mapped_column(String(150), unique=True)
    gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    phone: Mapped[str] = mapped_column(String(15))
    status: Mapped[VendorStatus] = mapped_column(str_enum(VendorStatus), default=VendorStatus.pending)
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("10.00"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="vendor")
    products: Mapped[list["Product"]] = relationship(back_populates="vendor")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(Base):
    """A product. vendor_id NULL = catalogue-only product (exists only for price comparison)."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand: Mapped[str] = mapped_column(String(80))
    quantity_value: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    quantity_unit: Mapped[QuantityUnit] = mapped_column(str_enum(QuantityUnit))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)  # NULL for catalogue-only
    mrp: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    category: Mapped[Category] = relationship(back_populates="products")
    vendor: Mapped[Vendor | None] = relationship(back_populates="products")
    inventory: Mapped["Inventory | None"] = relationship(
        back_populates="product", uselist=False, cascade="all, delete-orphan"
    )
    prices: Mapped[list["ProductPrice"]] = relationship(back_populates="product")


class Inventory(Base):
    __tablename__ = "inventory"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), unique=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=5)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    product: Mapped[Product] = relationship(back_populates="inventory")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[OrderStatus] = mapped_column(str_enum(OrderStatus), default=OrderStatus.placed)
    subtotal: Mapped[Decimal] = mapped_column(Money)
    total: Mapped[Decimal] = mapped_column(Money)
    shipping_address: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    customer: Mapped[User] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    payment: Mapped["Payment | None"] = relationship(back_populates="order", uselist=False)
    commissions: Mapped[list["Commission"]] = relationship(back_populates="order")


class OrderItem(Base):
    """One line of an order. Storing vendor_id here is what splits an order by vendor."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    line_total: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[OrderItemStatus] = mapped_column(str_enum(OrderItemStatus), default=OrderItemStatus.pending)

    order: Mapped[Order] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()
    vendor: Mapped[Vendor] = relationship()


class Payment(Base):
    """Mock payment only (COD or 'Mock UPI')."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    method: Mapped[PaymentMethod] = mapped_column(str_enum(PaymentMethod))
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[PaymentStatus] = mapped_column(str_enum(PaymentStatus), default=PaymentStatus.pending)
    transaction_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    order: Mapped[Order] = relationship(back_populates="payment")


class Commission(Base):
    """One row per vendor per order: the platform's cut and the vendor's payout."""

    __tablename__ = "commissions"
    __table_args__ = (UniqueConstraint("order_id", "vendor_id", name="uq_commission_order_vendor"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    gross_amount: Mapped[Decimal] = mapped_column(Money)
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    commission_amount: Mapped[Decimal] = mapped_column(Money)
    vendor_payout: Mapped[Decimal] = mapped_column(Money)
    settlement_status: Mapped[SettlementStatus] = mapped_column(
        str_enum(SettlementStatus), default=SettlementStatus.pending
    )
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped[Order] = relationship(back_populates="commissions")
    vendor: Mapped[Vendor] = relationship()


# ---------- Price intelligence ----------


class Platform(Base):
    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    slug: Mapped[str] = mapped_column(String(50), unique=True)
    base_url: Mapped[str] = mapped_column(String(200))
    logo_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    delivery_fee: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    prices: Mapped[list["ProductPrice"]] = relationship(back_populates="platform")


class ProductPrice(Base):
    """One observed price. Latest row per (product, platform) = current price; older rows = history."""

    __tablename__ = "product_prices"
    __table_args__ = (Index("ix_prices_product_platform_time", "product_id", "platform_id", "scraped_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    platform_id: Mapped[int] = mapped_column(ForeignKey("platforms.id"))
    platform_product_name: Mapped[str] = mapped_column(String(250))
    platform_product_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    price: Mapped[Decimal] = mapped_column(Money)
    mrp: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    discount_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
    delivery_eta_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    product: Mapped[Product] = relationship(back_populates="prices")
    platform: Mapped[Platform] = relationship(back_populates="prices")


class ProductMatch(Base):
    """Helper table: remembers which product a platform listing was matched to.

    Score >= 85 is an automatic match; 70-84 is stored with method=fuzzy and
    needs admin review (prices are not saved until an admin confirms it).
    """

    __tablename__ = "product_matches"
    __table_args__ = (
        UniqueConstraint("platform_id", "platform_product_name", name="uq_match_platform_listing"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    platform_id: Mapped[int] = mapped_column(ForeignKey("platforms.id"))
    platform_product_name: Mapped[str] = mapped_column(String(250))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    match_score: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    method: Mapped[MatchMethod] = mapped_column(str_enum(MatchMethod))

    platform: Mapped[Platform] = relationship()
    product: Mapped[Product] = relationship()
