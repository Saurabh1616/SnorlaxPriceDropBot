"""Tests for price parsing, product ID extraction, and HTML/JSON-LD scrapers."""

from __future__ import annotations

import pytest

from bot.handlers.common import extract_first_url, extract_non_url_text
from bot.scrapers.amazon import AmazonScraper
from bot.scrapers.base import ScraperBlockedError, parse_inr_price
from bot.scrapers.flipkart import FlipkartScraper
from bot.scrapers.http_client import HttpClient
from bot.scrapers.meesho import MeeshoScraper
from bot.scrapers.myntra import MyntraScraper
from bot.scrapers.registry import ScraperRegistry


class StubHttp:
    def __init__(self, responses: dict[str, tuple[str, str]]) -> None:
        self.responses = responses

    async def get_text(self, url: str, **_kwargs):
        if url in self.responses:
            return self.responses[url]
        raise AssertionError(f"Unexpected URL: {url}")

    async def resolve_redirect(self, url: str) -> str:
        return url

    def clear_cache(self, url=None) -> None:
        pass


def test_parse_inr_price():
    assert parse_inr_price("₹1,29,999.00") == 129999.0
    assert parse_inr_price("Rs. 1,499") == 1499.0
    assert parse_inr_price("INR 549") == 549.0
    assert parse_inr_price(2499) == 2499.0
    assert parse_inr_price("free") is None


def test_product_id_extraction():
    http = HttpClient()
    reg = ScraperRegistry(http)
    assert reg.resolve("https://www.amazon.in/dp/B0CHX1W1XY/ref=sr_1").extract_product_id("https://www.amazon.in/dp/B0CHX1W1XY/ref=sr_1") == "B0CHX1W1XY"
    assert reg.resolve("https://www.flipkart.com/apple-iphone-16/p/itm123?pid=MOBH4DQFG8").extract_product_id("https://www.flipkart.com/apple-iphone-16/p/itm123?pid=MOBH4DQFG8") == "MOBH4DQFG8"
    assert reg.resolve("https://www.meesho.com/cotton-kurti/p/5abcde").extract_product_id("https://www.meesho.com/cotton-kurti/p/5abcde") == "5ABCDE"
    assert reg.resolve("https://www.myntra.com/shoes/nike/12345678/buy").extract_product_id("https://www.myntra.com/shoes/nike/12345678/buy") == "12345678"


@pytest.mark.asyncio
async def test_amazon_scraper_parses_html():
    html = """
    <html><body>
      <span id="productTitle">Apple iPhone 16 (128 GB) - Black</span>
      <div id="corePriceDisplay_desktop_feature_div">
        <span class="a-price-whole">72,900</span>
        <span class="basisPrice"><span class="a-offscreen">₹79,900</span></span>
      </div>
      <div id="availability">In stock</div>
    </body></html>
    """
    url = "https://www.amazon.in/dp/B0CHX1W1XY"
    scraper = AmazonScraper(StubHttp({url: (url, html)}))
    snap = await scraper.fetch_product(url)
    assert snap.external_id == "B0CHX1W1XY"
    assert snap.current_price == 72900.0
    assert snap.mrp == 79900.0
    assert snap.in_stock is True


@pytest.mark.asyncio
async def test_flipkart_scraper_parses_json_ld():
    html = """
    <html><head>
      <script type="application/ld+json">
      {"@type": "Product", "name": "Sony WH-1000XM5", "offers": {"@type": "Offer", "price": "24990", "availability": "https://schema.org/InStock"}}
      </script>
    </head><body></body></html>
    """
    url = "https://www.flipkart.com/sony-xm5/p/itm99?pid=ACCHXM5"
    scraper = FlipkartScraper(StubHttp({url: (url, html)}))
    snap = await scraper.fetch_product(url)
    assert snap.external_id == "ACCHXM5"
    assert snap.title == "Sony WH-1000XM5"
    assert snap.current_price == 24990.0


@pytest.mark.asyncio
async def test_meesho_and_myntra_scrapers():
    meesho_html = '<html><script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"product":{"name":"Cotton Kurta","min_catalog_price":499,"max_product_price":999}}}}</script></html>'
    m_url = "https://www.meesho.com/kurta/p/9xyz12"
    meesho = MeeshoScraper(StubHttp({m_url: (m_url, meesho_html)}))
    m_snap = await meesho.fetch_product(m_url)
    assert m_snap.current_price == 499.0
    assert m_snap.mrp == 999.0

    myntra_html = '<script>window.__myx = {"pdpData":{"brand":{"name":"Nike"},"name":"Air Max","price":{"discounted":5495,"mrp":7995},"sizes":[{"label":"9","available":true}]}};</script>'
    my_url = "https://www.myntra.com/shoes/nike/9876543/buy"
    myntra = MyntraScraper(StubHttp({my_url: (my_url, myntra_html)}))
    my_snap = await myntra.fetch_product(my_url)
    assert my_snap.title == "Nike Air Max"
    assert my_snap.current_price == 5495.0
    assert len(my_snap.variants) == 1


@pytest.mark.asyncio
async def test_http_client_detects_bot_challenge(monkeypatch):
    client = HttpClient(cache_ttl_seconds=30)

    class FakeResp:
        status_code = 200
        url = "https://www.amazon.in/dp/B000"
        text = "<html>Enter the characters you see below</html>"

    async def fake_raw_get(url, headers=None, proxy=None):
        return FakeResp()

    monkeypatch.setattr(client, "_raw_get", fake_raw_get)
    with pytest.raises(ScraperBlockedError):
        await client.get_text("https://www.amazon.in/dp/B000", use_cache=False)


def test_extract_url_and_hint_from_share_text():
    msg = (
        "Samsung Galaxy Buds3 Pro Wireless Earbuds, Powered by Galaxy AI, IP57, "
        "Active Noise Cancellation, Silver https://amzn.in/d/09zi8mpw"
    )
    assert extract_first_url(msg) == "https://amzn.in/d/09zi8mpw"
    assert extract_non_url_text(msg) == "Samsung Galaxy Buds3 Pro Wireless Earbuds"
