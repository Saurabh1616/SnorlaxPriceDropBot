"""Myntra scraper (__myx state + JSON-LD + search)."""

from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import quote_plus, urlparse

from bs4 import BeautifulSoup

from bot.scrapers.base import (
    BaseScraper,
    ProductNotFoundError,
    ProductSnapshot,
    ProductVariant,
    SearchHit,
    clean_url,
    extract_json_ld_products,
    parse_inr_price,
    parse_offer_from_json_ld,
)

_MYNTRA_ID_RE = re.compile(r"/(\d{5,12})/buy", re.IGNORECASE)
_MYX_RE = re.compile(r"window\.__myx\s*=\s*(\{.*?\})\s*(?:;|</script>)", re.DOTALL)


class MyntraScraper(BaseScraper):
    platform_key = "myntra"
    platform_display = "Myntra"
    domains = ("myntra.com",)

    def extract_product_id(self, url: str) -> str:
        m = _MYNTRA_ID_RE.search(url)
        if m:
            return m.group(1)
        return hashlib.sha1(urlparse(clean_url(url)).path.encode("utf-8")).hexdigest()[:12].upper()

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        final_url, html_text = await self.http.get_text(target, referer="https://www.myntra.com/")
        soup = BeautifulSoup(html_text, "lxml")

        title = ""
        price: float | None = None
        mrp: float | None = None
        image_url: str | None = None
        in_stock = True
        variants: list[ProductVariant] = []

        # 1. Embedded window.__myx JSON
        m = _MYX_RE.search(html_text)
        if m:
            try:
                myx = json.loads(m.group(1))
                pdp = myx.get("pdpData") or {}
                if isinstance(pdp, dict) and pdp:
                    brand = ((pdp.get("brand") or {}).get("name") or "").strip()
                    name = (pdp.get("name") or "").strip()
                    title = f"{brand} {name}".strip() if brand and brand.lower() not in name.lower() else name
                    p_obj = pdp.get("price") or {}
                    price = parse_inr_price(p_obj.get("discounted") or p_obj.get("mrp"))
                    mrp = parse_inr_price(p_obj.get("mrp"))
                    media = ((pdp.get("media") or {}).get("albums") or [{}])[0].get("images") or []
                    if media and isinstance(media[0], dict):
                        image_url = media[0].get("imageURL")
                    sizes = pdp.get("sizes") or []
                    for sz in sizes[:8]:
                        lbl = str(sz.get("label") or "").strip()
                        if lbl and sz.get("available"):
                            variants.append(ProductVariant(label=f"Size {lbl}", url=final_url, variant_key=f"size_{lbl}"))
                    in_stock = any(bool(s.get("available")) for s in sizes) if sizes else True
            except json.JSONDecodeError:
                pass

        # 2. JSON-LD fallback
        if price is None or not title:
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

        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract Myntra product details for {final_url}")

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
            variants=variants,
        )

    async def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        slug = quote_plus(query.strip().replace(" ", "-"))
        url = f"https://www.myntra.com/{slug}"
        _, html_text = await self.http.get_text(url, referer="https://www.myntra.com/")
        m = _MYX_RE.search(html_text)
        hits: list[SearchHit] = []
        if m:
            try:
                myx = json.loads(m.group(1))
                products = ((myx.get("searchData") or {}).get("results") or {}).get("products") or []
                for p in products[:limit]:
                    pid = str(p.get("productId") or "")
                    landing = p.get("landingPageUrl") or ""
                    price = parse_inr_price(p.get("price") or p.get("mrp"))
                    title = str(p.get("productName") or p.get("product") or "")
                    if not (title and landing and price):
                        continue
                    hits.append(
                        SearchHit(
                            platform=self.platform_key,
                            platform_display=self.platform_display,
                            title=title,
                            url=f"https://www.myntra.com/{landing.lstrip('/')}",
                            price=price,
                            mrp=parse_inr_price(p.get("mrp")),
                            image_url=p.get("searchImage"),
                            external_id=pid or None,
                        )
                    )
            except json.JSONDecodeError:
                pass
        return hits
