"""User preferences (/settings) for language (EN/HI), digest frequency, and affiliate links."""

from __future__ import annotations

from telegram import Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from bot.app_context import get_services
from bot.database.repositories import UserRepository
from bot.handlers.common import load_user, safe_edit_or_reply
from bot.i18n import t
from bot.keyboards.inline import settings_keyboard


def _settings_text(lang: str, digest: str, affiliate: bool) -> str:
    return t(
        lang,
        "settings_title",
        language="English" if lang == "en" else "हिन्दी (Hindi)",
        digest=digest.upper(),
        affiliate="ON" if affiliate else "OFF",
    )


async def show_settings(update: Update, context: ContextTypes.DEFAULT_TYPE, *, edit: bool = False) -> None:
    services = get_services(context)
    user = await load_user(services, update)
    msg = update.effective_message
    if msg is None:
        return
    text = _settings_text(user.language, user.digest_frequency, user.affiliate_enabled)
    markup = settings_keyboard(user.language, user.digest_frequency, user.affiliate_enabled)
    if edit:
        await safe_edit_or_reply(msg, text, reply_markup=markup)
    else:
        await msg.reply_text(text, parse_mode="HTML", reply_markup=markup)


async def settings_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_settings(update, context, edit=False)


async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or not query.data or query.message is None:
        return
    services = get_services(context)
    action = query.data.split(":", 1)[-1]

    async with services.db.session() as session:
        repo = UserRepository(session)
        user = await repo.upsert(query.from_user.id, query.from_user.username, query.from_user.first_name)
        if action == "lang":
            user.language = "hi" if user.language == "en" else "en"
        elif action == "digest":
            order = ["off", "daily", "weekly"]
            idx = order.index(user.digest_frequency) if user.digest_frequency in order else 0
            user.digest_frequency = order[(idx + 1) % len(order)]
        elif action == "aff":
            user.affiliate_enabled = not user.affiliate_enabled
        lang, digest, aff = user.language, user.digest_frequency, user.affiliate_enabled

    await query.answer("Settings saved ✅")
    await safe_edit_or_reply(
        query.message,
        _settings_text(lang, digest, aff),
        reply_markup=settings_keyboard(lang, digest, aff),
    )


HANDLERS = [
    CommandHandler("settings", settings_cmd),
    CallbackQueryHandler(settings_callback, pattern=r"^st:"),
]
