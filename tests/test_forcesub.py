"""Tests for Force-Sub membership checks and persistent Try-Again token flow."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from telegram.error import BadRequest

from bot.services.forcesub import (
    build_forcesub_markup,
    consume_pending_forcesub,
    create_pending_forcesub,
    is_user_subscribed,
)


class FakeBot:
    def __init__(self, status: str = "member", raise_err: bool = False) -> None:
        self.status = status
        self.raise_err = raise_err

    async def get_chat_member(self, chat_id: str, user_id: int):
        if self.raise_err:
            raise BadRequest("Chat not found")
        return SimpleNamespace(status=self.status)


@pytest.mark.asyncio
async def test_is_user_subscribed():
    assert await is_user_subscribed(FakeBot("member"), "@Snorlax08", 123) is True
    assert await is_user_subscribed(FakeBot("administrator"), "@Snorlax08", 123) is True
    assert await is_user_subscribed(FakeBot("left"), "@Snorlax08", 123) is False
    assert await is_user_subscribed(FakeBot(raise_err=True), "@Snorlax08", 123) is False
    assert await is_user_subscribed(FakeBot("left"), "", 123) is True


@pytest.mark.asyncio
async def test_pending_forcesub_try_again_roundtrip(db):
    token = await create_pending_forcesub(
        db,
        user_id=555,
        chat_id=555,
        action_type="url",
        payload={"url": "https://www.amazon.in/dp/B0TEST1234"},
    )
    markup = build_forcesub_markup("https://t.me/Snorlax08", token)
    assert len(markup.inline_keyboard) == 2
    assert markup.inline_keyboard[1][0].callback_data == f"fs:retry:{token}"

    # Another user cannot consume this token
    assert await consume_pending_forcesub(db, token, 999) is None

    # Original user consumes it once
    data = await consume_pending_forcesub(db, token, 555)
    assert data is not None
    assert data["action_type"] == "url"
    assert data["payload"]["url"] == "https://www.amazon.in/dp/B0TEST1234"

    # Second consume returns None (one-time use)
    assert await consume_pending_forcesub(db, token, 555) is None
