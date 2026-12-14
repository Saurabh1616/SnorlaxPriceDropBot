"""Amazon.in scraper with ASIN extraction, PA-API hook, variant parsing, and search."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import UTC, datetime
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

_ASIN_RE = re.compile(r"/(?:dp|gp/product|gp/aw/d|o/ASIN|exec/obidos/ASIN)/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE)


class AmazonScraper(BaseScraper):
    platform_key = "amazon"
    platform_display = "Amazon.in"
    domains = ("amazon.in", "amzn.in", "amzn.to")

    def extract_product_id(self, url: str) -> str:
        m = _ASIN_RE.search(url)
        if m:
            return m.group(1).upper()
        parsed = urlparse(clean_url(url))
        qs = parse_qs(parsed.query)
        if "asin" in qs and qs["asin"]:
            return qs["asin"][0].upper()
        return hashlib.sha1(parsed.path.encode("utf-8")).hexdigest()[:12].upper()

    def decorate_affiliate_url(self, url: str) -> str:
        tag = getattr(self.settings, "amazon_partner_tag", "") if self.settings else ""
        if not tag:
            return url
        parsed = urlparse(url)
        qs = parse_qs(parsed.query, keep_blank_values=True)
        qs["tag"] = [tag]
        new_query = urlencode({k: v[0] for k, v in qs.items()})
        return urlunparse(parsed._replace(query=new_query))

    async def _try_paapi(self, asin: str) -> ProductSnapshot | None:
        """Use official Amazon PA-API 5.0 if credentials are configured."""
        if not self.settings:
            return None
        access_key = getattr(self.settings, "amazon_access_key", "")
        secret_key = getattr(self.settings, "amazon_secret_key", "")
        partner_tag = getattr(self.settings, "amazon_partner_tag", "")
        if not (access_key and secret_key and partner_tag and len(asin) == 10):
            return None

        host = "webservices.amazon.in"
        region = "eu-west-1"
        service = "ProductAdvertisingAPI"
        endpoint = f"https://{host}/paapi5/getitems"
        payload = json.dumps(
            {
                "ItemIds": [asin],
                "Resources": [
                    "Images.Primary.Large",
                    "ItemInfo.Title",
                    "Offers.Listings.Price",
                    "Offers.Listings.SavingBasis",
                    "Offers.Listings.Availability.Type",
                ],
                "PartnerTag": partner_tag,
                "PartnerType": "Associates",
                "Marketplace": "www.amazon.in",
            }
        )
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        canonical_headers = (
            f"content-encoding:amz-1.0\ncontent-type:application/json; charset=utf-8\n"
            f"host:{host}\nx-amz-date:{amz_date}\nx-amz-target:com.amazon.paapi5.v1.ProductAdvertisingAPIv1.GetItems\n"
        )
        signed_headers = "content-encoding;content-type;host;x-amz-date;x-amz-target"
        payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        canonical_req = f"POST\n/paapi5/getitems\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
        scope = f"{date_stamp}/{region}/{service}/aws4_request"
        str_to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n{hashlib.sha256(canonical_req.encode()).hexdigest()}"

        def _sign(k: bytes, m: str) -> bytes:
            return hmac.new(k, m.encode("utf-8"), hashlib.sha256).digest()

        k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
        k_region = _sign(k_date, region)
        k_service = _sign(k_region, service)
        k_signing = _sign(k_service, "aws4_request")
        sig = hmac.new(k_signing, str_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        auth = f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={signed_headers}, Signature={sig}"
        headers = {
            "content-encoding": "amz-1.0",
            "content-type": "application/json; charset=utf-8",
            "host": host,
            "x-amz-date": amz_date,
            "x-amz-target": "com.amazon.paapi5.v1.ProductAdvertisingAPIv1.GetItems",
            "Authorization": auth,
        }
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                r = await client.post(endpoint, content=payload, headers=headers)
                if r.status_code != 200:
                    return None
                data = r.json()
                items = (data.get("ItemsResult") or {}).get("Items") or []
                if not items:
                    return None
                item = items[0]
                title = ((item.get("ItemInfo") or {}).get("Title") or {}).get("DisplayValue") or f"Amazon {asin}"
                listing = ((item.get("Offers") or {}).get("Listings") or [{}])[0]
                price = parse_inr_price((listing.get("Price") or {}).get("Amount"))
                mrp = parse_inr_price((listing.get("SavingBasis") or {}).get("Amount"))
                if price is None:
                    return None
                img = (((item.get("Images") or {}).get("Primary") or {}).get("Large") or {}).get("URL")
                avail = ((listing.get("Availability") or {}).get("Type") or "").lower()
                return ProductSnapshot(
                    platform=self.platform_key,
                    platform_display=self.platform_display,
                    external_id=asin,
                    title=title,
                    url=item.get("DetailPageURL") or f"https://www.amazon.in/dp/{asin}",
                    current_price=price,
                    mrp=mrp,
                    in_stock=avail != "outofstock",
                    image_url=img,
                    source="paapi",
                )
        except Exception:
            return None

    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        target = clean_url(url)
        host = urlparse(target).netloc.lower()
        prefetched_html: str | None = None
        prefetched_url: str | None = None
        if "amzn.in" in host or "amzn.to" in host:
            try:
                prefetched_url, prefetched_html = await self.http.get_text(target, referer="https://www.amazon.in/")
                target = prefetched_url
            except Exception:
                target = await self.http.resolve_redirect(target)

        asin = self.extract_product_id(target)
        paapi_res = await self._try_paapi(asin)
        if paapi_res is not None:
            return paapi_res

        canonical = f"https://www.amazon.in/dp/{asin}" if len(asin) == 10 and asin.isalnum() else target
        if prefetched_html and prefetched_url and len(asin) == 10:
            final_url, html_text = canonical, prefetched_html
        else:
            final_url, html_text = await self.http.get_text(canonical, referer="https://www.amazon.in/")
        soup = BeautifulSoup(html_text, "lxml")

        title_el = soup.select_one("#productTitle") or soup.select_one("h1#title span") or soup.select_one("meta[property='og:title']")
        title = (
            title_el.get("content") if title_el and title_el.name == "meta" else (title_el.get_text(strip=True) if title_el else "")
        )
        if not title:
            title_tag = soup.find("title")
            title = title_tag.get_text(strip=True).replace("Amazon.in:", "").strip() if title_tag else ""

        price: float | None = None
        for sel in (
            "#corePriceDisplay_desktop_feature_div .a-price-whole",
            "#corePrice_feature_div .a-price-whole",
            "#priceblock_dealprice",
            "#priceblock_ourprice",
            ".a-price .a-offscreen",
            "span.apexPriceToPay .a-offscreen",
        ):
            el = soup.select_one(sel)
            if el:
                price = parse_inr_price(el.get_text(" ", strip=True))
                if price:
                    break

        mrp: float | None = None
        for sel in (
            "#corePriceDisplay_desktop_feature_div .basisPrice .a-offscreen",
            ".a-price.a-text-price .a-offscreen",
            "#listPrice",
        ):
            el = soup.select_one(sel)
            if el:
                mrp = parse_inr_price(el.get_text(" ", strip=True))
                if mrp:
                    break

        # JSON-LD fallback
        if price is None:
            for ld in extract_json_ld_products(soup):
                ld_price, ld_mrp, _ = parse_offer_from_json_ld(ld)
                if ld_price:
                    price = ld_price
                    mrp = mrp or ld_mrp
                    if not title:
                        title = str(ld.get("name") or "")
                    break

        if not title or price is None:
            raise ProductNotFoundError(f"Could not extract Amazon.in product details for {canonical}")

        avail_el = soup.select_one("#availability")
        avail_txt = avail_el.get_text(" ", strip=True).lower() if avail_el else ""
        in_stock = "currently unavailable" not in avail_txt and "out of stock" not in avail_txt

        img_el = soup.select_one("#landingImage") or soup.select_one("#imgBlkFront") or soup.select_one("meta[property='og:image']")
        image_url = None
        if img_el:
            image_url = img_el.get("data-old-hires") or img_el.get("src") or img_el.get("content")

        rating = None
        rating_el = soup.select_one("span[data-hook='rating-out-of-text']") or soup.select_one("#acrPopover")
        if rating_el:
            m = re.search(r"(\d\.\d)", rating_el.get_text(" ", strip=True))
            if m:
                rating = float(m.group(1))

        review_count = None
        rev_el = soup.select_one("#acrCustomerReviewText")
        if rev_el:
            digits = re.sub(r"[^\d]", "", rev_el.get_text())
            if digits:
                review_count = int(digits)

        variants: list[ProductVariant] = []
        for li in soup.select("#twister li[data-defaultasin], #tp-inline-twister-dim-values-container li[data-asin]")[:8]:
            v_asin = (li.get("data-defaultasin") or li.get("data-asin") or "").strip()
            label = li.get_text(" ", strip=True)
            if v_asin and label and len(label) <= 60:
                variants.append(
                    ProductVariant(
                        label=label,
                        url=f"https://www.amazon.in/dp/{v_asin}",
                        variant_key=v_asin,
                    )
                )

        return ProductSnapshot(
            platform=self.platform_key,
            platform_display=self.platform_display,
            external_id=self.extract_product_id(final_url) if len(asin) != 10 else asin,
            title=title,
            url=canonical,
            current_price=price,
            mrp=mrp if (mrp and mrp >= price) else None,
            in_stock=in_stock,
            image_url=image_url,
            rating=rating,
            review_count=review_count,
            variant_key=variant_hint or "default",
            variants=variants,
        )

    async def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        search_url = f"https://www.amazon.in/s?k={quote_plus(query)}"
        _, html_text = await self.http.get_text(search_url, referer="https://www.amazon.in/")
        soup = BeautifulSoup(html_text, "lxml")
        hits: list[SearchHit] = []
        for card in soup.select("div[data-component-type='s-search-result'][data-asin]"):
            asin = (card.get("data-asin") or "").strip()
            if not asin:
                continue
            title_el = card.select_one("h2 a span") or card.select_one("h2 span")
            price_el = card.select_one(".a-price .a-offscreen") or card.select_one(".a-price-whole")
            img_el = card.select_one("img.s-image")
            title = title_el.get_text(" ", strip=True) if title_el else ""
            price = parse_inr_price(price_el.get_text(" ", strip=True)) if price_el else None
            if not title or price is None:
                continue
            hits.append(
                SearchHit(
                    platform=self.platform_key,
                    platform_display=self.platform_display,
                    title=title,
                    url=f"https://www.amazon.in/dp/{asin}",
                    price=price,
                    image_url=img_el.get("src") if img_el else None,
                    external_id=asin,
                )
            )
            if len(hits) >= limit:
                break
        return hits
