"""Snapdeal scraper."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import quote_plus, urlparse

from bs4 import BeautifulSoup

from bot.scrapers.base import BaseScraper, ProductNotFoundError, ProductSnapshot, SearchHit, clean_url, parse_inr_price
from bot.scrapers.generic import extract_generic_product_fields

_SNAPDEAL_ID_RE = re.compile(r"/product/[^/]+/(\d+)", re.IGNORECASE)


class SnapdealScraper(BaseScraper):
    platform_key = "snapdeal"
    platform_display = "Snapdeal"
    domains = ("snapdeal.com",)

    def extract_product_id(self, url: str) -> str:
        m = _SNAPDEAL_ID_RE.search(url)
        if m:
            return m.group(1)
        return hashlib.sha1(urlparse(clean_url(url)).path.encode("utf-8")).hexdigest()[:12].upper()

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        final_url, html_text = await self.http.get_text(target, referer="https://www.snapdeal.com/")
        soup = BeautifulSoup(html_text, "lxml")
        title, price, mrp, in_stock, image_url = extract_generic_product_fields(soup, html_text)

        if price is None:
            el = soup.select_one("span.payBlkBig") or soup.select_one("span.pdp-final-price span")
            if el:
                price = parse_inr_price(el.get_text(" ", strip=True))
        if not title:
            h1 = soup.select_one("h1.pdp-e-i-head")
            if h1:
                title = h1.get_text(" ", strip=True)

        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract Snapdeal product details for {final_url}")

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

    async def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        url = f"https://www.snapdeal.com/search?keyword={quote_plus(query)}"
        _, html_text = await self.http.get_text(url, referer="https://www.snapdeal.com/")
        soup = BeautifulSoup(html_text, "lxml")
        hits: list[SearchHit] = []
        for card in soup.select("div.product-tuple-listing"):
            link = card.select_one("a.dp-widget-link")
            title_el = card.select_one("p.product-title")
            price_el = card.select_one("span.product-price")
            if not (link and title_el and price_el):
                continue
            price = parse_inr_price(price_el.get_text(" ", strip=True))
            if not price:
                continue
            href = link.get("href") or ""
            hits.append(
                SearchHit(
                    platform=self.platform_key,
                    platform_display=self.platform_display,
                    title=title_el.get_text(" ", strip=True),
                    url=href,
                    price=price,
                    external_id=self.extract_product_id(href),
                )
            )
            if len(hits) >= limit:
                break
        return hits
