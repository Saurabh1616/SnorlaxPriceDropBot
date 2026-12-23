"""Watchlist commands (/myproducts, /pause, /resume, /stop, /refresh, /export) and callbacks."""

from __future__ import annotations

import csv
import html
import io
import logging

from telegram import Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from bot.app_context import AppServices, get_services
from bot.database.repositories import ProductRepository, TrackedItemRepository
from bot.handlers.common import is_group_admin_or_private, load_user, safe_edit_or_reply
from bot.i18n import t
from bot.keyboards.inline import watchlist_keyboard
from bot.services.analytics import analyze_price_history, format_inr

log = logging.getLogger(__name__)


async def _build_watchlist_text(services: AppServices, chat_id: int, lang: str = "en") -> tuple[str, list]:
    async with services.db.session() as session:
        items = list(await TrackedItemRepository(session).list_for_chat(chat_id))
        if not items:
            return "", []
        lines = [t(lang, "watchlist_header", count=len(items))]
        prod_repo = ProductRepository(session)
        for item in items[:10]:
            p = item.product
            hist = await prod_repo.get_history(p.id, days=30)
            an = analyze_price_history(p, hist)
            status = "🟢 Active" if item.is_active else "⏸ Paused"
            rule = (
                f"Target ≤ {format_inr(item.target_price)}"
                if item.target_price
                else (f"-{item.target_drop_percent:.0f}%" if item.target_drop_percent else item.alert_mode)
            )
            lines.append(
                f"• <b>#{item.id}</b> {html.escape(p.title[:48])}\n"
                f"  {status} · <b>{format_inr(p.current_price)}</b> (30d Low {format_inr(an.low_30d)}) · "
                f"Score {an.deal_score}/10 · <i>{html.escape(rule)}</i>"
            )
        lines.append(t(lang, "watchlist_footer"))
        return "\n".join(lines), items


async def show_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE, *, edit: bool = False) -> None:
    services = get_services(context)
    user = await load_user(services, update)
    msg = update.effective_message
    if msg is None:
        return
    text, items = await _build_watchlist_text(services, msg.chat_id, lang=user.language)
    if not items:
        if edit:
            await safe_edit_or_reply(msg, t(user.language, "empty_watchlist"))
        else:
            await msg.reply_text(t(user.language, "empty_watchlist"), parse_mode="HTML")
        return
    markup = watchlist_keyboard(items, lang=user.language)
    if edit:
        await safe_edit_or_reply(msg, text, reply_markup=markup)
    else:
        await msg.reply_text(text, parse_mode="HTML", reply_markup=markup, disable_web_page_preview=True)


async def myproducts_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_watchlist(update, context, edit=False)


async def export_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = await load_user(services, update)
    msg = update.effective_message
    if msg is None:
        return
    await _send_csv_export(services, msg, msg.chat_id, user.language)


async def _send_csv_export(services: AppServices, msg, chat_id: int, lang: str) -> None:
    async with services.db.session() as session:
        items = list(await TrackedItemRepository(session).list_for_chat(chat_id))
    if not items:
        await msg.reply_text(t(lang, "empty_watchlist"))
        return

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Platform", "Title", "CurrentPriceINR", "LowestEverINR", "HighestEverINR", "AlertMode", "TargetPriceINR", "Active", "URL"])
    for item in items:
        p = item.product
        writer.writerow([
            item.id,
            p.platform,
            p.title,
            p.current_price,
            p.lowest_ever_price,
            p.highest_ever_price,
            item.alert_mode,
            item.target_price or "",
            item.is_active,
            p.url,
        ])
    raw = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
    raw.name = "snorlax_watchlist.csv"
    await msg.reply_document(document=raw, caption=f"📤 Exported {len(items)} tracked products.")


async def refresh_all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    user = await load_user(services, update)
    msg = update.effective_message
    if msg is None:
        return
    if not services.rate_limiter.allow(user.id):
        await msg.reply_text(t(user.language, "rate_limited"))
        return

    async with services.db.session() as session:
        items = list(await TrackedItemRepository(session).list_for_chat(msg.chat_id, active_only=True))
    if not items:
        await msg.reply_text(t(user.language, "empty_watchlist"))
        return

    status = await msg.reply_text(f"🔄 Refreshing {len(items)} tracked products...")
    ok = 0
    for item in items[:10]:
        try:
            await services.price_service.refresh_product(item.product_id)
            ok += 1
        except Exception as exc:
            log.debug("Refresh failed for product %s: %s", item.product_id, exc)
    text, new_items = await _build_watchlist_text(services, msg.chat_id, lang=user.language)
    await safe_edit_or_reply(
        status,
        f"✅ Refreshed {ok}/{len(items[:10])} products.\n\n{text}",
        reply_markup=watchlist_keyboard(new_items, lang=user.language) if new_items else None,
    )


async def _set_item_state_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE, mode: str) -> None:
    msg = update.effective_message
    if msg is None:
        return
    services = get_services(context)
    if not await is_group_admin_or_private(update, context):
        await msg.reply_text("Only group admins can manage group tracking.")
        return
    if not context.args or not context.args[0].isdigit():
        await msg.reply_text(f"Usage: <code>/{mode} &lt;item_id&gt;</code> (see IDs in /myproducts)", parse_mode="HTML")
        return
    item_id = int(context.args[0])
    async with services.db.session() as session:
        repo = TrackedItemRepository(session)
        item = await repo.get(item_id)
        if item is None or item.chat_id != msg.chat_id:
            await msg.reply_text("❌ Tracked item not found in this chat.")
            return
        if mode == "pause":
            item.is_active = False
            await msg.reply_text(f"⏸ Paused tracking for <b>{html.escape(item.product.title[:60])}</b>.", parse_mode="HTML")
        elif mode == "resume":
            item.is_active = True
            await msg.reply_text(f"▶️ Resumed tracking for <b>{html.escape(item.product.title[:60])}</b>.", parse_mode="HTML")
        elif mode == "stop":
            await repo.delete_item(item_id, msg.chat_id)
            await msg.reply_text(f"🗑 Stopped tracking item #{item_id}.")


async def pause_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _set_item_state_cmd(update, context, "pause")


async def resume_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _set_item_state_cmd(update, context, "resume")


async def stop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _set_item_state_cmd(update, context, "stop")


async def watchlist_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or not query.data or query.message is None:
        return
    services = get_services(context)
    user = await load_user(services, update)
    parts = query.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    if action in {"toggle", "del"} and not await is_group_admin_or_private(update, context):
        await query.answer("Only group admins can modify group watchlist.", show_alert=True)
        return

    if action == "toggle" and len(parts) > 2 and parts[2].isdigit():
        item_id = int(parts[2])
        async with services.db.session() as session:
            item = await TrackedItemRepository(session).get(item_id)
            if item and item.chat_id == query.message.chat_id:
                item.is_active = not item.is_active
        await query.answer("Updated!")
    elif action == "del" and len(parts) > 2 and parts[2].isdigit():
        item_id = int(parts[2])
        async with services.db.session() as session:
            await TrackedItemRepository(session).delete_item(item_id, query.message.chat_id)
        await query.answer("Removed!")
    elif action == "export":
        await query.answer("📤 Preparing CSV...")
        await _send_csv_export(services, query.message, query.message.chat_id, user.language)
        return
    elif action == "refresh_all":
        await query.answer("🔄 Refreshing...")
        async with services.db.session() as session:
            items = list(await TrackedItemRepository(session).list_for_chat(query.message.chat_id, active_only=True))
        for item in items[:8]:
            try:
                await services.price_service.refresh_product(item.product_id)
            except Exception:
                pass

    text, items = await _build_watchlist_text(services, query.message.chat_id, lang=user.language)
    if not items:
        await safe_edit_or_reply(query.message, t(user.language, "empty_watchlist"))
        return
    await safe_edit_or_reply(query.message, text, reply_markup=watchlist_keyboard(items, lang=user.language))


HANDLERS = [
    CommandHandler(["myproducts", "watchlist"], myproducts_cmd),
    CommandHandler("export", export_cmd),
    CommandHandler("refresh", refresh_all_cmd),
    CommandHandler("pause", pause_cmd),
    CommandHandler("resume", resume_cmd),
    CommandHandler("stop", stop_cmd),
    CallbackQueryHandler(watchlist_callback, pattern=r"^wl:"),
]
