"""Shared handler helpers: user upsert, group permissions, URL extraction, and force-sub guard."""

from __future__ import annotations

import logging
import re
from typing import Any

from telegram import ChatMember, Message, Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from bot.app_context import AppServices
from bot.database.models import User
from bot.database.repositories import UserRepository
from bot.i18n import t
from bot.services.forcesub import build_forcesub_markup, create_pending_forcesub, is_user_subscribed

log = logging.getLogger(__name__)

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def extract_first_url(text: str) -> str | None:
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(".,);]") if m else None


def extract_non_url_text(text: str) -> str:
    """Strip URLs and common share noise from a message to obtain a clean product search query."""
    cleaned = URL_RE.sub(" ", text or "")
    cleaned = re.sub(r"\b(check out|take a look at|on amazon|on flipkart)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -:|,.")
    if "," in cleaned:
        first_clause = cleaned.split(",", 1)[0].strip()
        if len(first_clause.split()) >= 3:
            cleaned = first_clause
    words = cleaned.split()
    return " ".join(words[:6]) if words else ""


async def load_user(services: AppServices, update: Update) -> User:
    tg_user = update.effective_user
    assert tg_user is not None
    async with services.db.session() as session:
        return await UserRepository(session).upsert(
            tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name,
        )


async def is_group_admin_or_private(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or user is None:
        return False
    if chat.type == ChatType.PRIVATE:
        return True
    try:
        member = await context.bot.get_chat_member(chat.id, user.id)
        return member.status in (ChatMember.ADMINISTRATOR, ChatMember.OWNER)
    except TelegramError:
        return False


async def enforce_forcesub(
    services: AppServices,
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    user: User,
    action_type: str,
    payload: dict[str, Any],
) -> bool:
    """Return True if user is subscribed (or force-sub disabled); otherwise send prompt with Try Again."""
    ch_id = services.settings.channel_id.strip()
    if not ch_id:
        return True
    tg_user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if tg_user is None or chat is None or msg is None:
        return True

    if await is_user_subscribed(context.bot, ch_id, tg_user.id):
        return True

    token = await create_pending_forcesub(
        services.db,
        user_id=tg_user.id,
        chat_id=chat.id,
        action_type=action_type,
        payload=payload,
    )
    markup = build_forcesub_markup(services.settings.channel_link, token, lang=user.language)
    await msg.reply_text(
        t(user.language, "forcesub_prompt", channel=ch_id),
        parse_mode="HTML",
        reply_markup=markup,
        disable_web_page_preview=True,
    )
    return False


async def safe_edit_or_reply(message: Message, text: str, reply_markup=None) -> None:
    try:
        await message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except TelegramError:
        await message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
