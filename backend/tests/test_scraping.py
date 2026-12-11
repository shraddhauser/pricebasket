"""Scraping helper tests: retries, 403/CAPTCHA stop, 429 handling and the BS4 demo parser (offline)."""

import pytest
import requests

from app.scraping import base
from app.scraping.base import BlockedError, TransientError, fetch, find_product_dicts, to_decimal
from scripts.demo_bs4_pagination import parse_books_page
from scripts.demo_playwright import parse_quotes


class FakeResponse:
    def __init__(self, status, text="ok", headers=None):
        self.status_code, self.text, self.headers, self.url = status, text, headers or {}, "https://x.test/p"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), 0

    def get(self, url, timeout, **kwargs):
        self.calls += 1
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(base.time, "sleep", lambda s: None)
    monkeypatch.setattr(fetch.retry, "sleep", lambda s: None)  # tenacity backoff


def test_retries_timeouts_and_5xx_then_succeeds():
    session = FakeSession([requests.Timeout(), FakeResponse(503), FakeResponse(200, "done")])
    assert fetch(session, "https://x.test").text == "done" and session.calls == 3


def test_gives_up_after_three_tries():
    session = FakeSession([FakeResponse(500)] * 3)
    with pytest.raises(TransientError):
        fetch(session, "https://x.test")
    assert session.calls == 3


def test_403_and_captcha_are_never_retried():
    session = FakeSession([FakeResponse(403)])
    with pytest.raises(BlockedError):
        fetch(session, "https://x.test")
    assert session.calls == 1
    with pytest.raises(BlockedError):
        fetch(FakeSession([FakeResponse(200, "<div class='g-recaptcha'>captcha</div>")]), "https://x.test")


def test_429_waits_then_retries():
    session = FakeSession([FakeResponse(429, headers={"Retry-After": "2"}), FakeResponse(200, "ok")])
    assert fetch(session, "https://x.test").text == "ok" and session.calls == 2


def test_to_decimal_and_json_walker():
    assert str(to_decimal("₹1,234.50")) == "1234.50" and to_decimal("abc") is None
    payload = {"widgets": [{"data": {"items": [{"name": "Milk", "price": 34}, {"title": "banner"}]}}]}
    assert find_product_dicts(payload, ("name",), ("price",)) == [{"name": "Milk", "price": 34}]


BOOKS_HTML = """
<article class="product_pod"><p class="star-rating Three"></p>
  <h3><a href="a-light-in-the-attic_1000/index.html" title="A Light in the Attic">A Light...</a></h3>
  <p class="price_color">£51.77</p><p class="instock availability">In stock</p></article>
<article class="product_pod"><h3>broken card</h3></article>
<ul class="pager"><li class="next"><a href="page-2.html">next</a></li></ul>
"""


def test_bs4_parser_and_next_page():
    books, next_url = parse_books_page(BOOKS_HTML, "https://books.toscrape.com/catalogue/page-1.html")
    assert books == [
        {
            "title": "A Light in the Attic",
            "price_gbp": 51.77,
            "in_stock": True,
            "rating": 3,
            "url": "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html",
        }
    ]
    assert next_url == "https://books.toscrape.com/catalogue/page-2.html"
    assert parse_books_page("<html></html>", "https://x.test/")[1] is None


def test_quotes_parser():
    html = '<div class="quote"><span class="text">Hi</span><small class="author">A</small><a class="tag">t</a></div>'
    assert parse_quotes(html, "https://quotes.toscrape.com/js/") == (
        [{"text": "Hi", "author": "A", "tags": ["t"]}],
        None,
    )
