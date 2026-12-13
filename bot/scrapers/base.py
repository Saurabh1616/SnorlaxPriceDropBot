"""Base scraper contracts, normalized data models, and Indian price parsing helpers."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup


class ScraperError(Exception):
    """Base error for scraper failures."""


class ScraperBlockedError(ScraperError):
    """Raised when the target site presents a CAPTCHA / anti-bot wall or HTTP 403/429."""


class ProductNotFoundError(ScraperError):
    """Raised when a product page returns 404 or lacks a valid product/price."""


@dataclass
class ProductVariant:
    label: str
    url: str
    variant_key: str
    price: float | None = None


@dataclass
class ProductSnapshot:
    platform: str
    platform_display: str
    external_id: str
    title: str
    url: str
    current_price: float
    mrp: float | None = None
    currency: str = "INR"
    in_stock: bool = True
    image_url: str | None = None
    rating: float | None = None
    review_count: int | None = None
    variant_key: str = "default"
    variants: list[ProductVariant] = field(default_factory=list)
    source: str = "scrape"


@dataclass
class SearchHit:
    platform: str
    platform_display: str
    title: str
    url: str
    price: float | None = None
    mrp: float | None = None
    image_url: str | None = None
    external_id: str | None = None


_PRICE_NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d{1,2})?)")


def parse_inr_price(raw: Any) -> float | None:
    """Parse INR price strings like '₹1,29,999.00', 'Rs. 1,499', or numeric values."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if 1.0 <= val <= 50_000_000.0 else None
    text = str(raw).strip()
    if not text:
        return None
    # Strip currency symbols and whitespace
    text = text.replace("\xa0", " ").replace("₹", "").replace("INR", "").replace("Rs.", "").replace("Rs", "")
    m = _PRICE_NUM_RE.search(text)
    if not m:
        return None
    num_str = m.group(1).replace(",", "")
    try:
        val = float(num_str)
    except ValueError:
        return None
    return val if 1.0 <= val <= 50_000_000.0 else None


def extract_json_ld_products(soup: BeautifulSoup) -> list[dict[str, Any]]:
    """Extract Schema.org Product / Offer objects from <script type='application/ld+json'> tags."""
    products: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop(0)
            if not isinstance(item, dict):
                continue
            if "@graph" in item and isinstance(item["@graph"], list):
                stack.extend(item["@graph"])
            item_type = item.get("@type", "")
            if isinstance(item_type, list):
                is_prod = any(str(t).lower() == "product" for t in item_type)
            else:
                is_prod = str(item_type).lower() == "product"
            if is_prod:
                products.append(item)
    return products


def parse_offer_from_json_ld(ld: dict[str, Any]) -> tuple[float | None, float | None, bool]:
    """Return (price, mrp, in_stock) from a Schema.org Product dict."""
    offers = ld.get("offers")
    if isinstance(offers, list) and offers:
        offers = offers[0]
    if not isinstance(offers, dict):
        return None, None, True
    if "offers" in offers and isinstance(offers["offers"], list) and offers["offers"]:
        offers = offers["offers"][0]
    price = (
        parse_inr_price(offers.get("price"))
        or parse_inr_price(offers.get("lowPrice"))
        or parse_inr_price((offers.get("priceSpecification") or {}).get("price") if isinstance(offers.get("priceSpecification"), dict) else None)
    )
    mrp = parse_inr_price(offers.get("highPrice"))
    avail = str(offers.get("availability", "")).lower()
    in_stock = "outofstock" not in avail and "soldout" not in avail
    return price, mrp, in_stock


def clean_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.scheme:
        return "https://" + url.strip()
    return url.strip()


class BaseScraper(ABC):
    """Modular adapter interface for every Indian e-commerce platform."""

    platform_key: str = "generic"
    platform_display: str = "Web Store"
    domains: tuple[str, ...] = ()

    def __init__(self, http_client: Any, settings: Any = None) -> None:
        self.http = http_client
        self.settings = settings

    @classmethod
    def supports_url(cls, url: str) -> bool:
        host = urlparse(clean_url(url)).netloc.lower().removeprefix("www.")
        return any(host == d or host.endswith("." + d) for d in cls.domains)

    @abstractmethod
    def extract_product_id(self, url: str) -> str:
        """Return a stable platform product identifier (e.g. ASIN, pid, style ID)."""

    @abstractmethod
    async def fetch_product(self, url: str, variant_hint: str | None = None) -> ProductSnapshot:
        """Fetch live product metadata and price."""

    async def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        """Search products on this platform. Subclasses override where supported."""
        return []

    def decorate_affiliate_url(self, url: str) -> str:
        """Optional affiliate link enrichment controlled by user preference and env vars."""
        return url
