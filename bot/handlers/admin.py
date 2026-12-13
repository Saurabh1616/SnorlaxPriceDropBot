"""Admin commands (/admin, /forcecheck, /broadcast)."""

from __future__ import annotations

import logging

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import CommandHandler, ContextTypes

from bot.app_context import get_services
from bot.database.repositories import ProductRepository, TrackedItemRepository, UserRepository

log = logging.getLogger(__name__)


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = update.effective_user
    msg = update.effective_message
    if user is None or msg is None or not services.settings.is_admin(user.id):
        return

    async with services.db.session() as session:
        users_cnt = await UserRepository(session).count_all()
        prods_cnt = await ProductRepository(session).count_all()
        tracks_cnt = await TrackedItemRepository(session).count_active()

    await msg.reply_text(
        "🛠 <b>Admin Stats</b>\n\n"
        f"👥 Users: <b>{users_cnt}</b>\n"
        f"📦 Tracked Products (Catalog): <b>{prods_cnt}</b>\n"
        f"🔔 Active Watchlist Rules: <b>{tracks_cnt}</b>\n"
        f"📢 Force-Sub Channel: <code>{services.settings.channel_id or 'Disabled'}</code>\n\n"
        "Commands: /forcecheck · /broadcast &lt;text&gt;",
        parse_mode="HTML",
    )


async def forcecheck_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = update.effective_user
    msg = update.effective_message
    if user is None or msg is None or not services.settings.is_admin(user.id):
        return
    if services.scheduler is None:
        await msg.reply_text("⚠️ Scheduler is not initialized.")
        return
    status = await msg.reply_text("⏳ Running due price check cycle...")
    checked = await services.scheduler.run_price_check_cycle()
    await status.edit_text(f"✅ Checked {checked} due products.")


async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = update.effective_user
    msg = update.effective_message
    if user is None or msg is None or not services.settings.is_admin(user.id):
        return
    text = " ".join(context.args or []).strip()
    if not text:
        await msg.reply_text("Usage: <code>/broadcast Your announcement</code>", parse_mode="HTML")
        return

    async with services.db.session() as session:
        user_ids = list(await UserRepository(session).list_all_ids())

    sent = 0
    for uid in user_ids:
        try:
            await context.bot.send_message(chat_id=uid, text=text, parse_mode="HTML")
            sent += 1
        except TelegramError:
            continue
    await msg.reply_text(f"📣 Broadcast delivered to {sent}/{len(user_ids)} users.")


HANDLERS = [
    CommandHandler("admin", admin_cmd),
    CommandHandler("forcecheck", forcecheck_cmd),
    CommandHandler("broadcast", broadcast_cmd),
]
