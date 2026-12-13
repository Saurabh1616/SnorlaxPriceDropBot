"""Core price tracking, alert evaluation, and notification formatting service."""

from __future__ import annotations

import html
import logging
from dataclasses import dataclass

from bot.config import Settings
from bot.database.db import Database
from bot.database.models import AlertMode, Product, TrackedItem
from bot.database.repositories import ProductRepository, TrackedItemRepository
from bot.scrapers.base import ProductSnapshot, SearchHit
from bot.scrapers.registry import ScraperRegistry
from bot.services.analytics import PriceAnalysis, analyze_price_history, format_inr

log = logging.getLogger(__name__)


@dataclass
class AlertEvaluation:
    triggered: bool
    reason: str = ""
    drop_pct: float = 0.0
    reference_price: float = 0.0


def evaluate_alert_trigger(
    item: TrackedItem,
    previous_price: float | None,
    new_price: float,
    *,
    default_significant_pct: float = 5.0,
) -> AlertEvaluation:
    """Determine if a price update should trigger a notification for a TrackedItem."""
    ref = previous_price if previous_price is not None else item.baseline_price
    if ref <= 0:
        return AlertEvaluation(triggered=False)

    # Deduplicate: don't alert repeatedly at the same or higher price than last alert
    if item.last_notified_price is not None and new_price >= item.last_notified_price:
        return AlertEvaluation(triggered=False)

    mode = item.alert_mode
    drop_from_ref = (ref - new_price) / ref * 100.0
    drop_from_base = (item.baseline_price - new_price) / item.baseline_price * 100.0 if item.baseline_price > 0 else 0.0

    if mode == AlertMode.TARGET_PRICE.value:
        if item.target_price is not None and new_price <= item.target_price:
            return AlertEvaluation(
                triggered=True,
                reason=f"Target price {format_inr(item.target_price)} reached!",
                drop_pct=max(0.0, drop_from_base),
                reference_price=item.baseline_price,
            )
        return AlertEvaluation(triggered=False)

    if mode == AlertMode.PERCENT_DROP.value:
        req_pct = item.target_drop_percent or default_significant_pct
        if drop_from_base >= req_pct:
            return AlertEvaluation(
                triggered=True,
                reason=f"Dropped {drop_from_base:.1f}% (alert threshold: {req_pct:.1f}%)",
                drop_pct=drop_from_base,
                reference_price=item.baseline_price,
            )
        return AlertEvaluation(triggered=False)

    if mode == AlertMode.SIGNIFICANT_DROP.value:
        if new_price < ref and drop_from_ref >= default_significant_pct:
            return AlertEvaluation(
                triggered=True,
                reason=f"Significant drop of {drop_from_ref:.1f}%",
                drop_pct=drop_from_ref,
                reference_price=ref,
            )
        return AlertEvaluation(triggered=False)

    # Default: ANY_DROP
    if new_price < ref:
        return AlertEvaluation(
            triggered=True,
            reason=f"Price dropped by {drop_from_ref:.1f}%",
            drop_pct=drop_from_ref,
            reference_price=ref,
        )
    return AlertEvaluation(triggered=False)


def format_drop_notification(
    product: Product,
    analysis: PriceAnalysis,
    eval_res: AlertEvaluation,
    buy_url: str,
    lang: str = "en",
) -> str:
    title = html.escape(product.title[:150])
    reason = analysis.recommendation_reason_hi if lang == "hi" else analysis.recommendation_reason_en
    header = "🚨 <b>PRICE DROP ALERT!</b>" if lang == "en" else "🚨 <b>कीमत में गिरावट अलर्ट!</b>"
    return (
        f"{header}\n\n"
        f"📦 <b>{title}</b>\n"
        f"🛒 Platform: <b>{html.escape(product.platform.capitalize())}</b>\n"
        f"💸 Old Price: <s>{format_inr(eval_res.reference_price)}</s> → New Price: <b>{format_inr(product.current_price)}</b> "
        f"(<b>-{eval_res.drop_pct:.1f}%</b>)\n"
        f"🔔 Trigger: {html.escape(eval_res.reason)}\n\n"
        f"⭐ Deal Score: <b>{analysis.deal_score}/10</b> ({analysis.deal_quality})\n"
        f"🧠 Advice: <b>{analysis.recommendation_action}</b> — {html.escape(reason)}\n"
        f"🔗 <a href=\"{html.escape(buy_url)}\">Open Product Page</a>"
    )


class PriceService:
    def __init__(self, db: Database, scrapers: ScraperRegistry, settings: Settings) -> None:
        self.db = db
        self.scrapers = scrapers
        self.settings = settings

    async def fetch_and_record(
        self,
        url: str,
        *,
        variant_hint: str | None = None,
        bypass_cache: bool = False,
    ) -> tuple[Product, PriceAnalysis, float | None]:
        snap: ProductSnapshot = await self.scrapers.fetch_product(
            url, variant_hint=variant_hint, bypass_cache=bypass_cache
        )
        variants_payload = [
            {"label": v.label, "url": v.url, "variant_key": v.variant_key} for v in snap.variants
        ] if snap.variants else None

        async with self.db.session() as session:
            prod_repo = ProductRepository(session)
            product, prev_price = await prod_repo.upsert_snapshot(
                platform=snap.platform,
                external_id=snap.external_id,
                variant_key=snap.variant_key,
                title=snap.title,
                url=snap.url,
                current_price=snap.current_price,
                mrp=snap.mrp,
                image_url=snap.image_url,
                in_stock=snap.in_stock,
                rating=snap.rating,
                review_count=snap.review_count,
                variants=variants_payload,
                check_interval_minutes=self.settings.normal_check_minutes,
            )
            history = await prod_repo.get_history(product.id, days=30)
            analysis = analyze_price_history(product, history)
            return product, analysis, prev_price

    async def refresh_product(self, product_id: int) -> tuple[Product, PriceAnalysis, float | None]:
        async with self.db.session() as session:
            product = await ProductRepository(session).get(product_id)
            if product is None:
                raise ValueError("Product not found")
            url = product.url
            variant_key = None if product.variant_key == "default" else product.variant_key
        return await self.fetch_and_record(url, variant_hint=variant_key, bypass_cache=True)

    async def get_product_analysis(self, product_id: int) -> tuple[Product, PriceAnalysis, list] | None:
        async with self.db.session() as session:
            prod_repo = ProductRepository(session)
            product = await prod_repo.get(product_id)
            if product is None:
                return None
            history = list(await prod_repo.get_history(product_id, days=30))
            analysis = analyze_price_history(product, history)
            return product, analysis, history

    async def search_products(
        self, query: str, *, exclude_platform: str | None = None, limit: int = 6
    ) -> list[SearchHit]:
        return await self.scrapers.search_all(query, exclude_platform=exclude_platform, total_limit=limit)

    async def evaluate_and_mark_alerts(
        self, product: Product, analysis: PriceAnalysis, prev_price: float | None
    ) -> list[tuple[TrackedItem, AlertEvaluation]]:
        """Check all active watchers for this product and update last_notified_price when triggered."""
        triggered_list: list[tuple[TrackedItem, AlertEvaluation]] = []
        async with self.db.session() as session:
            repo = TrackedItemRepository(session)
            items = await repo.list_active_for_product(product.id)
            for item in items:
                ev = evaluate_alert_trigger(
                    item,
                    prev_price,
                    product.current_price,
                    default_significant_pct=self.settings.default_significant_drop_pct,
                )
                if ev.triggered:
                    item.last_notified_price = product.current_price
                    triggered_list.append((item, ev))
        return triggered_list
