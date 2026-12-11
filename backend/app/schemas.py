"""Pydantic request/response models. Validation rules live here.

Response models never include password or password_hash.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PlainSerializer, field_validator, model_validator

from app.models import (
    OrderItemStatus,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    QuantityUnit,
    SettlementStatus,
    UserRole,
    VendorStatus,
)

# Money is Decimal inside the app, but sent to the browser as a JSON number (e.g. 32.0).
Money = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth ----------


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Name must be at least 2 characters")
        return v

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()


class VendorRegisterIn(RegisterIn):
    store_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(pattern=r"^[6-9]\d{9}$", description="10-digit Indian mobile number")
    gstin: str | None = Field(default=None, pattern=r"^[0-9A-Z]{15}$", description="Optional 15-character GSTIN")


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole


class VendorBrief(ORMModel):
    id: int
    store_name: str
    status: VendorStatus
    commission_rate: Money


class UserOut(ORMModel):
    id: int
    name: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime
    vendor: VendorBrief | None = None


# ---------- Categories ----------


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class CategoryOut(ORMModel):
    id: int
    name: str
    slug: str


# ---------- Products ----------


class VendorPublic(ORMModel):
    id: int
    store_name: str


class ProductOut(BaseModel):
    id: int
    name: str
    brand: str
    quantity_value: Money
    quantity_unit: QuantityUnit
    category: CategoryOut
    vendor: VendorPublic | None
    description: str | None
    image_url: str | None
    price: Money | None
    mrp: Money | None
    discount_pct: Money | None
    stock: int | None
    in_stock: bool
    is_active: bool
    created_at: datetime


class ExternalPriceOut(BaseModel):
    platform: str
    platform_slug: str
    platform_product_name: str
    platform_product_url: str | None = None
    price: Money
    mrp: Money | None
    discount_pct: Money | None
    in_stock: bool
    delivery_eta_min: int | None
    delivery_fee: Money
    scraped_at: datetime
    is_lowest: bool
    is_stale: bool


class ProductDetailOut(ProductOut):
    external_prices: list[ExternalPriceOut] = []


class ProductPage(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int
    pages: int


def _check_price_vs_mrp(price, mrp):
    if price is not None and mrp is not None and price > mrp:
        raise ValueError("price cannot be higher than MRP")


class VendorProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    brand: str = Field(min_length=1, max_length=80)
    quantity_value: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    quantity_unit: QuantityUnit
    category_id: int
    description: str | None = Field(default=None, max_length=2000)
    image_url: str | None = Field(default=None, max_length=300)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    mrp: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    stock: int = Field(ge=0, le=100000)
    low_stock_threshold: int = Field(default=5, ge=0, le=10000)

    @model_validator(mode="after")
    def price_not_above_mrp(self):
        _check_price_vs_mrp(self.price, self.mrp)
        return self


class VendorProductUpdate(BaseModel):
    """All fields optional: send only what changes. price <= mrp is re-checked against stored values."""

    name: str | None = Field(default=None, min_length=2, max_length=200)
    brand: str | None = Field(default=None, min_length=1, max_length=80)
    quantity_value: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    quantity_unit: QuantityUnit | None = None
    category_id: int | None = None
    description: str | None = Field(default=None, max_length=2000)
    image_url: str | None = Field(default=None, max_length=300)
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    mrp: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    stock: int | None = Field(default=None, ge=0, le=100000)
    low_stock_threshold: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None

    @model_validator(mode="after")
    def price_not_above_mrp(self):
        _check_price_vs_mrp(self.price, self.mrp)
        return self


# ---------- Orders ----------


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=50)


class CheckoutIn(BaseModel):
    items: list[CartItemIn] = Field(min_length=1, max_length=50)
    shipping_address: str = Field(min_length=10, max_length=500)
    payment_method: PaymentMethod


class OrderItemOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    image_url: str | None
    vendor_id: int
    vendor_name: str
    quantity: int
    unit_price: Money
    line_total: Money
    status: OrderItemStatus


class PaymentOut(ORMModel):
    method: PaymentMethod
    amount: Money
    status: PaymentStatus
    transaction_ref: str | None


class CommissionOut(BaseModel):
    vendor_id: int
    vendor_name: str
    gross_amount: Money
    commission_rate: Money
    commission_amount: Money
    vendor_payout: Money
    settlement_status: SettlementStatus
    settled_at: datetime | None


class OrderOut(BaseModel):
    id: int
    status: OrderStatus
    subtotal: Money
    total: Money
    shipping_address: str
    created_at: datetime
    customer_name: str | None = None
    items: list[OrderItemOut]
    payment: PaymentOut | None
    commissions: list[CommissionOut] | None = None  # filled for admin only


class VendorOrderItemOut(OrderItemOut):
    order_id: int
    order_created_at: datetime
    customer_name: str
    shipping_address: str


class ItemStatusIn(BaseModel):
    status: OrderItemStatus


class EarningsOut(BaseModel):
    store_name: str
    commission_rate: Money
    gross: Money
    commission: Money
    payout: Money
    settled: Money
    pending: Money
    orders_count: int


# ---------- Admin ----------


class AdminVendorOut(ORMModel):
    id: int
    store_name: str
    gstin: str | None
    phone: str
    status: VendorStatus
    commission_rate: Money
    created_at: datetime
    owner_name: str
    owner_email: str
    products_count: int


class AdminVendorUpdate(BaseModel):
    status: VendorStatus | None = None
    commission_rate: Decimal | None = Field(default=None, ge=0, le=50, max_digits=5, decimal_places=2)


class AdminProductUpdate(BaseModel):
    is_active: bool


class SettlementOut(BaseModel):
    vendor_id: int
    store_name: str
    pending_orders: int
    pending_gross: Money
    pending_commission: Money
    pending_payout: Money
    settled_payout: Money


class StatsOut(BaseModel):
    users: int
    vendors_approved: int
    vendors_pending: int
    products_active: int
    orders: int
    gross_sales: Money
    commission_earned: Money


# ---------- Price comparison ----------


class CompareResult(BaseModel):
    product_id: int
    name: str
    brand: str
    quantity: str
    category: str
    image_url: str | None
    sold_in_marketplace: bool
    lowest_price: Money | None
    lowest_platform: str | None
    savings_vs_highest: Money | None
    prices: list[ExternalPriceOut]


class CompareResponse(BaseModel):
    query: str
    count: int
    refresh_interval_minutes: int
    last_refreshed_at: datetime | None
    results: list[CompareResult]


class PlatformOut(ORMModel):
    id: int
    name: str
    slug: str
    delivery_fee: Money


class HistoryPoint(BaseModel):
    scraped_at: datetime
    price: Money
    in_stock: bool


class HistorySeries(BaseModel):
    platform: str
    platform_slug: str
    points: list[HistoryPoint]


class BasketItemIn(BaseModel):
    product_id: int
    quantity: int = Field(1, ge=1, le=20)


class BasketIn(BaseModel):
    items: list[BasketItemIn] = Field(..., min_length=1, max_length=30)


class BasketLineOut(BaseModel):
    product_id: int
    name: str
    quantity: int
    unit_price: Money
    line_total: Money


class BasketPlatformOut(BaseModel):
    platform: str
    platform_slug: str
    delivery_fee: Money
    items_total: Money
    grand_total: Money
    available_count: int
    missing: list[str]
    is_complete: bool
    is_cheapest: bool
    lines: list[BasketLineOut]


class BasketOut(BaseModel):
    item_count: int
    unknown_product_ids: list[int]
    cheapest_total: Money | None
    savings_vs_costliest: Money | None
    platforms: list[BasketPlatformOut]


class MatchReviewOut(BaseModel):
    id: int
    platform: str
    platform_product_name: str
    match_score: Money
    method: str
    product_id: int
    product_name: str


class MatchFixIn(BaseModel):
    product_id: int
