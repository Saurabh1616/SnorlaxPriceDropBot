"""Entrypoint for Snorlax Price Drop Bot (Webhook + /health for Render, Polling for local dev)."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import signal
import sys
import time

from aiohttp import web
from telegram import BotCommand, BotCommandScopeChat, Update
from telegram.ext import Application, ApplicationBuilder, ContextTypes

from bot.app_context import SERVICES_KEY, AppServices
from bot.config import Settings, ensure_runtime_dirs, get_settings
from bot.database.db import Database
from bot.handlers import ALL_HANDLERS
from bot.scrapers.http_client import HttpClient
from bot.scrapers.registry import ScraperRegistry
from bot.services.price_service import PriceService
from bot.services.rate_limiter import SlidingWindowRateLimiter
from bot.services.scheduler import MonitoringScheduler

log = logging.getLogger(__name__)
BOOT_TIME = time.monotonic()


def setup_logging(level: str, fmt: str) -> None:
    lvl = getattr(logging, level.upper(), logging.INFO)
    if fmt.lower() == "json":
        class JsonFormatter(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                payload: dict[str, object] = {
                    "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
                    "level": record.levelname,
                    "logger": record.name,
                    "msg": record.getMessage(),
                }
                if record.exc_info:
                    payload["exc"] = self.formatException(record.exc_info)
                return json.dumps(payload)

        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logging.basicConfig(level=lvl, handlers=[handler], force=True)
    else:
        logging.basicConfig(
            level=lvl,
            format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            force=True,
        )


async def init_services(app: Application, settings: Settings, db: Database, price_service: PriceService, scrapers: ScraperRegistry, rate_limiter: SlidingWindowRateLimiter) -> None:
    """Initialize DB tables, scheduler, and bot_data services (idempotent for both webhook and polling)."""
    if SERVICES_KEY in app.bot_data:
        return
    if settings.auto_create_tables:
        await db.create_tables()
    scheduler = MonitoringScheduler(bot=app.bot, db=db, price_service=price_service, settings=settings)
    app.bot_data[SERVICES_KEY] = AppServices(
        settings=settings,
        db=db,
        scrapers=scrapers,
        price_service=price_service,
        rate_limiter=rate_limiter,
        scheduler=scheduler,
        started_at=BOOT_TIME,
    )
    scheduler.start()
    user_commands = [
        BotCommand("start", "Main menu & quick start"),
        BotCommand("check", "Analyze a product link or search"),
        BotCommand("compare", "Compare prices across Indian stores"),
        BotCommand("myproducts", "View & manage tracked products"),
        BotCommand("refresh", "Refresh prices for tracked items"),
        BotCommand("settings", "Language (EN/HI), Digest & Affiliate"),
        BotCommand("export", "Export watchlist as CSV"),
        BotCommand("about", "Bot details, privacy & stores"),
        BotCommand("ping", "Check bot latency & uptime"),
        BotCommand("help", "Supported sites & commands"),
    ]
    admin_commands = user_commands + [
        BotCommand("admin", "Admin stats & diagnostics"),
        BotCommand("forcecheck", "Run price check cycle now"),
        BotCommand("broadcast", "Send announcement to all users"),
    ]
    try:
        await app.bot.set_my_commands(user_commands)
        for admin_id in settings.admin_ids:
            try:
                await app.bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(admin_id))
            except Exception:
                pass
        await app.bot.set_my_short_description(
            "Track Indian e-commerce prices (Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa) with 30d charts & drop alerts."
        )
        await app.bot.set_my_description(
            "🛒 Snorlax Price Tracker — Your Smart Indian Shopping Assistant\n\n"
            "Send any product link or search query across Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq & Snapdeal.\n\n"
            "✨ Features:\n"
            "• 30-day Low / High / Average & Deal Score (0–10)\n"
            "• Buy Now or Wait advice + 5-day drop probability\n"
            "• PNG Price Charts, Deal Cards & Audio Summaries\n"
            "• Target Price & % Drop instant Telegram alerts\n\n"
            "Tap Start below to begin!"
        )
        await app.bot.set_my_short_description(
            "Amazon.in, Flipkart, Meesho, Myntra आदि पर कीमतें ट्रैक करें और 30-दिन के चार्ट व प्राइस ड्रॉप अलर्ट पाएं।",
            language_code="hi",
        )
    except Exception as exc:
        log.debug("Could not set bot profile metadata: %s", exc)


async def shutdown_services(app: Application, db: Database) -> None:
    svc: AppServices | None = app.bot_data.pop(SERVICES_KEY, None)
    if svc and svc.scheduler:
        svc.scheduler.stop()
    await db.dispose()


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.exception("Unhandled exception while processing update %s", update, exc_info=context.error)


def build_application(settings: Settings) -> tuple[Application, Database, callable]:
    ensure_runtime_dirs()
    db = Database(settings.database_url)
    http_client = HttpClient(
        proxies=settings.proxies,
        scraper_api_key=settings.scraper_api_key,
        timeout_seconds=settings.scrape_timeout_seconds,
        cache_ttl_seconds=settings.scrape_cache_ttl_seconds,
    )
    scrapers = ScraperRegistry(http_client, settings)
    price_service = PriceService(db, scrapers, settings)
    rate_limiter = SlidingWindowRateLimiter(max_requests=settings.user_rate_limit_per_minute, window_seconds=60)

    async def _init(app: Application) -> None:
        await init_services(app, settings, db, price_service, scrapers, rate_limiter)

    async def _shutdown(app: Application) -> None:
        await shutdown_services(app, db)

    app = (
        ApplicationBuilder()
        .token(settings.bot_token)
        .post_init(_init)
        .post_shutdown(_shutdown)
        .build()
    )
    app.add_error_handler(error_handler)
    for h in ALL_HANDLERS:
        app.add_handler(h)
    return app, db, _init


async def run_webhook_server(app: Application, settings: Settings, init_fn, db: Database) -> None:
    """Run PTB inside an aiohttp HTTP server with /health and Telegram webhook endpoint."""

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"status": "ok", "bot": settings.bot_name, "uptime_s": round(time.monotonic() - BOOT_TIME, 1)})

    async def telegram_webhook(request: web.Request) -> web.Response:
        if settings.webhook_secret:
            header = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if not hmac.compare_digest(header, settings.webhook_secret):
                return web.Response(status=403, text="forbidden")
        try:
            payload = await request.json()
        except Exception:
            return web.Response(status=400, text="bad json")
        update = Update.de_json(payload, app.bot)
        if update is not None:
            await app.update_queue.put(update)
        return web.Response(text="ok")

    web_app = web.Application()
    web_app.router.add_get("/", health)
    web_app.router.add_get("/health", health)
    web_app.router.add_post(settings.normalized_webhook_path, telegram_webhook)

    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", settings.port)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except (NotImplementedError, RuntimeError):
            pass

    target_url = f"{settings.effective_webhook_url}{settings.normalized_webhook_path}"
    try:
        async with app:
            await init_fn(app)
            await app.start()
            await site.start()
            await app.bot.set_webhook(
                url=target_url,
                allowed_updates=Update.ALL_TYPES,
                secret_token=settings.webhook_secret or None,
                drop_pending_updates=False,
            )
            log.info("Webhook server listening on 0.0.0.0:%s -> %s", settings.port, target_url)
            await stop_event.wait()
            await app.stop()
            await shutdown_services(app, db)
    finally:
        await runner.cleanup()


async def run_standby_health_server(settings: Settings) -> None:
    """Serve /health when deployed on Render before BOT_TOKEN is configured."""
    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"status": "waiting_for_bot_token", "bot": settings.bot_name})

    web_app = web.Application()
    web_app.router.add_get("/", health)
    web_app.router.add_get("/health", health)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", settings.port)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except (NotImplementedError, RuntimeError):
            pass
    try:
        await site.start()
        log.warning("BOT_TOKEN is not set yet. Serving standby /health on port %s.", settings.port)
        await stop_event.wait()
    finally:
        await runner.cleanup()


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level, settings.log_format)
    if not settings.bot_token:
        if settings.render_external_url:
            asyncio.run(run_standby_health_server(settings))
            return
        raise RuntimeError("BOT_TOKEN environment variable is required.")

    app, db, init_fn = build_application(settings)
    if settings.effective_webhook_url:
        asyncio.run(run_webhook_server(app, settings, init_fn, db))
    else:
        log.info("Starting bot in polling mode...")
        app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
