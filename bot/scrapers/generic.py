"""Generic Schema.org JSON-LD + OpenGraph + INR fallback scraper for Indian e-commerce sites."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from bot.scrapers.base import (
    BaseScraper,
    ProductNotFoundError,
    ProductSnapshot,
    clean_url,
    extract_json_ld_products,
    parse_inr_price,
    parse_offer_from_json_ld,
)

_RUPEE_TEXT_RE = re.compile(r"(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.\d{1,2})?)")


def extract_generic_product_fields(
    soup: BeautifulSoup, html_text: str
) -> tuple[str, float | None, float | None, bool, str | None]:
    """Shared extraction pipeline: JSON-LD -> OpenGraph / meta -> rupee price regex."""
    title = ""
    price: float | None = None
    mrp: float | None = None
    in_stock = True
    image_url: str | None = None

    for ld in extract_json_ld_products(soup):
        title = title or str(ld.get("name") or "")
        ld_p, ld_m, ld_stock = parse_offer_from_json_ld(ld)
        if ld_p:
            price = price or ld_p
            mrp = mrp or ld_m
            in_stock = ld_stock
        if not image_url and ld.get("image"):
            img = ld["image"]
            image_url = str(img[0] if isinstance(img, list) else img)
        if price and title:
            break

    if not title:
        og_t = soup.select_one("meta[property='og:title']") or soup.select_one("h1")
        if og_t:
            title = og_t.get("content") if og_t.name == "meta" else og_t.get_text(" ", strip=True)
    if not title and soup.title:
        title = soup.title.get_text(" ", strip=True)

    if price is None:
        for meta_sel in (
            "meta[property='product:price:amount']",
            "meta[property='og:price:amount']",
            "meta[name='twitter:data1']",
        ):
            m_el = soup.select_one(meta_sel)
            if m_el and m_el.get("content"):
                price = parse_inr_price(m_el["content"])
                if price:
                    break

    if price is None:
        m = _RUPEE_TEXT_RE.search(soup.get_text(" ", strip=True))
        if m:
            price = parse_inr_price(m.group(1))

    if not image_url:
        og_img = soup.select_one("meta[property='og:image']")
        if og_img:
            image_url = og_img.get("content")

    return (title or "").strip(), price, mrp, in_stock, image_url


class GenericEcommerceScraper(BaseScraper):
    platform_key = "generic"
    platform_display = "Indian Store"
    domains = ()

    @classmethod
    def supports_url(cls, url: str) -> bool:
        parsed = urlparse(clean_url(url))
        return bool(parsed.netloc and "." in parsed.netloc)

    def extract_product_id(self, url: str) -> str:
        parsed = urlparse(clean_url(url))
        return hashlib.sha1(f"{parsed.netloc}{parsed.path}".encode()).hexdigest()[:12].upper()

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        final_url, html_text = await self.http.get_text(target)
        soup = BeautifulSoup(html_text, "lxml")
        title, price, mrp, in_stock, image_url = extract_generic_product_fields(soup, html_text)
        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract product price from {final_url}")
        host = urlparse(final_url).netloc.lower().removeprefix("www.")
        display = host.split(".")[0].capitalize() if host else self.platform_display
        return ProductSnapshot(
            platform=host.split(".")[0] or self.platform_key,
            platform_display=display,
            external_id=self.extract_product_id(final_url),
            title=title,
            url=final_url,
            current_price=price,
            mrp=mrp if (mrp and mrp >= price) else None,
            in_stock=in_stock,
            image_url=image_url,
            variant_key=variant_hint or "default",
        )
