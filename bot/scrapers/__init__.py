"""E-commerce scrapers package."""

from bot.scrapers.base import (
    BaseScraper,
    ProductNotFoundError,
    ProductSnapshot,
    ProductVariant,
    ScraperBlockedError,
    ScraperError,
    SearchHit,
    parse_inr_price,
)
from bot.scrapers.http_client import HttpClient
from bot.scrapers.registry import ScraperRegistry

__all__ = [
    "BaseScraper",
    "HttpClient",
    "ProductNotFoundError",
    "ProductSnapshot",
    "ProductVariant",
    "ScraperBlockedError",
    "ScraperError",
    "ScraperRegistry",
    "SearchHit",
    "parse_inr_price",
]
