"""Pytest fixtures for async database and mocked scrapers."""

from __future__ import annotations

import pytest_asyncio

from bot.database.db import Database


@pytest_asyncio.fixture
async def db():
    database = Database("sqlite+aiosqlite:///:memory:")
    await database.create_tables()
    try:
        yield database
    finally:
        await database.dispose()
