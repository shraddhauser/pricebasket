"""BlinkitAdapter: live Blinkit data via Playwright network-response capture. OFF by default.

Enable only with ENABLE_LIVE_SCRAPING=true, and only where Blinkit's terms of use and
robots.txt allow it. The preferred production route is an official/partner API or a
licensed data provider (see docs/DATA_EXTRACTION.md).

The JSON field names below are based on observed public search responses and must be
re-checked against a live payload before use: platforms change them without notice.
This is why parsing is isolated in parse_item().
"""

from app.scraping.base import PlaywrightJsonAdapter, RawListing, to_decimal


class BlinkitAdapter(PlaywrightJsonAdapter):
    platform_slug = "blinkit"
    search_url_template = "https://blinkit.com/s/?q={query}"
    json_url_hint = "/search"
    name_keys = ("name", "product_name", "display_name")
    price_keys = ("price", "offer_price", "selling_price")

    def parse_item(self, item: dict) -> RawListing | None:
        name = item.get("name") or item.get("product_name") or item.get("display_name")
        price = to_decimal(item.get("price") or item.get("offer_price") or item.get("selling_price"))
        if not name or price is None:
            return None
        unit = item.get("unit") or ""  # Blinkit sends the pack size separately, e.g. "500 ml"
        full_name = f"{name} {unit}".strip() if unit and unit.lower() not in name.lower() else name
        in_stock = not item.get("unavailable", False) and item.get("inventory", 1) != 0
        return RawListing(
            name=full_name,
            price=price,
            mrp=to_decimal(item.get("mrp")),
            in_stock=bool(in_stock),
            image_url=item.get("image_url"),
            url=None,
            delivery_eta_min=item.get("eta_in_mins"),
        )
