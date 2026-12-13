"""Test webhook-mode application initialization (ensures SERVICES_KEY and tables exist)."""

from __future__ import annotations

import pytest

from bot.app_context import SERVICES_KEY
from bot.config import Settings
from main import build_application, shutdown_services


@pytest.mark.asyncio
async def test_webhook_init_populates_services_and_tables(monkeypatch):
    settings = Settings(
        bot_token="12345:TEST_TOKEN",
        database_url="sqlite+aiosqlite:///:memory:",
        scheduler_enabled=False,
    )
    app, db, init_fn = build_application(settings)

    async def fake_set_commands(self, *_args, **_kwargs):
        return True

    monkeypatch.setattr(type(app.bot), "set_my_commands", fake_set_commands)

    await init_fn(app)
    assert SERVICES_KEY in app.bot_data
    svc = app.bot_data[SERVICES_KEY]
    async with svc.db.session() as session:
        assert session is not None
    await shutdown_services(app, db)
