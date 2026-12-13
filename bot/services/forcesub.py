"""Force-subscribe check and persistent Try-Again pending request service."""

from __future__ import annotations

import json
import logging
from typing import Any

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, TelegramError

from bot.database.db import Database
from bot.database.repositories import PendingRequestRepository
from bot.i18n import t

log = logging.getLogger(__name__)


async def is_user_subscribed(bot: Bot, channel_id: str, user_id: int) -> bool:
    """Check whether user_id is currently a member of channel_id."""
    ch = (channel_id or "").strip()
    if not ch:
        return True
    try:
        member = await bot.get_chat_member(chat_id=ch, user_id=user_id)
        if member.status in ("member", "creator", "administrator"):
            return True
        if member.status == "restricted" and getattr(member, "is_member", False):
            return True
        return False
    except BadRequest as exc:
        log.warning("Force-sub check failed for channel=%s user=%s (ensure bot is channel admin): %s", ch, user_id, exc)
        return False
    except TelegramError as exc:
        log.warning("Telegram error during force-sub check: %s", exc)
        return False


def build_forcesub_markup(channel_link: str, token: str, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(t(lang, "btn_join"), url=channel_link)],
            [InlineKeyboardButton(t(lang, "btn_try_again"), callback_data=f"fs:retry:{token}")],
        ]
    )


async def create_pending_forcesub(
    db: Database,
    *,
    user_id: int,
    chat_id: int,
    action_type: str,
    payload: dict[str, Any],
) -> str:
    async with db.session() as session:
        return await PendingRequestRepository(session).create(
            user_id=user_id,
            chat_id=chat_id,
            action_type=action_type,
            payload=payload,
        )


async def consume_pending_forcesub(db: Database, token: str, user_id: int) -> dict[str, Any] | None:
    async with db.session() as session:
        req = await PendingRequestRepository(session).pop(token, user_id)
        if req is None:
            return None
        return {
            "action_type": req.action_type,
            "chat_id": req.chat_id,
            "payload": json.loads(req.payload_json),
        }
