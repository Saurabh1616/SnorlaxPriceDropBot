"""Tests for Matplotlib price history chart and deal card PNG rendering."""

from __future__ import annotations

from datetime import datetime, timedelta

from bot.database.models import PriceHistory, Product
from bot.services.analytics import analyze_price_history
from bot.services.charts import render_deal_card, render_price_chart


def test_render_chart_and_deal_card_produce_valid_png():
    now = datetime(2026, 6, 15, 12, 0, 0)
    prod = Product(
        id=1,
        platform="flipkart",
        external_id="MOB123",
        variant_key="default",
        title="Samsung Galaxy S24 5G (256 GB)",
        url="https://www.flipkart.com/s24/p/itm?pid=MOB123",
        current_price=54999.0,
        mrp=79999.0,
        in_stock=True,
        lowest_ever_price=52999.0,
        lowest_ever_at=now - timedelta(days=10),
        highest_ever_price=69999.0,
        last_checked_at=now,
        next_check_at=now,
    )
    hist = [
        PriceHistory(product_id=1, price=68999.0, recorded_at=now - timedelta(days=20)),
        PriceHistory(product_id=1, price=59999.0, recorded_at=now - timedelta(days=10)),
        PriceHistory(product_id=1, price=54999.0, recorded_at=now),
    ]
    an = analyze_price_history(prod, hist, now=now)

    chart = render_price_chart(prod, hist, an)
    assert chart.read(8) == b"\x89PNG\r\n\x1a\n"

    card = render_deal_card(prod, an)
    assert card.read(8) == b"\x89PNG\r\n\x1a\n"
