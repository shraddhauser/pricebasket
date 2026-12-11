"""MockAdapter: serves realistic listings from data/mock_prices.json (ON by default).

On every run some prices move by +-1-3% around their base value and a few items
go out of stock (or come back), so "last updated" times and price changes are
visible in the demo. It behaves exactly like a real adapter: search(query) in,
RawListing objects out.
"""

import json
import random
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from app.scraping.base import BaseAdapter, RawListing
from app.scraping.matcher import normalise

MOCK_FILE = Path(__file__).resolve().parents[2] / "data" / "mock_prices.json"

PRICE_MOVE_CHANCE = 0.5  # half of the listings move on each run
STOCK_OUT_CHANCE = 0.03
RESTOCK_CHANCE = 0.3


@lru_cache
def load_mock_data() -> dict:
    return json.loads(MOCK_FILE.read_text(encoding="utf-8"))


def tracked_queries() -> list[dict]:
    """The search terms the pipeline sends to every adapter, with a category for new products."""
    return load_mock_data()["tracked_queries"]


class MockAdapter(BaseAdapter):
    def __init__(self, platform_slug: str, rng: random.Random | None = None):
        self.platform_slug = platform_slug
        self.rng = rng or random.Random()
        data = load_mock_data()
        self.base_url = next(p["base_url"] for p in data["platforms"] if p["slug"] == platform_slug)
        self.listings = [item["listings"][platform_slug] for item in data["items"] if platform_slug in item["listings"]]

    def search(self, query: str, pincode: str) -> list[RawListing]:
        words = normalise(query).split()
        hits = [listing for listing in self.listings if all(w in normalise(listing["name"]).split() for w in words)]
        return [self._simulate(listing) for listing in hits]

    def _simulate(self, base: dict) -> RawListing:
        mrp = Decimal(str(base["mrp"]))
        price = Decimal(str(base["price"]))
        if self.rng.random() < PRICE_MOVE_CHANCE:
            factor = Decimal(str(1 + self.rng.choice([-1, 1]) * self.rng.uniform(0.01, 0.03)))
            price = min((price * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP), mrp)
        in_stock = base["in_stock"]
        if in_stock and self.rng.random() < STOCK_OUT_CHANCE:
            in_stock = False
        elif not in_stock and self.rng.random() < RESTOCK_CHANCE:
            in_stock = True
        return RawListing(
            name=base["name"],
            price=max(price, Decimal("1")),
            mrp=mrp,
            in_stock=in_stock,
            url=f"{self.base_url}/search?q={quote_plus(base['name'])}",
            delivery_eta_min=base["delivery_eta_min"] + self.rng.randint(-1, 3),
        )
