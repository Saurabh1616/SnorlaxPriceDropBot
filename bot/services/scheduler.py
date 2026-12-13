"""APScheduler background worker for periodic price checks and daily/weekly watchlist digests."""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import Bot
from telegram.error import TelegramError

from bot.config import Settings
from bot.database.db import Database
from bot.database.repositories import ProductRepository, TrackedItemRepository, UserRepository
from bot.services.analytics import analyze_price_history, format_inr
from bot.services.price_service import PriceService, format_drop_notification

log = logging.getLogger(__name__)


class MonitoringScheduler:
    def __init__(
        self,
        *,
        bot: Bot,
        db: Database,
        price_service: PriceService,
        settings: Settings,
    ) -> None:
        self.bot = bot
        self.db = db
        self.price_service = price_service
        self.settings = settings
        self.scheduler = AsyncIOScheduler()
        self._started = False

    def start(self) -> None:
        if self._started or not self.settings.scheduler_enabled:
            return
        self.scheduler.add_job(
            self.run_price_check_cycle,
            "interval",
            minutes=5,
            id="price_check_cycle",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.add_job(
            self.send_daily_digests,
            "cron",
            hour=9,
            minute=30,
            id="daily_digest",
            replace_existing=True,
        )
        self.scheduler.add_job(
            self.send_weekly_digests,
            "cron",
            day_of_week="sun",
            hour=10,
            minute=0,
            id="weekly_digest",
            replace_existing=True,
        )
        self.scheduler.start()
        self._started = True
        log.info("APScheduler monitoring jobs started")

    def stop(self) -> None:
        if self._started:
            self.scheduler.shutdown(wait=False)
            self._started = False

    async def run_price_check_cycle(self) -> int:
        """Check due products and send instant Telegram alerts on matching drops."""
        async with self.db.session() as session:
            due = list(await ProductRepository(session).list_due_for_check(limit=20))

        checked = 0
        for prod in due:
            try:
                updated, analysis, prev_price = await self.price_service.refresh_product(prod.id)
                checked += 1
                alerts = await self.price_service.evaluate_and_mark_alerts(updated, analysis, prev_price)
                for item, ev in alerts:
                    await self._send_alert(item.chat_id, item.user_id, updated, analysis, ev)
            except Exception as exc:
                log.warning("Scheduled check failed for product_id=%s (%s): %s", prod.id, prod.url, exc)
                async with self.db.session() as session:
                    await ProductRepository(session).mark_failure(prod.id)
        return checked

    async def _send_alert(self, chat_id: int, user_id: int, product, analysis, ev) -> None:
        lang = "en"
        affiliate_enabled = True
        async with self.db.session() as session:
            u = await UserRepository(session).get(user_id)
            if u:
                lang = u.language
                affiliate_enabled = u.affiliate_enabled

        buy_url = self.price_service.scrapers.decorate_url(product.url, affiliate_enabled=affiliate_enabled)
        msg = format_drop_notification(product, analysis, ev, buy_url, lang=lang)
        try:
            await self.bot.send_message(chat_id=chat_id, text=msg, parse_mode="HTML", disable_web_page_preview=False)
        except TelegramError as exc:
            log.warning("Failed to deliver alert to chat_id=%s: %s", chat_id, exc)

    async def send_daily_digests(self) -> None:
        await self._send_digests_for_frequency("daily")

    async def send_weekly_digests(self) -> None:
        await self._send_digests_for_frequency("weekly")

    async def _send_digests_for_frequency(self, frequency: str) -> None:
        async with self.db.session() as session:
            users = list(await UserRepository(session).list_digest_users(frequency))

        for user in users:
            async with self.db.session() as session:
                items = list(await TrackedItemRepository(session).list_for_chat(user.id, active_only=True))
                if not items:
                    continue
                lines = [f"📬 <b>Your {frequency.title()} Watchlist Summary</b>\n"]
                prod_repo = ProductRepository(session)
                for idx, item in enumerate(items[:10], start=1):
                    p = item.product
                    hist = await prod_repo.get_history(p.id, days=30)
                    an = analyze_price_history(p, hist)
                    lines.append(
                        f"{idx}. <b>{p.title[:48]}</b> ({p.platform})\n"
                        f"   💰 {format_inr(p.current_price)} · 30d Low {format_inr(an.low_30d)} · "
                        f"Score {an.deal_score}/10 (<i>{an.recommendation_action}</i>)"
                    )
            try:
                await self.bot.send_message(chat_id=user.id, text="\n".join(lines), parse_mode="HTML")
            except TelegramError as exc:
                log.debug("Digest send failed for user=%s: %s", user.id, exc)
