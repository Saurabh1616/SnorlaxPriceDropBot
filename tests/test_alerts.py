"""Tests for alert condition evaluation (target price, % drop, any drop, significant drop)."""

from __future__ import annotations

from bot.database.models import AlertMode, TrackedItem
from bot.services.price_service import evaluate_alert_trigger


def _item(mode: str, baseline: float = 10000.0, target_price=None, pct=None, last_notified=None) -> TrackedItem:
    return TrackedItem(
        id=1,
        chat_id=111,
        user_id=111,
        product_id=1,
        alert_mode=mode,
        baseline_price=baseline,
        target_price=target_price,
        target_drop_percent=pct,
        last_notified_price=last_notified,
    )


def test_target_price_alert():
    item = _item(AlertMode.TARGET_PRICE.value, baseline=10000.0, target_price=8500.0)
    assert evaluate_alert_trigger(item, 9000.0, 8800.0).triggered is False
    res = evaluate_alert_trigger(item, 8800.0, 8499.0)
    assert res.triggered is True
    assert "Target price" in res.reason


def test_percent_drop_alert():
    item = _item(AlertMode.PERCENT_DROP.value, baseline=10000.0, pct=15.0)
    assert evaluate_alert_trigger(item, 9000.0, 8800.0).triggered is False
    res = evaluate_alert_trigger(item, 9000.0, 8400.0)
    assert res.triggered is True
    assert res.drop_pct == 16.0


def test_significant_and_any_drop_and_dedup():
    sig = _item(AlertMode.SIGNIFICANT_DROP.value, baseline=1000.0)
    assert evaluate_alert_trigger(sig, 1000.0, 970.0, default_significant_pct=5.0).triggered is False
    assert evaluate_alert_trigger(sig, 1000.0, 940.0, default_significant_pct=5.0).triggered is True

    any_item = _item(AlertMode.ANY_DROP.value, baseline=1000.0, last_notified=950.0)
    # Must not re-trigger at same or higher price than last_notified
    assert evaluate_alert_trigger(any_item, 960.0, 950.0).triggered is False
    assert evaluate_alert_trigger(any_item, 950.0, 940.0).triggered is True
