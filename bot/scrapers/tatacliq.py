"""Tata Cliq scraper."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from bot.scrapers.base import BaseScraper, ProductNotFoundError, ProductSnapshot, clean_url, parse_inr_price
from bot.scrapers.generic import extract_generic_product_fields

_CLIQ_ID_RE = re.compile(r"/p-([a-zA-Z0-9]+)", re.IGNORECASE)


class TataCliqScraper(BaseScraper):
    platform_key = "tatacliq"
    platform_display = "Tata Cliq"
    domains = ("tatacliq.com",)

    def extract_product_id(self, url: str) -> str:
        m = _CLIQ_ID_RE.search(url)
        if m:
            return m.group(1).upper()
        return hashlib.sha1(urlparse(clean_url(url)).path.encode("utf-8")).hexdigest()[:12].upper()

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        final_url, html_text = await self.http.get_text(target, referer="https://www.tatacliq.com/")
        soup = BeautifulSoup(html_text, "lxml")
        title, price, mrp, in_stock, image_url = extract_generic_product_fields(soup, html_text)

        if price is None:
            el = soup.select_one("h3.ProductDetailsMainCard__price") or soup.select_one(".ProductDetailsMainCard__price")
            if el:
                price = parse_inr_price(el.get_text(" ", strip=True))

        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract Tata Cliq product details for {final_url}")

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
