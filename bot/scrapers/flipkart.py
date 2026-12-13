"""Flipkart scraper with PID extraction, affiliate API hook, JSON-LD/state parsing, and search."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qs, quote_plus, urlencode, urlparse, urlunparse

import httpx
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

_ITM_RE = re.compile(r"/(itm[a-zA-Z0-9]+)", re.IGNORECASE)


class FlipkartScraper(BaseScraper):
    platform_key = "flipkart"
    platform_display = "Flipkart"
    domains = ("flipkart.com", "dl.flipkart.com", "fkrt.it")

    def extract_product_id(self, url: str) -> str:
        parsed = urlparse(clean_url(url))
        qs = parse_qs(parsed.query)
        if "pid" in qs and qs["pid"]:
            return qs["pid"][0].upper()
        m = _ITM_RE.search(parsed.path)
        if m:
            return m.group(1).upper()
        return hashlib.sha1(parsed.path.encode("utf-8")).hexdigest()[:12].upper()

    def decorate_affiliate_url(self, url: str) -> str:
        aff_id = getattr(self.settings, "flipkart_affiliate_id", "") if self.settings else ""
        if not aff_id:
            return url
        parsed = urlparse(url)
        qs = parse_qs(parsed.query, keep_blank_values=True)
        qs["affid"] = [aff_id]
        new_query = urlencode({k: v[0] for k, v in qs.items()})
        return urlunparse(parsed._replace(query=new_query))

    async def _try_affiliate_api(self, pid: str) -> ProductSnapshot | None:
        if not self.settings:
            return None
        aff_id = getattr(self.settings, "flipkart_affiliate_id", "")
        aff_token = getattr(self.settings, "flipkart_affiliate_token", "")
        if not (aff_id and aff_token and len(pid) >= 8):
            return None
        endpoint = f"https://affiliate-api.flipkart.net/affiliate/1.0/product.json?id={quote_plus(pid)}"
        headers = {"Fk-Affiliate-Id": aff_id, "Fk-Affiliate-Token": aff_token}
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                r = await client.get(endpoint, headers=headers)
                if r.status_code != 200:
                    return None
                info = r.json().get("productBaseInfoV1") or {}
                title = info.get("title")
                sp = info.get("flipkartSpecialPrice") or info.get("flipkartSellingPrice") or {}
                mrp_obj = info.get("maximumRetailPrice") or {}
                price = parse_inr_price(sp.get("amount"))
                if not title or price is None:
                    return None
                mrp = parse_inr_price(mrp_obj.get("amount"))
                img = ((info.get("imageUrls") or {}).get("400x400")) or ((info.get("imageUrls") or {}).get("200x200"))
                return ProductSnapshot(
                    platform=self.platform_key,
                    platform_display=self.platform_display,
                    external_id=pid,
                    title=title,
                    url=info.get("productUrl") or f"https://www.flipkart.com/product/p/item?pid={pid}",
                    current_price=price,
                    mrp=mrp,
                    in_stock=bool(info.get("inStock", True)),
                    image_url=img,
                    source="flipkart_api",
                )
        except Exception:
            return None

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        host = urlparse(target).netloc.lower()
        if "fkrt.it" in host or "dl.flipkart.com" in host:
            target = await self.http.resolve_redirect(target)

        pid = self.extract_product_id(target)
        api_res = await self._try_affiliate_api(pid)
        if api_res is not None:
            return api_res

        final_url, html_text = await self.http.get_text(target, referer="https://www.flipkart.com/")
        soup = BeautifulSoup(html_text, "lxml")

        title = ""
        price: float | None = None
        mrp: float | None = None
        in_stock = True
        image_url: str | None = None
        rating: float | None = None

        # 1. JSON-LD extraction (most stable on Flipkart)
        for ld in extract_json_ld_products(soup):
            title = str(ld.get("name") or title)
            ld_price, ld_mrp, ld_stock = parse_offer_from_json_ld(ld)
            if ld_price:
                price = ld_price
                mrp = ld_mrp
                in_stock = ld_stock
            img = ld.get("image")
            if isinstance(img, list) and img:
                image_url = str(img[0])
            elif isinstance(img, str):
                image_url = img
            agg = ld.get("aggregateRating") or {}
            if isinstance(agg, dict) and agg.get("ratingValue"):
                try:
                    rating = float(agg["ratingValue"])
                except (TypeError, ValueError):
                    pass
            if price:
                break

        # 2. CSS / meta fallbacks
        if not title:
            h1 = soup.select_one("h1") or soup.select_one("meta[property='og:title']")
            if h1:
                title = h1.get("content") if h1.name == "meta" else h1.get_text(" ", strip=True)

        if price is None:
            for sel in ("div.Nx9bqj.CxhGGd", "div._30jeq3._16Jk6d", "div.Nx9bqj", "div._30jeq3"):
                el = soup.select_one(sel)
                if el:
                    price = parse_inr_price(el.get_text(" ", strip=True))
                    if price:
                        break

        if mrp is None:
            for sel in ("div.yRaY8j.A6+E6v", "div._3I9_wc._2p6lqe", "div.yRaY8j"):
                el = soup.select_one(sel)
                if el:
                    mrp = parse_inr_price(el.get_text(" ", strip=True))
                    if mrp:
                        break

        if not image_url:
            og_img = soup.select_one("meta[property='og:image']")
            if og_img:
                image_url = og_img.get("content")

        if price is None:
            # Regex fallback in embedded initial state JSON
            m = re.search(r'"finalPrice"\s*:\s*\{\s*"value"\s*:\s*(\d+)', html_text)
            if m:
                price = parse_inr_price(m.group(1))

        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract Flipkart product details for {final_url}")

        variants: list[ProductVariant] = []
        for a in soup.select("a[href*='pid=']")[:8]:
            href = a.get("href") or ""
            label = a.get_text(" ", strip=True)
            if href and label and 1 <= len(label) <= 40:
                full_v = href if href.startswith("http") else f"https://www.flipkart.com{href}"
                v_pid = self.extract_product_id(full_v)
                if v_pid != pid:
                    variants.append(ProductVariant(label=label, url=full_v, variant_key=v_pid))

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
            rating=rating,
            variant_key=variant_hint or "default",
            variants=variants[:6],
        )

    async def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        url = f"https://www.flipkart.com/search?q={quote_plus(query)}"
        _, html_text = await self.http.get_text(url, referer="https://www.flipkart.com/")
        soup = BeautifulSoup(html_text, "lxml")
        hits: list[SearchHit] = []
        seen: set[str] = set()
        for card in soup.select("div[data-id]"):
            pid = (card.get("data-id") or "").strip()
            if not pid or pid in seen:
                continue
            link = card.select_one("a[href*='/p/']")
            if not link:
                continue
            title_el = card.select_one("div.KzDlHZ") or card.select_one("a.wjcEIp") or link
            price_el = card.select_one("div.Nx9bqj") or card.select_one("div._30jeq3")
            title = title_el.get_text(" ", strip=True) if title_el else ""
            price = parse_inr_price(price_el.get_text(" ", strip=True)) if price_el else None
            if not title or price is None:
                continue
            href = link.get("href") or ""
            full_url = href if href.startswith("http") else f"https://www.flipkart.com{href}"
            img = card.select_one("img")
            seen.add(pid)
            hits.append(
                SearchHit(
                    platform=self.platform_key,
                    platform_display=self.platform_display,
                    title=title,
                    url=full_url,
                    price=price,
                    image_url=img.get("src") if img else None,
                    external_id=pid,
                )
            )
            if len(hits) >= limit:
                break
        return hits
