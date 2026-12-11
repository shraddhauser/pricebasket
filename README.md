# PriceBasket

**Quick-commerce price comparison + multi-vendor marketplace.** See what Blinkit, Zepto and Swiggy
Instamart charge for the same grocery item, and buy from local stores in one cart that is split
by vendor, with commission and settlement handled automatically.

> Built for the B-Power Industries technical assessment (AI-powered Full-Stack Developer).
> B-Power is building an MSME e-commerce and supply-chain platform: a marketplace where local
> vendors sell, plus price intelligence on what the big quick-commerce apps charge, is directly
> relevant to that business.

![Price comparison](docs/screenshots/compare.png)

| Cart split by vendor | Vendor dashboard | Admin dashboard | Mobile |
|---|---|---|---|
| ![Cart](docs/screenshots/cart.png) | ![Vendor](docs/screenshots/vendor-dashboard.png) | ![Admin](docs/screenshots/admin-dashboard.png) | ![Mobile](docs/screenshots/compare-mobile.png) |

**Live demo (GitHub Pages):** https://shraddhauser.github.io/pricebasket/ — price comparison, basket
and price trends. GitHub Pages only serves static files, so until the backend is deployed this site
runs in *demo mode* on a snapshot of the simulated prices; login, the shop and dashboards need the
FastAPI backend (see [Deployment](#deployment)).
**Demo accounts:** credentials for the customer, vendor and admin accounts are shared in the
submission form, not in this repository.

---

## Features, mapped to the assessment

### Task 1 — Price comparison (`/`)
| Requirement | Where |
|---|---|
| Search products by name | Search bar + popular chips → `GET /api/compare/search?q=` (name, brand or category) |
| Product name and image | Result card with local product illustration |
| Prices from different platforms | One row per platform: Blinkit, Zepto, Swiggy Instamart |
| Discount and availability | MRP struck through, "% off", In stock / Out of stock tag, delivery ETA |
| Highlight the lowest price | Green **Cheapest** badge; out-of-stock prices never win; ties all get the badge; "You save ₹X" |
| Platform name + last-updated time | Platform chip + "Updated 12 min ago" (exact time on hover); "may be outdated" after 2 refresh intervals |
| Filter and sort by price | Platform checkboxes, in-stock only, price range, sort low→high / high→low / biggest savings |
| Data extraction | Adapter pipeline + matcher + APScheduler refresh; BS4 pagination and Playwright demos — see [docs/DATA_EXTRACTION.md](docs/DATA_EXTRACTION.md) |

### Stretch features
| Feature | Where |
|---|---|
| **Basket comparison** — total for a whole shopping list on each platform, delivery fee included | "Add to basket" on every result → `/basket` → `POST /api/compare/basket`. Only an app that has *every* item in stock can be "Cheapest"; missing items are listed per app |
| **Price-history mini chart** | "Price trend" on each result (and on the product page) → `GET /api/compare/products/{id}/history?days=7`. One line per platform, hover tooltip, legend and a table view |
| **Installable PWA** | `manifest.webmanifest`, icons and `sw.js`: installable from the browser, and the last comparison and basket still open offline. Only public comparison data is cached, never login, cart or order calls |
| **Live on GitHub Pages** | `.github/workflows/pages.yml` builds the frontend under `/pricebasket/`; without a backend URL it bundles a demo snapshot exported by `backend/scripts/export_demo_data.py` |

| Basket comparison | Price trend |
|---|---|
| ![Basket](docs/screenshots/basket.png) | ![Price trend](docs/screenshots/price-trend.png) |

### Task 2 — Multi-vendor marketplace
- **Customer:** shop listing (`/shop`) with search, category filter, price sort and pagination;
  product detail with "Compare on quick-commerce apps" box; cart grouped by vendor; checkout
  (COD or Mock UPI); order history with each item's store and status.
- **Vendor:** "Become a seller" registration → *awaiting approval* screen; dashboard with product
  CRUD (price, MRP, stock), own order items with status updates, earnings.
- **Admin:** overview stats, approve/reject vendors and set commission %, manage products and
  categories, all orders with their vendor split, settlements, price refresh and match review.
- **Bonus — order splitting, commission, settlement:** one order, each `order_item` stores its
  `vendor_id`; one `commissions` row per vendor per order; admin "Mark settled".

  *Example:* cart ₹500 from Vendor A (10%) + ₹300 from Vendor B (8%) → A gets **₹450**, B gets
  **₹276**, the platform earns **₹74** (this exact case is a test in `tests/test_orders.py`).

### Task 3 — Backend and database
- 11 tables exactly as required + 1 helper (`product_matches`) — see [docs/DATABASE.md](docs/DATABASE.md) (Mermaid ER diagram).
- REST API with FastAPI, Pydantic v2 validation, JWT auth with three roles, one error shape
  everywhere — see [docs/API.md](docs/API.md) or Swagger at `/docs`.
- Money is `Numeric(10,2)`; checkout is one transaction with an atomic stock decrement.

### Task 4 — AI + GitHub
- Built with Claude Code from a written phase-by-phase plan; every phase is logged with what the
  AI generated and what was found and fixed by hand: [docs/AI_USAGE.md](docs/AI_USAGE.md).
- Small Conventional Commits per phase, env-based configuration, `.env.example` files only.

---

## Architecture

```
[ React 18 + Vite + Tailwind ]   Compare | Shop, Cart, Orders | Vendor + Admin dashboards
              |  HTTPS + JWT (Axios)
              v
[ FastAPI ]  /api/auth  /api/products  /api/orders  /api/vendor  /api/admin  /api/compare
              |  SQLAlchemy 2                      ^ saves prices
              v                                    |
[ SQLite (local) / Supabase Postgres ]   [ Price pipeline: APScheduler every 30 min ]
                                           adapters -> validate -> match -> save
                                           Mock (on) | Blinkit, Zepto Playwright (off)
```

| Layer | Choice |
|---|---|
| Frontend | React 18, Vite, React Router, Tailwind CSS, Axios |
| Backend | Python 3.11+, FastAPI, Pydantic v2, Uvicorn |
| Database | SQLAlchemy 2 — SQLite locally, PostgreSQL (Supabase) deployed |
| Auth | JWT (PyJWT) + bcrypt (passlib) |
| Scraping | requests, BeautifulSoup4, Playwright, tenacity |
| Matching | rapidfuzz + regex quantity parser |
| Scheduling | APScheduler inside FastAPI |
| Tests | pytest + FastAPI TestClient (44 tests) |

```
pricebasket/
├── backend/
│   ├── app/            main, config, database, models, schemas, security, deps, errors
│   │   ├── routers/    auth, products, cart_orders, vendor, admin, compare
│   │   ├── services/   orders (checkout, split, commission), pricing (compare rules)
│   │   └── scraping/   base, mock/blinkit/zepto adapters, matcher, pipeline, scheduler
│   ├── data/mock_prices.json
│   ├── scripts/        seed, demo_bs4_pagination, demo_playwright
│   └── tests/
├── frontend/src/       api/, context/, components/, pages/
└── docs/               DATABASE, API, DATA_EXTRACTION, AI_USAGE, EXPLAIN, screenshots/
```

---

## Local setup

Requirements: Python 3.11+, Node 18+.

### 1. Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```
Edit `backend/.env`:
- `JWT_SECRET` — generate one: `python -c "import secrets;print(secrets.token_urlsafe(48))"`
- `SEED_ADMIN_PASSWORD`, `SEED_VENDOR_PASSWORD`, `SEED_CUSTOMER_PASSWORD` — any passwords (8+ chars)
  for the demo accounts.

```bash
python -m scripts.seed               # safe to run twice
uvicorn app.main:app --reload --port 8000
```
API: http://localhost:8000 · Swagger: http://localhost:8000/docs

Demo accounts created by the seed (passwords = the values you set in `.env`):
`admin@pricebasket.demo`, `customer@pricebasket.demo`, `sharma@pricebasket.demo` and
`freshfarm@pricebasket.demo` (approved vendors), `greenvalley@pricebasket.demo` (pending vendor).

### 2. Frontend
```bash
cd frontend
npm install
cp .env.example .env.local           # VITE_API_URL=http://localhost:8000
npm run dev                          # http://localhost:5173
```

### 3. Tests
```bash
cd backend
pytest
```
Covers auth and roles, checkout splitting and commission maths, out-of-stock rollback, vendor
ownership, status transitions, settlements, the matcher (including the plan's required cases),
lowest-price / tie / stale rules, pipeline failure isolation, retries and 403/CAPTCHA handling.

### 4. Scraping demos (optional, needs internet)
```bash
cd backend
python -m scripts.demo_bs4_pagination 5     # requests + BeautifulSoup + pagination
playwright install chromium
python -m scripts.demo_playwright 3         # Playwright on a JavaScript-rendered page
```
Output is saved to `backend/scripts/output/` (ignored by git).

### Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` refuses the placeholder JWT secret |
| `DATABASE_URL` | `sqlite:///./pricebasket.db` | Postgres URL in production |
| `JWT_SECRET` | — (required) | Token signing secret |
| `JWT_EXPIRE_MINUTES` | `60` | Token lifetime |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed frontends |
| `ENABLE_LIVE_SCRAPING` | `false` | Switch Blinkit/Zepto adapters on (see legal notes) |
| `ENABLE_SCHEDULER` | `true` | Run the price refresh job |
| `REFRESH_INTERVAL_MINUTES` | `30` | Refresh interval; stale after 2 intervals |
| `SCRAPE_PINCODE` | `110001` | Delivery pincode for price lookups |
| `SEED_*_PASSWORD` | — | Demo account passwords for the seed script |
| `VITE_API_URL` (frontend) | `http://localhost:8000` | Backend URL |

---

## Deployment

### Frontend on GitHub Pages (live demo)

1. Repository **Settings → Pages → Build and deployment → Source: GitHub Actions** (one-time).
2. Every push to `main` runs [`.github/workflows/pages.yml`](.github/workflows/pages.yml) and publishes
   `https://<owner>.github.io/<repo>/`. Run it by hand from the *Actions* tab the first time.
3. **Demo mode (default):** with no `VITE_API_URL` variable set, the job seeds a throw-away SQLite
   database (random passwords created inside the job), exports the comparison data with
   `python -m scripts.export_demo_data`, and the site serves compare, basket and price trends from it.
4. **Full app:** deploy the backend (below), then add the repository *variable* (not a secret — it is a
   public URL) **Settings → Secrets and variables → Actions → Variables → `VITE_API_URL` =
   `https://<render-url>`**, add `https://<owner>.github.io` to Render's `CORS_ORIGINS`, and re-run the
   workflow. Refreshing deep links such as `/pricebasket/basket` works through a copied `404.html`.

### Backend (and the alternative Vercel frontend)

Backend on Render, frontend on Vercel or GitHub Pages, database on Supabase. **Secrets are set only in those
dashboards**, never in the repository. Live URLs are added here once deployed.

1. **Supabase** — create a project → *Connect* → copy the **Session pooler** connection string
   (`postgresql://...:5432/postgres`). Paste it only into Render's `DATABASE_URL`.
2. **Render** — *New → Blueprint* → select this repo (uses [`render.yaml`](render.yaml)). Fill in the
   secret values it asks for (`DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS`, `SEED_*_PASSWORD`).
   The start command runs the idempotent seed before the API starts (the free plan has no Shell).
   Check `https://<render-url>/api/health` and `/docs`.
3. **Vercel** — *Add New → Project* → this repo, **Root Directory `frontend`** (Vite is detected;
   [`frontend/vercel.json`](frontend/vercel.json) makes page refreshes on `/shop`, `/admin`... work).
   Set `VITE_API_URL=https://<render-url>` and deploy.
4. Put the Vercel URL into Render's `CORS_ORIGINS` and redeploy the API.
5. Smoke test in an incognito window with all three roles.

Notes: the free Render instance sleeps when idle (first request takes ~30 s). The API must run with
one worker because the price scheduler lives inside it. With `ENVIRONMENT=production` the API
refuses to start if `JWT_SECRET` is missing or still `change-me`.

---

## Limitations (honest notes)

- **Platform prices are simulated.** Blinkit, Zepto and Instamart block automated access and their
  terms forbid it. PriceBasket does **not** bypass Cloudflare or CAPTCHAs. The live Playwright
  adapters exist but are off by default; real data should come from an official/partner API or a
  licensed data provider. The scraping techniques are proven on practice sites (toscrape.com).
- **Mock payments only** (COD / Mock UPI). Razorpay test mode is future work.
- The matcher's `token_set_ratio` can over-match when one product name is a subset of another
  (documented in DATA_EXTRACTION.md with fixes).
- Tables are created with `create_all`; no migrations yet.
- The login rate limiter and the "last run" summary are in memory (single server).
- No email/SMS, reviews, coupons or multi-language.
- The 7 days of price history on a fresh install are **simulated** by the seed (a deterministic ±1–3%
  random walk) so the trend chart has data; real history builds up as the scheduler refreshes prices.
- The GitHub Pages demo is a static snapshot: its prices do not refresh until the next deploy.
- Delivery fees are flat demo values per platform (no free-delivery thresholds or surge fees).

## Future work

- Mobile app: React Native on the same REST API (the site is already an installable PWA).
- Razorpay test mode for payments, Razorpay Route / Stripe Connect for real vendor payouts.
- Alembic migrations, Redis cache and shared rate limiting.
- Licensed quick-commerce data feed; price-drop alerts using the stored price history.
- Basket: free-delivery thresholds, and "split the basket across apps" when that is cheaper.
