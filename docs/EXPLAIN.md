# Explanation Pack

A talk track for each task, the files that matter most, a 10-minute demo script and answers
to the questions a reviewer is likely to ask.

---

## Task 1 — Price comparison (35 marks)

**2-minute talk track**

> "The home page compares one grocery item across Blinkit, Zepto and Swiggy Instamart. Every data
> source is an *adapter* with the same `search(query, pincode)` method that returns `RawListing`
> objects, so the rest of the system doesn't care where data comes from. Today a mock adapter serves
> realistic data and moves prices ±1–3% each run; the Blinkit and Zepto adapters are written with
> Playwright but switched off, because those platforms block bots and I won't bypass Cloudflare or
> CAPTCHAs. I proved the scraping techniques on toscrape.com, which exists for practice.
>
> Every 30 minutes APScheduler runs the pipeline: search → validate → **match** → save. Matching is
> the hard part: 'Amul Taaza Toned Milk 500 ml' and 'Amul Milk 500ml Pouch' are the same product.
> I normalise the names, extract the quantity in base units, require the same brand and quantity,
> then fuzzy-match the names. 85+ is a match, 70–84 goes to an admin review queue, below 70 creates
> a new product. Decisions are remembered so each listing is matched once.
>
> Every price is a new row, so the newest row is the current price and older rows are history. The
> compare API finds the cheapest *in-stock* price, gives ties the same badge, and flags prices older
> than two refresh intervals as 'may be outdated'."

**Files**
1. `backend/app/scraping/matcher.py` — the 4-step matcher
2. `backend/app/scraping/pipeline.py` — refresh run, per-platform isolation, remembered matches
3. `backend/app/services/pricing.py` — lowest / tie / stale rules, filters, sorting
4. `backend/app/scraping/base.py` — retries, rate limiting, 403/CAPTCHA stop, Playwright JSON capture
5. `frontend/src/pages/ComparePage.jsx` — the UI

## Task 2 — Marketplace (30 marks)

**2-minute talk track**

> "Three roles. Customers browse, add to a cart stored in the browser, and check out. Vendors sign
> up and wait for admin approval; until then every vendor route returns 403 'awaiting approval'.
> Approved vendors manage products, price, MRP and stock, see only *their* order items and move them
> through pending → confirmed → shipped → delivered.
>
> The bonus is order splitting: one checkout creates **one order**, and each order item stores its
> `vendor_id`. Then I create **one commission row per vendor**: gross × rate ÷ 100, payout = gross −
> commission. Example: ₹500 from A at 10% and ₹300 from B at 8% → A gets ₹450, B ₹276, we earn ₹74.
> That exact case is a unit test. The order status follows the items: all delivered → completed,
> some shipped → partially shipped. The admin settlement page lists pending payouts and 'Mark
> settled' records the payout date."

**Files**
1. `backend/app/services/orders.py` — checkout transaction, split, commission, status rules
2. `backend/app/routers/vendor.py` — ownership checks in every query
3. `backend/app/routers/admin.py` — approval, categories, settlements
4. `frontend/src/context/CartContext.jsx` — cart grouped by vendor
5. `frontend/src/pages/VendorDashboard.jsx`

## Task 3 — Backend and database (15 marks)

**2-minute talk track**

> "Eleven tables plus one helper. Two worlds share the `products` table: marketplace products have a
> vendor, catalogue-only products exist just for price comparison, and a marketplace product can also
> have platform prices. Money is `Numeric(10,2)`. Enums are stored as strings so the same models run
> on SQLite locally and Postgres on Supabase — only `DATABASE_URL` changes.
>
> FastAPI with Pydantic for validation. Auth is JWT: the token holds the user id and role, signed with
> a secret, and `require_role` / `get_approved_vendor` dependencies guard routes. Every error has one
> shape, `{detail, code}`, from global handlers, so no stack trace ever reaches a user. Checkout is a
> single transaction with an atomic stock decrement; if anything is short we roll back and return 409."

**Files**
1. `backend/app/models.py`
2. `backend/app/schemas.py`
3. `backend/app/deps.py` + `backend/app/security.py`
4. `backend/app/errors.py`
5. `docs/DATABASE.md` (ER diagram)

## Task 4 — AI + GitHub (10 marks)

**Talk track**

> "I wrote a phase-by-phase plan first and built with Claude Code one phase at a time. The AI wrote
> most of the code; my job was to direct it, test it and catch its mistakes. `docs/AI_USAGE.md` logs
> every phase. Real bugs we caught: commissions were grouped under one vendor because the foreign key
> isn't set until SQLAlchemy flushes — the 2-vendor test caught it; a status dropdown showed
> 'cancelled' after confirming an order; a test assertion ended in `or True` so it could never fail.
> Secrets live only in `.env` files and hosting dashboards; `.gitignore` was the first commit and I
> scanned the whole history before publishing."

**Files:** `docs/AI_USAGE.md`, `.gitignore`, `backend/.env.example`, `render.yaml`, `git log --oneline`

---

## 10-minute demo script

Run the seed on a fresh database right before the demo: the values below are the seeded (PDF) prices,
and each refresh moves them slightly.

1. **Compare page** (2 min) — search "salt": Zepto's ₹26 is out of stock so it is *not* the cheapest;
   Blinkit and Instamart tie at ₹28. Search "maggi": tie badges. Filter Zepto only, in-stock only, sort high→low.
   Hover "Updated x min ago" for the exact time.
2. **Customer order with 2 vendors** (2 min) — Shop → add Amul Butter (FreshFarm) + Tata Salt (Sharma)
   → cart shows two store groups → log in as customer → checkout with Mock UPI → "Split across 2 stores".
3. **Vendor** (1.5 min) — log in as Sharma → Orders → confirm → ship. Customer's order now shows
   "partially shipped". Earnings tab. Log in as the pending vendor → "awaiting approval".
4. **Admin** (2 min) — approve the pending vendor, set commission %; Orders tab shows the split and
   commission rows; Settlements → Mark settled.
5. **Refresh prices** (1 min) — Admin → Price Data → Refresh now: summary per platform, the review
   queue (Saffola Active Oil, score 81.5); back on Compare the timestamps say "just now".
6. **Swagger + repo** (1.5 min) — `/docs`, Authorize with a token, call `/api/compare/search?q=milk`;
   show the commit history, `pytest` (44 passing), DATA_EXTRACTION.md and AI_USAGE.md.

---

## Practice questions and answers

**Why store `vendor_id` on `order_items` instead of creating one order per vendor?**
The customer made one purchase and paid once, so it is one order with one payment. Putting
`vendor_id` on each item lets every vendor see and update only their part, and lets me compute one
commission row per vendor. Order status is derived from the items. One-order-per-vendor would split
the payment and make the customer's history confusing.

**How does your JWT know I'm an admin? What stops me editing the token?**
The token payload has `sub` (user id) and `role`, signed with HMAC-SHA256 using `JWT_SECRET`. Anyone
can *read* a JWT, but changing `role` breaks the signature, and `jwt.decode` rejects it (401). Also
`get_current_user` reloads the user from the database, so a disabled account stops working at once.

**What happens if two customers buy the last item at the same time?**
Stock is reserved with one atomic statement: `UPDATE inventory SET quantity = quantity - n WHERE
product_id = ? AND quantity >= n`. The database applies the two updates one after the other; the
second one matches 0 rows, so that checkout raises 409 and its transaction rolls back. No overselling,
no negative stock.

**How do you decide two products on different platforms are the same?**
Normalise names, extract the quantity in base units (0.5 L = 500 ml), require the same brand and the
same quantity, then `token_set_ratio` on the names: ≥ 85 match, 70–84 admin review, < 70 new product.
Decisions are stored in `product_matches`. Known weakness: a name that is a subset of another scores
100, so I'd add variant keywords or use barcodes from a data provider.

**Why not just bypass Cloudflare? How would you get real data legally?**
Bypassing protection breaks the platforms' terms and can be illegal; it is also fragile. The right
routes are an official/partner API, a licensed data provider, or polite collection where robots.txt
and terms allow it. My adapter pattern means adding a provider is one new class, no schema change.

**What happens when Blinkit's page structure changes?**
All Blinkit-specific knowledge is in `parse_item()` and two constants. I capture the page's own JSON
instead of CSS selectors, which changes less. If parsing fails, that platform shows an error in the
admin run summary, the others keep working, and the old prices get flagged "may be outdated".

**Why `Numeric` instead of `float` for money?**
Floats are binary and can't represent values like 0.1 exactly (`0.1 + 0.2 != 0.3`). With money, those
errors add up in totals and commissions. `Numeric(10,2)` + Python `Decimal` is exact, and I round
commissions with `ROUND_HALF_UP` to 2 decimals.

**Show a bug the AI made and how you fixed it.**
Commission grouping used `item.vendor_id`, which is still `None` before the session flushes, so a
2-vendor order produced one ₹800 commission row. My test expected two rows (₹450 and ₹276 payouts)
and failed; I changed the grouping to `item.vendor.id`. (`backend/app/services/orders.py`,
`_create_commissions`.)

**How would you turn this into a mobile app?**
The backend is already a stateless JSON API with JWT, so a React Native app (Expo) can reuse every
endpoint; I'd store the token in secure storage instead of localStorage. A quicker step is making the
responsive site an installable PWA.

---

## If asked to change something live

Practise adding a **product rating** end to end: a `rating` column on `products` (Numeric(2,1),
nullable) in `models.py` → `rating` in `VendorProductIn` / `ProductOut` in `schemas.py` → include it in
`serializers.product_out` → a field in the vendor product form and a ★ on the shop card → a test.

## Stretch features (30-second talk track)

"On top of the four tasks I built the three stretch items. **Basket comparison**: add a whole list
and see the total on each app *including its delivery fee*. The cheapest item prices do not always
make the cheapest basket, because Instamart's ₹35 fee can cancel out ₹1 cheaper items. An app that is
missing an item cannot win. **Price trend**: a small chart per product from the stored price history.
**PWA**: it installs like an app and the last comparison opens offline. The frontend is live on GitHub
Pages; because Pages is static-only, it runs in a clearly labelled demo mode on a snapshot exported
from the real backend code, and switches to the full app as soon as a backend URL is configured."

Key files: `backend/app/services/pricing.py` (`basket_totals`), `frontend/src/pages/BasketPage.jsx`,
`frontend/src/components/PriceHistoryChart.jsx`, `frontend/public/sw.js`,
`.github/workflows/pages.yml`, `frontend/src/api/demo.js`.
