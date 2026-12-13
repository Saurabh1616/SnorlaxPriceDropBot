"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Telegram
    bot_token: str = Field(default="", alias="BOT_TOKEN")
    bot_name: str = Field(default="Snorlax Price Tracker", alias="BOT_NAME")
    admin_ids_raw: str = Field(default="", alias="ADMIN_IDS")

    # Force-sub
    channel_id: str = Field(default="@Snorlax08", alias="CHANNEL_ID")
    channel_link: str = Field(default="https://t.me/Snorlax08", alias="CHANNEL_LINK")

    # Webhook / HTTP server
    webhook_url: str = Field(default="", alias="WEBHOOK_URL")
    render_external_url: str = Field(default="", alias="RENDER_EXTERNAL_URL")
    webhook_path: str = Field(default="/webhook", alias="WEBHOOK_PATH")
    webhook_secret: str = Field(default="", alias="WEBHOOK_SECRET")
    port: int = Field(default=8080, alias="PORT")

    # Database
    database_url: str = Field(default="sqlite+aiosqlite:///storage/pricebot.db", alias="DATABASE_URL")
    auto_create_tables: bool = Field(default=True, alias="AUTO_CREATE_TABLES")

    # Scraping & Caching
    proxy_list_raw: str = Field(default="", alias="PROXY_LIST")
    scraper_api_key: str = Field(default="", alias="SCRAPER_API_KEY")
    scrape_timeout_seconds: int = Field(default=20, alias="SCRAPE_TIMEOUT_SECONDS")
    scrape_cache_ttl_seconds: int = Field(default=600, alias="SCRAPE_CACHE_TTL_SECONDS")
    user_rate_limit_per_minute: int = Field(default=12, alias="USER_RATE_LIMIT_PER_MINUTE")

    # Optional official APIs / Affiliate tags
    amazon_access_key: str = Field(default="", alias="AMAZON_ACCESS_KEY")
    amazon_secret_key: str = Field(default="", alias="AMAZON_SECRET_KEY")
    amazon_partner_tag: str = Field(default="", alias="AMAZON_PARTNER_TAG")
    flipkart_affiliate_id: str = Field(default="", alias="FLIPKART_AFFILIATE_ID")
    flipkart_affiliate_token: str = Field(default="", alias="FLIPKART_AFFILIATE_TOKEN")

    # Scheduler & Alerts
    high_priority_check_minutes: int = Field(default=30, alias="HIGH_PRIORITY_CHECK_MINUTES")
    normal_check_minutes: int = Field(default=60, alias="NORMAL_CHECK_MINUTES")
    default_significant_drop_pct: float = Field(default=5.0, alias="DEFAULT_SIGNIFICANT_DROP_PCT")
    scheduler_enabled: bool = Field(default=True, alias="SCHEDULER_ENABLED")

    # Logging
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_format: str = Field(default="text", alias="LOG_FORMAT")

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        url = (value or "").strip()
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://") :]
        if url.startswith("postgresql://") and "+asyncpg" not in url:
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
        return url

    @property
    def effective_webhook_url(self) -> str:
        url = (self.webhook_url or self.render_external_url or "").strip().rstrip("/")
        return url

    @property
    def normalized_webhook_path(self) -> str:
        return "/" + (self.webhook_path or "/webhook").strip().lstrip("/")

    @property
    def admin_ids(self) -> set[int]:
        ids: set[int] = set()
        for part in (self.admin_ids_raw or "").split(","):
            part = part.strip()
            if part.lstrip("-").isdigit():
                ids.add(int(part))
        return ids

    @property
    def proxies(self) -> list[str]:
        return [p.strip() for p in (self.proxy_list_raw or "").split(",") if p.strip()]

    def is_admin(self, user_id: int | None) -> bool:
        return bool(user_id is not None and user_id in self.admin_ids)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def ensure_runtime_dirs() -> None:
    os.makedirs("storage", exist_ok=True)
    os.makedirs("logs", exist_ok=True)
