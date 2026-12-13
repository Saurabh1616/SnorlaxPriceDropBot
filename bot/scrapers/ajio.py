"""Ajio scraper."""

from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from bot.scrapers.base import BaseScraper, ProductNotFoundError, ProductSnapshot, clean_url, parse_inr_price
from bot.scrapers.generic import extract_generic_product_fields

_AJIO_ID_RE = re.compile(r"/p/([a-zA-Z0-9_-]+)", re.IGNORECASE)
_PRELOAD_RE = re.compile(r"window\.__PRELOADED_STATE__\s*=\s*(\{.*?\})\s*;", re.DOTALL)


class AjioScraper(BaseScraper):
    platform_key = "ajio"
    platform_display = "Ajio"
    domains = ("ajio.com",)

    def extract_product_id(self, url: str) -> str:
        m = _AJIO_ID_RE.search(url)
        if m:
            return m.group(1).upper()
        return hashlib.sha1(urlparse(clean_url(url)).path.encode("utf-8")).hexdigest()[:12].upper()

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        final_url, html_text = await self.http.get_text(target, referer="https://www.ajio.com/")
        soup = BeautifulSoup(html_text, "lxml")

        title = ""
        price: float | None = None
        mrp: float | None = None
        in_stock = True
        image_url: str | None = None

        m = _PRELOAD_RE.search(html_text)
        if m:
            try:
                state = json.loads(m.group(1))
                pd = (state.get("product") or {}).get("productDetails") or {}
                if isinstance(pd, dict) and pd:
                    title = str(pd.get("name") or "")
                    price = parse_inr_price((pd.get("price") or {}).get("value"))
                    mrp = parse_inr_price((pd.get("wasPriceData") or {}).get("value"))
            except json.JSONDecodeError:
                pass

        if not title or price is None:
            t2, p2, m2, s2, i2 = extract_generic_product_fields(soup, html_text)
            title = title or t2
            price = price or p2
            mrp = mrp or m2
            in_stock = s2
            image_url = image_url or i2

        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract Ajio product details for {final_url}")

        return ProductSnapshot(
            platform=self.platform_key,
            platform_display=self.platform_display,
            external_id=self.extract_product_id(final_url),
            title=title,
            url=final_url,
            current_price=price,
            mrp=mrp if (mrp and mrp >= price) else None,
            in_stock=in_stock,
            image_url=image_url,
            variant_key=variant_hint or "default",
        )
