"""Adapter interface + shared, polite HTTP helpers for every data source.

Every platform adapter returns the same RawListing objects, so the rest of the
system never cares where the data came from (mock file, JSON API, Playwright...).

Reliability rules implemented here:
- requests.Session with a 10 s timeout and an honest User-Agent
- per-platform minimum delay + random jitter between requests
- HTTP 429: wait for Retry-After, then retry
- timeouts / 5xx: retry with exponential backoff (3 tries, via tenacity)
- 403 / CAPTCHA: NO retry. Raise BlockedError and stop. We never try to bypass protection.
"""

import logging
import random
import time
import urllib.robotparser
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

logger = logging.getLogger("pricebasket.scraping")

USER_AGENT = "PriceBasketBot/1.0 (educational price-comparison demo; respects robots.txt)"
REQUEST_TIMEOUT = 10  # seconds


@dataclass
class RawListing:
    """One product listing exactly as a platform shows it (before matching)."""

    name: str
    price: Decimal
    mrp: Decimal | None
    in_stock: bool
    image_url: str | None = None
    url: str | None = None
    delivery_eta_min: int | None = None


class BaseAdapter(ABC):
    platform_slug: str

    @abstractmethod
    def search(self, query: str, pincode: str) -> list[RawListing]:
        """Return listings for a search term at a delivery pincode."""


# ---------- Errors ----------


class ScrapeError(Exception):
    """Base class for data-source errors."""


class BlockedError(ScrapeError):
    """403, CAPTCHA, or robots.txt says no. Never retried: we stop and log."""


class TransientError(ScrapeError):
    """Timeout, connection error or 5xx/429. Safe to retry with backoff."""


# ---------- Politeness ----------


class PoliteRateLimiter:
    """Wait at least `min_delay` seconds (+ random jitter) between two requests."""

    def __init__(self, min_delay: float = 3.0, jitter: float = 2.0):
        self.min_delay, self.jitter = min_delay, jitter
        self._last = 0.0

    def wait(self) -> None:
        target = self._last + self.min_delay + random.uniform(0, self.jitter)
        pause = target - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        self._last = time.monotonic()


def robots_allows(url: str, user_agent: str = USER_AGENT) -> bool:
    """Check the site's robots.txt before fetching. If robots.txt cannot be read, be cautious and say no."""
    parts = urlparse(url)
    parser = urllib.robotparser.RobotFileParser(f"{parts.scheme}://{parts.netloc}/robots.txt")
    try:
        parser.read()
    except Exception:  # noqa: BLE001
        logger.warning("Could not read robots.txt for %s; skipping", parts.netloc)
        return False
    return parser.can_fetch(user_agent, url)


def polite_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"})
    return session


@retry(
    retry=retry_if_exception_type(TransientError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
def fetch(session: requests.Session, url: str, limiter: PoliteRateLimiter | None = None, **kwargs) -> requests.Response:
    """GET a URL politely. Retries timeouts/5xx/429; raises BlockedError on 403 or CAPTCHA pages."""
    if limiter:
        limiter.wait()
    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT, **kwargs)
    except (requests.Timeout, requests.ConnectionError) as exc:
        raise TransientError(f"Network problem for {url}: {exc}") from exc

    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After", "5")
        wait_s = min(int(retry_after) if retry_after.isdigit() else 5, 60)
        logger.warning("429 from %s, waiting %ss (Retry-After)", url, wait_s)
        time.sleep(wait_s)
        raise TransientError("Rate limited (429)")
    if response.status_code == 403 or looks_like_captcha(response.text):
        raise BlockedError(f"Blocked by {urlparse(url).netloc} (403/CAPTCHA). Stopping, not bypassing.")
    if response.status_code >= 500:
        raise TransientError(f"Server error {response.status_code} for {url}")
    response.raise_for_status()
    return response


def looks_like_captcha(html: str) -> bool:
    text = html[:20000].lower()
    return any(marker in text for marker in ("captcha", "cf-challenge", "are you a robot", "verify you are human"))


# ---------- Parsing helpers ----------


def to_decimal(value) -> Decimal | None:
    """Parse '₹1,234.50', 34, '34.0' -> Decimal. Returns None for junk."""
    if value is None:
        return None
    try:
        cleaned = str(value).replace("₹", "").replace(",", "").replace("Rs.", "").strip()
        result = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def validate_listing(raw: RawListing) -> RawListing | None:
    """Drop broken rows (no name, price <= 0). An MRP below the price is treated as unknown."""
    if not raw.name or not raw.name.strip() or raw.price is None or raw.price <= 0:
        return None
    if raw.mrp is not None and raw.mrp < raw.price:
        raw.mrp = None
    raw.name = " ".join(raw.name.split())
    return raw


# ---------- Playwright: capture the page's own JSON instead of parsing HTML ----------


def find_product_dicts(payload, name_keys: tuple[str, ...], price_keys: tuple[str, ...]) -> list[dict]:
    """Walk any JSON shape and return every dict that has a name field and a price field.

    Search pages nest products deep inside layout widgets, and the nesting changes often.
    Looking for "dicts with a name and a price" survives most of those changes.
    """
    found, stack = [], [payload]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if any(k in node for k in name_keys) and any(k in node for k in price_keys):
                found.append(node)
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return found


class PlaywrightJsonAdapter(BaseAdapter):
    """Opens a platform's public search page in a real (headless) browser and listens to the
    JSON responses the page itself requests (page.on("response")). That JSON is parsed into
    RawListing objects.

    Compliance rules (never relaxed):
    - robots.txt is checked first; if the search path is disallowed, we do not fetch it.
    - at most one page every 3-5 seconds (PoliteRateLimiter).
    - a CAPTCHA page, a 403 or a Cloudflare challenge raises BlockedError and the run stops.
      We never solve CAPTCHAs, rotate proxies or fake accounts.
    """

    search_url_template: str = ""  # e.g. "https://example.com/search?q={query}"
    json_url_hint: str = ""  # substring of the page's own search API URL
    name_keys: tuple[str, ...] = ("name",)
    price_keys: tuple[str, ...] = ("price",)
    location: tuple[float, float] = (28.6315, 77.2167)  # demo location (New Delhi, 110001)

    def __init__(self):
        self.limiter = PoliteRateLimiter(min_delay=3.0, jitter=2.0)

    def parse_item(self, item: dict) -> RawListing | None:
        raise NotImplementedError

    def search(self, query: str, pincode: str) -> list[RawListing]:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright

        url = self.search_url_template.format(query=query)
        if not robots_allows(url):
            raise BlockedError(f"robots.txt does not allow {url}; skipping {self.platform_slug}")
        self.limiter.wait()

        payloads: list = []
        blocked: list[int] = []

        def on_response(response):
            if response.status in (403, 429):
                blocked.append(response.status)
            if self.json_url_hint in response.url and "json" in response.headers.get("content-type", ""):
                try:
                    payloads.append(response.json())
                except PlaywrightError:
                    logger.warning("[%s] unreadable JSON from %s", self.platform_slug, response.url)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=USER_AGENT,
                locale="en-IN",
                geolocation={"latitude": self.location[0], "longitude": self.location[1]},
                permissions=["geolocation"],
            )
            page = context.new_page()
            page.on("response", on_response)
            try:
                page.goto(url, timeout=20_000, wait_until="networkidle")
            except PlaywrightError as exc:
                browser.close()
                raise TransientError(f"{self.platform_slug} page did not load: {exc}") from exc
            html = page.content()
            browser.close()

        if blocked or looks_like_captcha(html):
            raise BlockedError(f"{self.platform_slug} returned 403/429/CAPTCHA. Stopping, not bypassing.")

        listings = []
        for payload in payloads:
            for item in find_product_dicts(payload, self.name_keys, self.price_keys):
                listing = self.parse_item(item)
                if listing is not None:
                    listings.append(listing)
        return listings
