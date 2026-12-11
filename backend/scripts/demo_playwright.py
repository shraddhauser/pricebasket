"""Demo: Playwright on a JavaScript-rendered page (quotes.toscrape.com/js).

The quotes on this page do not exist in the raw HTML: JavaScript builds them in the
browser. requests + BeautifulSoup would see nothing, so a real browser is needed.
Shows: headless Chromium, waiting for rendered elements, pagination via the "Next"
link, a polite delay, and output saved to scripts/output/quotes.json.

Run from backend/:  python -m scripts.demo_playwright [max_pages]
(first time: `playwright install chromium`)
"""

import json
import logging
import sys
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from app.scraping.base import USER_AGENT, PoliteRateLimiter, looks_like_captcha

START_URL = "https://quotes.toscrape.com/js/"
MAX_PAGES = 3
OUTPUT = Path(__file__).resolve().parent / "output" / "quotes.json"
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("demo_playwright")


def parse_quotes(rendered_html: str, page_url: str) -> tuple[list[dict], str | None]:
    """Parse the browser-rendered HTML (selectors isolated here)."""
    soup = BeautifulSoup(rendered_html, "html.parser")
    quotes = [
        {
            "text": q.select_one("span.text").get_text(strip=True),
            "author": q.select_one("small.author").get_text(strip=True),
            "tags": [t.get_text(strip=True) for t in q.select("a.tag")],
        }
        for q in soup.select("div.quote")
        if q.select_one("span.text") and q.select_one("small.author")
    ]
    next_link = soup.select_one("li.next a")
    return quotes, urljoin(page_url, next_link["href"]) if next_link else None


def scrape(max_pages: int = MAX_PAGES) -> list[dict]:
    results, limiter = [], PoliteRateLimiter(min_delay=1.0, jitter=1.0)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=USER_AGENT)
        url, count = START_URL, 0
        while url and count < max_pages:
            count += 1
            limiter.wait()
            page.goto(url, timeout=20_000)
            try:
                page.wait_for_selector("div.quote", timeout=10_000)  # wait for JavaScript to render
            except PlaywrightTimeout:
                log.error("No quotes rendered on %s; stopping", url)
                break
            html = page.content()
            if looks_like_captcha(html):
                log.error("CAPTCHA detected; stopping (never bypassed)")
                break
            quotes, url = parse_quotes(html, page.url)
            log.info("Page %d: %d quotes", count, len(quotes))
            results.extend(quotes)
        browser.close()
    return results


if __name__ == "__main__":
    pages = int(sys.argv[1]) if len(sys.argv) > 1 else MAX_PAGES
    data = scrape(pages)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Saved %d quotes to %s", len(data), OUTPUT)
