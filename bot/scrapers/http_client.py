"""Resilient async HTTP client with Chrome TLS impersonation, proxy rotation, retries, and TTL cache."""

from __future__ import annotations

import asyncio
import itertools
import logging
import random
from dataclasses import dataclass
from urllib.parse import urlencode, urlparse

import httpx
from cachetools import TTLCache
from curl_cffi.requests import AsyncSession
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from bot.scrapers.base import ScraperBlockedError

log = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
]

IMPERSONATES = ("chrome124", "chrome120", "safari17_0")

BOT_CHALLENGE_MARKERS = (
    "api-services-support@amazon.com",
    "type the characters you see in this image",
    "enter the characters you see below",
    "sorry, we just need to make sure you're not a robot",
    "attention required! | cloudflare",
    "cf-browser-verification",
    "enable javascript and cookies to continue",
)


class TransientHttpError(Exception):
    pass


@dataclass
class HttpResponse:
    status_code: int
    url: str
    text: str


class HttpClient:
    """Shared async HTTP fetcher using curl_cffi browser impersonation, proxy pool, and TTL caching."""

    def __init__(
        self,
        *,
        proxies: list[str] | None = None,
        scraper_api_key: str = "",
        timeout_seconds: int = 20,
        cache_ttl_seconds: int = 600,
    ) -> None:
        self.proxies = list(proxies or [])
        self._proxy_cycle = itertools.cycle(self.proxies) if self.proxies else None
        self.scraper_api_key = (scraper_api_key or "").strip()
        self.timeout_seconds = timeout_seconds
        self._cache: TTLCache[str, tuple[str, str]] = TTLCache(maxsize=512, ttl=max(30, cache_ttl_seconds))
        self._domain_locks: dict[str, asyncio.Lock] = {}
        self._last_domain_hit: dict[str, float] = {}

    def _headers(self, referer: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-IN,en-GB;q=0.9,en;q=0.8,hi;q=0.7",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Upgrade-Insecure-Requests": "1",
        }
        if referer:
            headers["Referer"] = referer
        return headers

    def _next_proxy(self) -> str | None:
        if self._proxy_cycle is None:
            return None
        return next(self._proxy_cycle)

    async def _throttle_domain(self, url: str) -> None:
        host = urlparse(url).netloc.lower()
        lock = self._domain_locks.setdefault(host, asyncio.Lock())
        async with lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            last = self._last_domain_hit.get(host, 0.0)
            wait_for = 0.65 - (now - last)
            if wait_for > 0:
                await asyncio.sleep(wait_for + random.uniform(0.05, 0.25))
            self._last_domain_hit[host] = loop.time()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.8, min=0.8, max=5.0),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError, TransientHttpError, OSError)),
        reraise=True,
    )
    async def _raw_get(
        self, url: str, headers: dict[str, str] | None = None, proxy: str | None = None
    ) -> HttpResponse:
        imp = random.choice(IMPERSONATES)
        session_kwargs: dict = {
            "impersonate": imp,
            "timeout": self.timeout_seconds,
        }
        if proxy:
            session_kwargs["proxies"] = {"http": proxy, "https": proxy}

        async with AsyncSession(**session_kwargs) as session:
            resp = await session.get(url, headers=headers or self._headers(), allow_redirects=True)
            if resp.status_code in (429, 502, 503, 504):
                raise TransientHttpError(f"HTTP {resp.status_code} from {url}")
            return HttpResponse(status_code=resp.status_code, url=str(resp.url), text=resp.text)

    async def get_text(
        self,
        url: str,
        *,
        use_cache: bool = True,
        referer: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[str, str]:
        """Fetch (final_url, html_or_json_text) with caching, proxy rotation, and anti-bot checks."""
        if use_cache and url in self._cache:
            return self._cache[url]

        await self._throttle_domain(url)
        headers = self._headers(referer=referer)
        if extra_headers:
            headers.update(extra_headers)

        proxy = self._next_proxy()
        resp = await self._raw_get(url, headers=headers, proxy=proxy)
        text = resp.text
        final_url = str(resp.url)

        is_blocked = resp.status_code in (403, 429) or any(m in text.lower() for m in BOT_CHALLENGE_MARKERS)
        if is_blocked and self.scraper_api_key:
            log.info("Direct fetch blocked for %s, trying ScraperAPI fallback", url)
            api_url = "https://api.scraperapi.com/?" + urlencode(
                {"api_key": self.scraper_api_key, "url": url, "country_code": "in"}
            )
            resp2 = await self._raw_get(api_url, headers={"User-Agent": random.choice(USER_AGENTS)})
            if resp2.status_code < 400 and not any(m in resp2.text.lower() for m in BOT_CHALLENGE_MARKERS):
                text = resp2.text
                is_blocked = False

        if is_blocked:
            raise ScraperBlockedError(f"Site blocked automated access ({resp.status_code}) for {url}")

        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code} from {final_url}")

        if use_cache:
            self._cache[url] = (final_url, text)
        return final_url, text

    async def resolve_redirect(self, url: str) -> str:
        """Resolve shortlinks like amzn.in, fkrt.it, dl.flipkart.com using GET (HEAD often 404s on amzn.in)."""
        try:
            final_url, _ = await self.get_text(url, use_cache=True)
            return final_url
        except Exception:
            try:
                async with AsyncSession(impersonate="chrome124", timeout=12) as session:
                    resp = await session.get(url, allow_redirects=True)
                    return str(resp.url)
            except Exception:
                return url

    def clear_cache(self, url: str | None = None) -> None:
        if url:
            self._cache.pop(url, None)
        else:
            self._cache.clear()
