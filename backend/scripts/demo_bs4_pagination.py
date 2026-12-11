"""Demo: requests + BeautifulSoup with pagination on books.toscrape.com.

books.toscrape.com is a sandbox site built for scraping practice, so this proves the
techniques for real without touching any site that forbids scraping. Shows:
  - requests.Session with timeout and honest User-Agent (app.scraping.base.fetch)
  - polite delay between pages, retries with backoff, stop on 403/CAPTCHA
  - CSS-selector parsing isolated in one function (parse_books_page)
  - pagination: follow "next" until there is none or MAX_PAGES is reached
  - output saved to scripts/output/books.json

Run from backend/:  python -m scripts.demo_bs4_pagination [max_pages]
"""

import json
import logging
import sys
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.scraping.base import BlockedError, PoliteRateLimiter, ScrapeError, fetch, polite_session, to_decimal

START_URL = "https://books.toscrape.com/catalogue/page-1.html"
MAX_PAGES = 5
OUTPUT = Path(__file__).resolve().parent / "output" / "books.json"
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("demo_bs4")

RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


def parse_books_page(html: str, page_url: str) -> tuple[list[dict], str | None]:
    """All selector knowledge lives here: if the site's HTML changes, only this function changes."""
    soup = BeautifulSoup(html, "html.parser")
    books = []
    for card in soup.select("article.product_pod"):
        link = card.select_one("h3 a")
        price = card.select_one("p.price_color")
        if link is None or price is None:
            log.warning("Skipping a broken product card on %s", page_url)
            continue
        rating_tag = card.select_one("p.star-rating")
        rating_word = next((c for c in (rating_tag.get("class", []) if rating_tag else []) if c in RATING_WORDS), None)
        stock = card.select_one("p.availability")
        books.append(
            {
                "title": link.get("title", link.get_text(strip=True)),
                "price_gbp": float(to_decimal(price.get_text(strip=True).replace("£", "").replace("Â", "")) or 0),
                "in_stock": bool(stock and "in stock" in stock.get_text(strip=True).lower()),
                "rating": RATING_WORDS.get(rating_word),
                "url": urljoin(page_url, link["href"]),
            }
        )
    next_link = soup.select_one("li.next a")
    return books, urljoin(page_url, next_link["href"]) if next_link else None


def scrape(max_pages: int = MAX_PAGES) -> list[dict]:
    session, limiter = polite_session(), PoliteRateLimiter(min_delay=1.0, jitter=1.0)
    url, page, results = START_URL, 0, []
    while url and page < max_pages:
        page += 1
        try:
            response = fetch(session, url, limiter=limiter)
        except BlockedError as exc:
            log.error("Stopping: %s", exc)
            break
        except ScrapeError as exc:
            log.error("Page %d failed after retries: %s", page, exc)
            break
        books, url = parse_books_page(response.text, response.url)
        log.info("Page %d: %d books", page, len(books))
        results.extend(books)
    return results


if __name__ == "__main__":
    pages = int(sys.argv[1]) if len(sys.argv) > 1 else MAX_PAGES
    data = scrape(pages)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Saved %d books to %s", len(data), OUTPUT)
