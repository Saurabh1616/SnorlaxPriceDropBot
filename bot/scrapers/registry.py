"""Modular scraper registry for routing URLs and running cross-platform searches."""

from __future__ import annotations

import asyncio
import logging

from bot.scrapers.ajio import AjioScraper
from bot.scrapers.amazon import AmazonScraper
from bot.scrapers.base import BaseScraper, ProductSnapshot, SearchHit, clean_url
from bot.scrapers.flipkart import FlipkartScraper
from bot.scrapers.generic import GenericEcommerceScraper
from bot.scrapers.http_client import HttpClient
from bot.scrapers.meesho import MeeshoScraper
from bot.scrapers.myntra import MyntraScraper
from bot.scrapers.nykaa import NykaaScraper
from bot.scrapers.snapdeal import SnapdealScraper
from bot.scrapers.tatacliq import TataCliqScraper

log = logging.getLogger(__name__)


class ScraperRegistry:
    def __init__(self, http_client: HttpClient, settings: object = None) -> None:
        self.http = http_client
        self.settings = settings
        self.adapters: list[BaseScraper] = [
            AmazonScraper(http_client, settings),
            FlipkartScraper(http_client, settings),
            MeeshoScraper(http_client, settings),
            MyntraScraper(http_client, settings),
            AjioScraper(http_client, settings),
            NykaaScraper(http_client, settings),
            TataCliqScraper(http_client, settings),
            SnapdealScraper(http_client, settings),
        ]
        self.fallback = GenericEcommerceScraper(http_client, settings)

    def resolve(self, url: str) -> BaseScraper:
        normalized = clean_url(url)
        for adapter in self.adapters:
            if adapter.supports_url(normalized):
                return adapter
        return self.fallback

    def get_by_platform(self, platform_key: str) -> BaseScraper:
        for adapter in self.adapters:
            if adapter.platform_key == platform_key:
                return adapter
        return self.fallback

    async def fetch_product(
        self,
        url: str,
        *,
        variant_hint: str | None = None,
        bypass_cache: bool = False,
    ) -> ProductSnapshot:
        normalized = clean_url(url)
        if bypass_cache:
            self.http.clear_cache(normalized)
        scraper = self.resolve(normalized)
        return await scraper.fetch_product(normalized, variant_hint=variant_hint)

    async def search_all(
        self,
        query: str,
        *,
        exclude_platform: str | None = None,
        limit_per_site: int = 3,
        total_limit: int = 8,
    ) -> list[SearchHit]:
        searchable = [
            a
            for a in self.adapters
            if a.platform_key in {"amazon", "flipkart", "meesho", "myntra", "snapdeal"}
            and a.platform_key != exclude_platform
        ]
        tasks = [a.search(query, limit=limit_per_site) for a in searchable]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        hits: list[SearchHit] = []
        for adapter, res in zip(searchable, results, strict=False):
            if isinstance(res, Exception):
                log.debug("Search failed on %s for %r: %s", adapter.platform_key, query, res)
                continue
            hits.extend(res)

        hits.sort(key=lambda h: h.price if h.price is not None else float("inf"))
        return hits[:total_limit]

    def decorate_url(self, url: str, affiliate_enabled: bool = True) -> str:
        if not affiliate_enabled:
            return url
        return self.resolve(url).decorate_affiliate_url(url)
