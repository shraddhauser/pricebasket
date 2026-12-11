# Database Design

PriceBasket keeps two "worlds" in one database:

- **Marketplace** — our own vendors selling to customers.
- **Price intelligence** — what Blinkit, Zepto and Swiggy Instamart charge.

`products` is shared between them: a marketplace product (for example *Amul Milk 500ml*
sold by FreshFarm Dairy) can also have external platform prices. A product with
`vendor_id = NULL` is **catalogue-only**: it exists only for price comparison.

The same SQLAlchemy models run on **SQLite** locally and **PostgreSQL (Supabase)** when
deployed — only `DATABASE_URL` changes. Tables are created on startup with
`Base.metadata.create_all` (Alembic migrations are future work).

## ER diagram

```mermaid
erDiagram
    USERS ||--o| VENDORS : "has store"
    USERS ||--o{ ORDERS : places
    VENDORS ||--o{ PRODUCTS : lists
    CATEGORIES ||--o{ PRODUCTS : groups
    PRODUCTS ||--o| INVENTORY : "stock (1:1)"
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : "ordered as"
    VENDORS ||--o{ ORDER_ITEMS : fulfils
    ORDERS ||--o| PAYMENTS : "paid by"
    ORDERS ||--o{ COMMISSIONS : "split into"
    VENDORS ||--o{ COMMISSIONS : earns
    PLATFORMS ||--o{ PRODUCT_PRICES : reports
    PRODUCTS ||--o{ PRODUCT_PRICES : "priced at"
    PLATFORMS ||--o{ PRODUCT_MATCHES : "listing on"
    PRODUCTS ||--o{ PRODUCT_MATCHES : "matched to"

    USERS {
        int id PK
        string name
        string email UK
        string password_hash
        enum role "customer | vendor | admin"
        bool is_active
        datetime created_at
    }
    VENDORS {
        int id PK
        int user_id FK,UK
        string store_name UK
        string gstin "optional"
        string phone
        enum status "pending | approved | rejected"
        numeric commission_rate "default 10.00"
        datetime created_at
    }
    CATEGORIES {
        int id PK
        string name UK
        string slug UK
    }
    PRODUCTS {
        int id PK
        string name
        string brand
        numeric quantity_value
        enum quantity_unit "g | kg | ml | l | pcs"
        int category_id FK
        int vendor_id FK "NULL = catalogue-only"
        text description
        string image_url
        numeric price
        numeric mrp
        bool is_active
        datetime created_at
    }
    INVENTORY {
        int id PK
        int product_id FK,UK
        int quantity
        int low_stock_threshold
        datetime updated_at
    }
    ORDERS {
        int id PK
        int customer_id FK
        enum status "placed | partially_shipped | completed | cancelled"
        numeric subtotal
        numeric total
        text shipping_address
        datetime created_at
    }
    ORDER_ITEMS {
        int id PK
        int order_id FK
        int product_id FK
        int vendor_id FK
        int quantity
        numeric unit_price
        numeric line_total
        enum status "pending | confirmed | shipped | delivered | cancelled"
    }
    PAYMENTS {
        int id PK
        int order_id FK,UK
        enum method "cod | mock_upi"
        numeric amount
        enum status "pending | paid | failed"
        string transaction_ref
        datetime created_at
    }
    COMMISSIONS {
        int id PK
        int order_id FK
        int vendor_id FK
        numeric gross_amount
        numeric commission_rate
        numeric commission_amount
        numeric vendor_payout
        enum settlement_status "pending | settled"
        datetime settled_at
    }
    PLATFORMS {
        int id PK
        string name UK
        string slug UK
        string base_url
        string logo_url
        numeric delivery_fee
        bool is_active
    }
    PRODUCT_PRICES {
        int id PK
        int product_id FK
        int platform_id FK
        string platform_product_name
        string platform_product_url
        numeric price
        numeric mrp
        numeric discount_pct
        bool in_stock
        int delivery_eta_min
        string pincode
        datetime scraped_at
    }
    PRODUCT_MATCHES {
        int id PK
        int platform_id FK
        string platform_product_name
        int product_id FK
        numeric match_score
        enum method "exact | fuzzy | manual"
    }
```

## Tables (one line each)

| Table | Purpose |
|-------|---------|
| `users` | Everyone who logs in; `role` decides what they can do. One user has at most one vendor profile. |
| `vendors` | A seller's store. Only `approved` vendors can list products; `commission_rate` is per vendor (default 10%). |
| `categories` | Product groups (Dairy, Staples, Oils & Ghee, Snacks & Instant Food). |
| `products` | Every product. `vendor_id` set = sold in our marketplace; `NULL` = catalogue-only for comparison. |
| `inventory` | Stock count, 1:1 with a marketplace product; decremented at checkout, restored on cancel. |
| `orders` | One row per customer checkout, even when the cart has items from several vendors. |
| `order_items` | One row per product line. Storing `vendor_id` here is the **order split**: each vendor sees and updates only its own items. |
| `payments` | One mock payment per order (COD or Mock UPI). |
| `commissions` | One row per vendor per order: gross, commission, payout and settlement status. This is the **commission + settlement** bonus. |
| `platforms` | External quick-commerce apps (Blinkit, Zepto, Swiggy Instamart) with a demo delivery fee. |
| `product_prices` | Every observed platform price. Latest row per (product, platform) = current price; older rows = price history. |
| `product_matches` *(helper)* | Remembers which product a platform listing name was matched to, so it is matched instantly next time. Score 70–84 = needs admin review. |

## Key rules enforced in code

- **Money is `Numeric(10,2)`, never float** — floats cannot represent ₹0.10 exactly.
- Enums are stored as plain strings (portable across SQLite and Postgres).
- `price <= mrp`, `quantity >= 0`, email format and enum values are validated by Pydantic schemas.
- **Checkout runs in one transaction**: check stock for every item → decrement inventory →
  create order, order items, payment, commissions. If any item is short, nothing is saved
  and the API returns HTTP 409 naming the item.
- Deleting a product that has orders sets `is_active = false` (soft delete) so order history stays intact.
- Index on `product_prices (product_id, platform_id, scraped_at)` makes "latest price per platform" and
  price history fast.

## Seed data (`python -m scripts.seed`)

- 1 admin, 1 customer, 3 vendors — 2 approved (*Sharma Kirana Store*, *FreshFarm Dairy*) and
  1 pending (*Green Valley Organics*). Passwords come from `SEED_*_PASSWORD` env vars.
- 4 categories, 11 marketplace products (with inventory) across both approved vendors, plus
  8 catalogue-only products.
- 3 platforms and 54 starting prices from `data/mock_prices.json`, including the PDF's exact
  Blinkit/Zepto prices for Amul Milk, Tata Salt, Aashirvaad Atta, Fortune Oil and Maggi.
- The script is idempotent: every row is looked up by a unique key before it is created.
