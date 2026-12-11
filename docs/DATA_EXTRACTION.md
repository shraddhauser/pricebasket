# Data Extraction: How PriceBasket Gets Quick-Commerce Prices

This document explains how platform prices are collected, matched, refreshed and kept honest,
and how real Blinkit / Zepto / Instamart data would be collected **legally**.

## 1. What runs today

| Source | Default | What it is |
|--------|---------|------------|
| `MockAdapter` (`app/scraping/mock_adapter.py`) | **ON** | Realistic listings from `data/mock_prices.json` for Blinkit, Zepto and Swiggy Instamart. Each run moves about half the prices by ±1–3% and toggles rare stock-outs, so "last updated" and price changes are visible in the demo. |
| `BlinkitAdapter`, `ZeptoAdapter` | **OFF** (`ENABLE_LIVE_SCRAPING=false`) | Full Playwright code that captures the page's own JSON search responses. Written and documented, never switched on in the demo. |
| `scripts/demo_bs4_pagination.py` | run manually | requests + BeautifulSoup + pagination on **books.toscrape.com** (a site built for scraping practice). |
| `scripts/demo_playwright.py` | run manually | Playwright on **quotes.toscrape.com/js** (JavaScript-rendered page). |

The demo scripts prove the techniques work for real, on sites that invite scraping:

```bash
cd backend
python -m scripts.demo_bs4_pagination 5   # -> scripts/output/books.json
playwright install chromium               # first time only
python -m scripts.demo_playwright 3       # -> scripts/output/quotes.json
```

## 2. Legal and terms-of-use position

- Blinkit, Zepto and Instamart protect their apps (Cloudflare, CAPTCHAs, app-only APIs) and their
  terms of use generally forbid automated collection. **We do not bypass any of this**: no CAPTCHA
  solving, no proxy rotation to dodge blocks, no fake accounts.
- Every live adapter checks `robots.txt` first and stops if the path is disallowed.
- A 403, a 429 that keeps coming back, or a CAPTCHA / Cloudflare challenge page raises
  `BlockedError`: the platform is skipped for that run and the failure is logged.

### Compliant ways to get real data (in order of preference)

1. **Official / partner APIs** — a data or affiliate partnership with the platform.
2. **Licensed data providers** — commercial quick-commerce price feeds (for example, Apify-style
   actors run under the provider's own agreements, or retail-intelligence vendors). Our
   `product_prices` columns (name, MRP, selling price, discount, stock, image, ETA, pincode) follow
   the field set these feeds return, so switching on a provider is a **new adapter, not a schema change**.
3. **A polite browser session** where the site's terms and `robots.txt` allow it: the existing
   Playwright adapters (one page every 3–5 s, honest User-Agent, stop on block).

### How to switch on a licensed provider

1. Create `app/scraping/provider_adapter.py` with a class that extends `BaseAdapter` and implements
   `search(query, pincode) -> list[RawListing]` by calling the provider's API with `fetch()` from
   `base.py` (retries, timeouts and 429 handling come for free).
2. Put the provider's key in `backend/.env` (never in code), e.g. `PROVIDER_API_KEY=...`.
3. In `pipeline.build_adapters()`, return the provider adapter instead of the mock one for that platform.
Nothing else changes: matching, storage, the compare API and the UI stay the same.

## 3. Pipeline (every `REFRESH_INTERVAL_MINUTES`, default 30)

```
for each enabled adapter (one platform):
    for each tracked search query ("amul", "tata", "fortune", ...):
        adapter.search(query, pincode)   -> RawListing objects
    validate     -> drop broken rows (no name, price <= 0), log them
    de-duplicate -> same listing returned by two queries is kept once
    match        -> product id (see section 5), remembered in product_matches
    save         -> one new product_prices row per listing (scraped_at = now)
summary log: "Blinkit: 18 ok, 0 failed, 1 needs review, 0 new"
```

- **Isolation:** each platform runs in its own `try/except` and its own DB transaction.
  If Zepto fails, Blinkit and Instamart are still saved.
- **History:** rows are never overwritten. The newest row per (product, platform) is the
  current price; older rows are price history (`GET /api/compare/products/{id}/history`).
- **One run at a time:** a lock prevents the scheduler and the admin "Refresh now" button from
  running together (the second one gets HTTP 409).

## 4. Reliability features

| Requirement | Implementation (`app/scraping/base.py`) |
|-------------|------------------------------------------|
| Python requests / APIs | `requests.Session`, 10 s timeout, honest User-Agent; JSON APIs preferred over HTML |
| HTML parsing | BeautifulSoup with CSS selectors, isolated in one parse function per site |
| Playwright | `PlaywrightJsonAdapter`: headless Chromium, listens to `page.on("response")` and reads the page's own JSON instead of the DOM |
| JSON parsing | `find_product_dicts()` walks any JSON shape for dicts with a name and a price; `parse_item()` maps fields; unknown fields ignored |
| Pagination | loop until there is no "next" link or `MAX_PAGES` is reached |
| Rate limits | `PoliteRateLimiter`: minimum delay + random jitter per platform; HTTP 429 waits for `Retry-After` |
| Errors | `tenacity` retry with exponential backoff (3 tries) on timeouts / 5xx; **no retry** on 403 / CAPTCHA |
| Scheduled refresh | APScheduler job inside FastAPI + admin "Refresh now" |
| Staleness | prices older than 2 refresh intervals are flagged `is_stale` and shown as "may be outdated" |

## 5. Product matching

The hard problem: "Amul Taaza Toned Milk 500 ml" (Blinkit), "Amul Milk 500ml Pouch" (Zepto) and
"Amul Taaza Toned Fresh Milk (500 ml)" (Instamart) are the same product.

1. **Normalise** — lowercase, remove punctuation and filler words (`pouch`, `pack`, `fresh`, ...).
2. **Extract quantity** — regex for number + unit, converted to base units: `0.5 L` = `500ml` = 500 ml.
3. **Compare** — a candidate must have the **same brand** and the **same base quantity** (hard rules),
   then `rapidfuzz.fuzz.token_set_ratio` on the names without the quantity:
   - **≥ 85** → match
   - **70–84** → needs review: stored, shown in Admin → Price Data, price not shown until an admin confirms
   - **< 70** → new catalogue-only product is created
4. **Remember** — the decision goes into `product_matches`, so the same listing is matched instantly
   next time. An admin can correct any match; it becomes `manual` and is always trusted.

**Known limitation (honest):** `token_set_ratio` scores 100 when one name's words are a subset of the
other's. That is what makes "Amul Taaza Toned Milk" match "Amul Milk", but it also means
"Fortune Mustard Oil 1 L" would match a catalogue product called just "Fortune Oil 1L". Fixes, in
order of effort: keep catalogue names specific (e.g. "Fortune Sunflower Oil 1L"); add a list of
variant words (mustard, soya, gold, ...) that must agree; or use barcodes/EAN when a data provider supplies them.

## 6. When a platform changes its page

- All site-specific knowledge lives in one place per platform: the URL template, the JSON URL hint
  and `parse_item()`. A layout change means editing that one function.
- Capturing network JSON is much more stable than CSS selectors on the rendered page.
- If parsing suddenly returns 0 listings or fails, the platform shows an error in the admin
  run summary, the other platforms keep working, and old prices are flagged "may be outdated"
  instead of silently disappearing.
