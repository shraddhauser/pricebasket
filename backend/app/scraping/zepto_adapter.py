"""ZeptoAdapter: live Zepto data via Playwright network-response capture. OFF by default.

Same approach and the same compliance rules as BlinkitAdapter (robots.txt, 3-5 s delay,
stop on 403/CAPTCHA, never bypass). Zepto's search API reports prices in paise, so they
are divided by 100. Field names must be verified against a live payload before use.
"""

from decimal import Decimal

from app.scraping.base import PlaywrightJsonAdapter, RawListing, to_decimal


def paise_to_rupees(value) -> Decimal | None:
    amount = to_decimal(value)
    return (amount / 100).quantize(Decimal("0.01")) if amount is not None else None


class ZeptoAdapter(PlaywrightJsonAdapter):
    platform_slug = "zepto"
    search_url_template = "https://www.zeptonow.com/search?query={query}"
    json_url_hint = "/search"
    name_keys = ("name",)
    price_keys = ("sellingPrice", "discountedSellingPrice")

    def parse_item(self, item: dict) -> RawListing | None:
        product = item.get("product") if isinstance(item.get("product"), dict) else {}
        name = item.get("name") or product.get("name")
        price = paise_to_rupees(item.get("discountedSellingPrice") or item.get("sellingPrice"))
        if not name or price is None:
            return None
        pack = item.get("packsize") or item.get("unitQuantity") or ""
        full_name = f"{name} {pack}".strip() if pack and str(pack).lower() not in name.lower() else name
        return RawListing(
            name=full_name,
            price=price,
            mrp=paise_to_rupees(item.get("mrp")),
            in_stock=not item.get("outOfStock", False),
            image_url=None,
            url=None,
            delivery_eta_min=None,
        )
