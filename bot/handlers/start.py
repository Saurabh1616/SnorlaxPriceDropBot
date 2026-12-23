"""/start, /help, /about, /ping, Main Menu router, and Force-Sub Try Again callback handler."""

from __future__ import annotations

import html
import logging
import time

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from bot import __version__
from bot.app_context import get_services
from bot.handlers import settings as settings_handlers
from bot.handlers import watchlist as watchlist_handlers
from bot.handlers.common import load_user, safe_edit_or_reply
from bot.handlers.product import execute_product_url, execute_search_query
from bot.i18n import t
from bot.keyboards.inline import back_home_keyboard, main_menu_keyboard
from bot.services.forcesub import consume_pending_forcesub, is_user_subscribed

log = logging.getLogger(__name__)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = await load_user(services, update)
    msg = update.effective_message
    if msg is None:
        return
    await msg.reply_text(
        t(user.language, "welcome", bot_name=html.escape(services.settings.bot_name)),
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(user.language),
        disable_web_page_preview=True,
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = await load_user(services, update)
    msg = update.effective_message
    if msg is None:
        return
    await msg.reply_text(
        t(user.language, "help"),
        parse_mode="HTML",
        reply_markup=back_home_keyboard(user.language),
        disable_web_page_preview=True,
    )


async def about_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = await load_user(services, update)
    msg = update.effective_message
    if msg is None:
        return
    channel_display = html.escape(services.settings.channel_id or "Disabled")
    await msg.reply_text(
        t(
            user.language,
            "about",
            bot_name=html.escape(services.settings.bot_name),
            version=__version__,
            channel=channel_display,
        ),
        parse_mode="HTML",
        reply_markup=back_home_keyboard(user.language),
        disable_web_page_preview=True,
    )


async def ping_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    msg = update.effective_message
    if msg is None:
        return
    t0 = time.perf_counter()
    sent = await msg.reply_text("🏓 Checking ping...")
    latency_ms = (time.perf_counter() - t0) * 1000.0
    uptime_s = max(0, int(time.monotonic() - services.started_at)) if services.started_at else 0
    hrs, rem = divmod(uptime_s, 3600)
    mins, secs = divmod(rem, 60)
    await sent.edit_text(
        "🏓 <b>Pong!</b>\n"
        f"⚡ <b>Latency:</b> <code>{latency_ms:.0f} ms</code>\n"
        f"⏱ <b>Uptime:</b> <code>{hrs}h {mins}m {secs}s</code>\n"
        "🤖 <b>Status:</b> Active &amp; Monitoring",
        parse_mode="HTML",
    )


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or not query.data or query.message is None:
        return
    await query.answer()
    services = get_services(context)
    user = await load_user(services, update)
    target = query.data.split(":", 1)[-1]

    if target == "home":
        await safe_edit_or_reply(
            query.message,
            t(user.language, "welcome", bot_name=html.escape(services.settings.bot_name)),
            reply_markup=main_menu_keyboard(user.language),
        )
    elif target == "watchlist":
        await watchlist_handlers.show_watchlist(update, context, edit=True)
    elif target == "settings":
        await settings_handlers.show_settings(update, context, edit=True)
    elif target == "help":
        await safe_edit_or_reply(
            query.message,
            t(user.language, "help"),
            reply_markup=back_home_keyboard(user.language),
        )
    elif target == "about":
        channel_display = html.escape(services.settings.channel_id or "Disabled")
        await safe_edit_or_reply(
            query.message,
            t(
                user.language,
                "about",
                bot_name=html.escape(services.settings.bot_name),
                version=__version__,
                channel=channel_display,
            ),
            reply_markup=back_home_keyboard(user.language),
        )
    elif target == "ping":
        await ping_cmd(update, context)


async def forcesub_retry_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or not query.data:
        return
    services = get_services(context)
    user = await load_user(services, update)

    parts = query.data.split(":", 2)
    if len(parts) != 3:
        await query.answer()
        return
    token = parts[2]

    ch_id = services.settings.channel_id.strip()
    if ch_id and not await is_user_subscribed(context.bot, ch_id, query.from_user.id):
        await query.answer(t(user.language, "forcesub_still_not_joined", channel=ch_id), show_alert=True)
        return

    pending = await consume_pending_forcesub(services.db, token, query.from_user.id)
    if pending is None:
        await query.answer("⌛ This button expired. Please send your link or query again.", show_alert=True)
        return

    await query.answer(t(user.language, "forcesub_verified"))
    msg = query.message
    if msg is None:
        return

    try:
        await msg.edit_text(t(user.language, "forcesub_verified"), parse_mode="HTML")
    except TelegramError:
        pass

    action_type = pending["action_type"]
    payload = pending["payload"]
    if action_type == "url":
        await execute_product_url(
            services,
            msg,
            user,
            payload["url"],
            context=context,
            hint_text=payload.get("hint_text", ""),
            status_msg=msg,
        )
    elif action_type == "search":
        await execute_search_query(services, context, msg, user, payload["query"], status_msg=msg)


HANDLERS = [
    CommandHandler("start", start_cmd),
    CommandHandler("help", help_cmd),
    CommandHandler("about", about_cmd),
    CommandHandler("ping", ping_cmd),
    CallbackQueryHandler(menu_callback, pattern=r"^menu:"),
    CallbackQueryHandler(forcesub_retry_callback, pattern=r"^fs:retry:"),
]
