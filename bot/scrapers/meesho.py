"""Meesho scraper (__NEXT_DATA__ + JSON-LD + search)."""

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
    SearchHit,
    clean_url,
    extract_json_ld_products,
    parse_inr_price,
    parse_offer_from_json_ld,
)

_MEESHO_ID_RE = re.compile(r"/p/([a-zA-Z0-9]+)", re.IGNORECASE)


class MeeshoScraper(BaseScraper):
    platform_key = "meesho"
    platform_display = "Meesho"
    domains = ("meesho.com",)

    def extract_product_id(self, url: str) -> str:
        m = _MEESHO_ID_RE.search(url)
        if m:
            return m.group(1).upper()
        return hashlib.sha1(urlparse(clean_url(url)).path.encode("utf-8")).hexdigest()[:12].upper()

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        final_url, html_text = await self.http.get_text(target, referer="https://www.meesho.com/")
        soup = BeautifulSoup(html_text, "lxml")

        title = ""
        price: float | None = None
        mrp: float | None = None
        image_url: str | None = None
        in_stock = True

        # 1. Try __NEXT_DATA__
        next_script = soup.find("script", id="__NEXT_DATA__")
        if next_script and next_script.string:
            try:
                nd = json.loads(next_script.string)
                props = (nd.get("props") or {}).get("pageProps") or {}
                prod = props.get("product") or props.get("initialState", {}).get("product", {}).get("details", {}).get("data") or {}
                if isinstance(prod, dict):
                    title = str(prod.get("name") or prod.get("title") or "")
                    price = parse_inr_price(prod.get("min_catalog_price") or prod.get("price") or prod.get("discounted_price"))
                    mrp = parse_inr_price(prod.get("max_product_price") or prod.get("mrp"))
                    imgs = prod.get("images") or []
                    if isinstance(imgs, list) and imgs:
                        image_url = str(imgs[0])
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

        # 3. Meta/HTML fallback
        if not title:
            h1 = soup.select_one("h1") or soup.select_one("meta[property='og:title']")
            if h1:
                title = h1.get("content") if h1.name == "meta" else h1.get_text(" ", strip=True)
        if price is None:
            for el in soup.select("h4, span, div"):
                txt = el.get_text(" ", strip=True)
                if "₹" in txt and len(txt) < 25:
                    price = parse_inr_price(txt)
                    if price:
                        break

        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract Meesho product details for {final_url}")

        return ProductSnapshot(
            platform=self.platform_key,
            platform_display=self.platform_display,
            external_id=self.extract_product_id(final_url),
            title=title.strip(),
            url=final_url,
            current_price=price,
            mrp=mrp if (mrp and mrp >= price) else None,
            in_stock=in_stock,
            image_url=image_url,
            variant_key=variant_hint or "default",
        )

    async def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        url = f"https://www.meesho.com/search?q={quote_plus(query)}"
        _, html_text = await self.http.get_text(url, referer="https://www.meesho.com/")
        soup = BeautifulSoup(html_text, "lxml")
        hits: list[SearchHit] = []
        for a in soup.select("a[href*='/p/']"):
            href = a.get("href") or ""
            full_url = href if href.startswith("http") else f"https://www.meesho.com{href}"
            txt = a.get_text(" ", strip=True)
            price = parse_inr_price(txt)
            p_tag = a.select_one("p")
            title = p_tag.get_text(" ", strip=True) if p_tag else txt
            if not title or price is None:
                continue
            img = a.select_one("img")
            hits.append(
                SearchHit(
                    platform=self.platform_key,
                    platform_display=self.platform_display,
                    title=title[:140],
                    url=full_url,
                    price=price,
                    image_url=img.get("src") if img else None,
                    external_id=self.extract_product_id(full_url),
                )
            )
            if len(hits) >= limit:
                break
        return hits
