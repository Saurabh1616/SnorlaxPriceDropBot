"""Shared application services container attached to PTB bot_data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from telegram.ext import ContextTypes

from bot.config import Settings
from bot.database.db import Database
from bot.scrapers.registry import ScraperRegistry
from bot.services.price_service import PriceService
from bot.services.rate_limiter import SlidingWindowRateLimiter

if TYPE_CHECKING:
    from bot.services.scheduler import MonitoringScheduler


@dataclass
class AppServices:
    settings: Settings
    db: Database
    scrapers: ScraperRegistry
    price_service: PriceService
    rate_limiter: SlidingWindowRateLimiter
    scheduler: MonitoringScheduler | None = None
    started_at: float = 0.0


SERVICES_KEY = "app_services"


def get_services(context: ContextTypes.DEFAULT_TYPE) -> AppServices:
    return context.application.bot_data[SERVICES_KEY]
