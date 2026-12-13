"""Tests for 30-day price analytics, deal scoring, Indian formatting, and sale calendar."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from bot.database.models import PriceHistory, Product
from bot.services.analytics import analyze_price_history, format_analysis_message, format_inr
from bot.services.sales_calendar import detect_sale_window


def _make_product(cur: float, low_ever: float = 10000.0) -> Product:
    now = datetime(2026, 6, 15, 12, 0, 0)
    return Product(
        id=1,
        platform="amazon",
        external_id="B0TEST1234",
        variant_key="default",
        title="OnePlus Nord Buds 3",
        url="https://www.amazon.in/dp/B0TEST1234",
        current_price=cur,
        mrp=3999.0,
        in_stock=True,
        lowest_ever_price=low_ever,
        lowest_ever_at=now - timedelta(days=20),
        highest_ever_price=3499.0,
        last_checked_at=now,
        next_check_at=now + timedelta(hours=1),
    )


def test_format_inr_indian_grouping():
    assert format_inr(999) == "₹999"
    assert format_inr(14999) == "₹14,999"
    assert format_inr(129999) == "₹1,29,999"


def test_analyze_buy_now_near_low():
    now = datetime(2026, 6, 15, 12, 0, 0)
    prod = _make_product(2050.0, low_ever=1999.0)
    history = [
        PriceHistory(product_id=1, price=2999.0, recorded_at=now - timedelta(days=25)),
        PriceHistory(product_id=1, price=2699.0, recorded_at=now - timedelta(days=12)),
        PriceHistory(product_id=1, price=2499.0, recorded_at=now - timedelta(days=7)),
        PriceHistory(product_id=1, price=1999.0, recorded_at=now - timedelta(days=3)),
        PriceHistory(product_id=1, price=2050.0, recorded_at=now),
    ]
    an = analyze_price_history(prod, history, now=now)
    assert an.low_30d == 1999.0
    assert an.high_30d == 2999.0
    assert an.deal_score >= 8.0
    assert an.deal_quality == "Excellent"
    assert an.recommendation_action == "Buy now"
    assert an.change_7d_pct is not None and an.change_7d_pct < 0

    msg = format_analysis_message(prod, an, lang="en")
    assert "30-Day Low" in msg
    assert "Deal Score" in msg
    assert "Buy now" in msg


def test_analyze_wait_when_high_above_low():
    now = datetime(2026, 6, 15, 12, 0, 0)
    prod = _make_product(2800.0, low_ever=1999.0)
    history = [
        PriceHistory(product_id=1, price=1999.0, recorded_at=now - timedelta(days=20)),
        PriceHistory(product_id=1, price=2950.0, recorded_at=now - timedelta(days=7)),
        PriceHistory(product_id=1, price=2800.0, recorded_at=now),
    ]
    an = analyze_price_history(prod, history, now=now)
    assert an.recommendation_action == "Wait a few days"
    assert an.pct_above_30d_low > 20.0


def test_sales_calendar_detects_active_and_upcoming():
    active = detect_sale_window(today=date(2026, 10, 10))
    assert active.status == "active"
    assert "Great Indian Festival" in active.event_name

    upcoming = detect_sale_window(today=date(2026, 8, 2), lookahead_days=14)
    assert upcoming.status == "upcoming"
    assert upcoming.days_away == 4
