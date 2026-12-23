"""Tests for voice summary text generation, localization, and menu keyboards."""

from __future__ import annotations

from datetime import datetime, timedelta

from bot.database.models import PriceHistory, Product
from bot.i18n import t
from bot.keyboards.inline import main_menu_keyboard, product_action_keyboard
from bot.services.analytics import analyze_price_history
from bot.services.voice import build_voice_summary_text


def _sample_product() -> tuple[Product, list[PriceHistory]]:
    now = datetime(2026, 6, 15, 12, 0, 0)
    prod = Product(
        id=7,
        platform="amazon",
        external_id="B0D7M4G3NP",
        variant_key="default",
        title="Samsung Galaxy Buds3 Pro Wireless Earbuds",
        url="https://www.amazon.in/dp/B0D7M4G3NP",
        current_price=16999.0,
        mrp=24999.0,
        in_stock=True,
        lowest_ever_price=15999.0,
        lowest_ever_at=now - timedelta(days=10),
        highest_ever_price=21999.0,
        last_checked_at=now,
        next_check_at=now + timedelta(hours=1),
    )
    hist = [
        PriceHistory(product_id=7, price=21999.0, recorded_at=now - timedelta(days=20)),
        PriceHistory(product_id=7, price=15999.0, recorded_at=now - timedelta(days=10)),
        PriceHistory(product_id=7, price=16999.0, recorded_at=now),
    ]
    return prod, hist


def test_voice_summary_text_en_and_hi():
    prod, hist = _sample_product()
    an = analyze_price_history(prod, hist, now=prod.last_checked_at)

    en_text = build_voice_summary_text(prod, an, lang="en")
    assert "Samsung Galaxy Buds3 Pro" in en_text
    assert "16999 rupees" in en_text
    assert "Deal score" in en_text

    hi_text = build_voice_summary_text(prod, an, lang="hi")
    assert "Samsung Galaxy Buds3 Pro" in hi_text
    assert "16999 रुपये" in hi_text


def test_main_menu_and_product_keyboards():
    menu_en = main_menu_keyboard("en")
    assert len(menu_en.inline_keyboard) == 3
    assert t("hi", "menu_watchlist") != t("en", "menu_watchlist")

    prod, _ = _sample_product()
    kb = product_action_keyboard(prod, tracked=None, buy_url=prod.url, lang="en")
    callbacks = [btn.callback_data for row in kb.inline_keyboard for btn in row if btn.callback_data]
    assert f"tr:voice:{prod.id}" in callbacks
    assert f"tr:card:{prod.id}" in callbacks
    assert f"tr:chart:{prod.id}" in callbacks
