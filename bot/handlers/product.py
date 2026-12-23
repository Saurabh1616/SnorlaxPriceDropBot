"""Product link/search handlers and interactive tracking/alert/chart callbacks."""

from __future__ import annotations

import html
import json
import logging
import secrets

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Message, Update
from telegram.constants import ChatType
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from bot.app_context import AppServices, get_services
from bot.database.models import AlertMode, Product, TrackedItem, User
from bot.database.repositories import TrackedItemRepository
from bot.handlers.common import (
    enforce_forcesub,
    extract_first_url,
    extract_non_url_text,
    is_group_admin_or_private,
    load_user,
    safe_edit_or_reply,
)
from bot.i18n import t
from bot.keyboards.inline import (
    pct_alert_keyboard,
    product_action_keyboard,
    search_results_keyboard,
    target_alert_keyboard,
)
from bot.scrapers.base import ProductNotFoundError, ScraperBlockedError
from bot.services.analytics import format_analysis_message, format_inr
from bot.services.charts import render_deal_card, render_price_chart
from bot.services.voice import render_voice_summary_mp3

log = logging.getLogger(__name__)

AWAITING_TARGET_KEY = "awaiting_target_product_id"
SEARCH_CACHE_KEY = "search_url_tokens"


async def _get_tracked_item(services: AppServices, chat_id: int, product_id: int) -> TrackedItem | None:
    async with services.db.session() as session:
        return await TrackedItemRepository(session).get_by_chat_product(chat_id, product_id)


async def send_or_update_product_card(
    services: AppServices,
    message: Message,
    user: User,
    product: Product,
    analysis,
    *,
    edit: bool = False,
) -> None:
    tracked = await _get_tracked_item(services, message.chat_id, product.id)
    buy_url = services.scrapers.decorate_url(product.url, affiliate_enabled=user.affiliate_enabled)
    text = format_analysis_message(product, analysis, lang=user.language)
    markup = product_action_keyboard(product, tracked=tracked, buy_url=buy_url, lang=user.language)

    if edit:
        await safe_edit_or_reply(message, text, reply_markup=markup)
    else:
        await message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=markup,
            disable_web_page_preview=True,
        )


async def execute_product_url(
    services: AppServices,
    message: Message,
    user: User,
    url: str,
    *,
    context: ContextTypes.DEFAULT_TYPE | None = None,
    hint_text: str = "",
    variant_hint: str | None = None,
    status_msg: Message | None = None,
) -> None:
    if status_msg is None:
        status_msg = await message.reply_text(t(user.language, "analyzing"), parse_mode="HTML")
    try:
        product, analysis, _ = await services.price_service.fetch_and_record(url, variant_hint=variant_hint)
    except (ScraperBlockedError, ProductNotFoundError, Exception) as exc:
        log.warning("Scrape failed for %s (%s): %s", url, type(exc).__name__, exc)
        if hint_text and context is not None and len(hint_text) >= 4:
            await safe_edit_or_reply(
                status_msg,
                f"⚠️ Direct store link was blocked — searching Indian stores for <b>{html.escape(hint_text[:60])}</b>...",
            )
            await execute_search_query(services, context, message, user, hint_text, status_msg=status_msg)
            return
        await safe_edit_or_reply(status_msg, t(user.language, "blocked_or_unavailable"))
        return

    await send_or_update_product_card(services, status_msg, user, product, analysis, edit=True)


async def execute_search_query(
    services: AppServices,
    context: ContextTypes.DEFAULT_TYPE,
    message: Message,
    user: User,
    query_text: str,
    *,
    status_msg: Message | None = None,
) -> None:
    cleaned = query_text.strip()
    if cleaned.lower().startswith("search "):
        cleaned = cleaned[7:].strip()
    if not cleaned:
        return

    if status_msg is None:
        status_msg = await message.reply_text(
            t(user.language, "searching", query=html.escape(cleaned)),
            parse_mode="HTML",
        )

    hits = await services.price_service.search_products(cleaned, limit=6)
    if not hits:
        await safe_edit_or_reply(status_msg, t(user.language, "no_results", query=html.escape(cleaned)))
        return

    store = context.bot_data.setdefault(SEARCH_CACHE_KEY, {})
    tokens: list[str] = []
    lines = [f"🔍 <b>Results for:</b> {html.escape(cleaned)}\n", "👇 Tap any result to view full 30-day analysis &amp; set alerts:"]
    for idx, hit in enumerate(hits, start=1):
        tok = secrets.token_urlsafe(6)[:8]
        store[tok] = hit.url
        tokens.append(tok)
        p_str = format_inr(hit.price) if hit.price else "Check"
        lines.append(f"{idx}. <b>[{html.escape(hit.platform_display)}]</b> {html.escape(hit.title[:70])} — <b>{p_str}</b>")

    # Trim cache if very large
    if len(store) > 2000:
        for old_k in list(store.keys())[:500]:
            store.pop(old_k, None)

    await safe_edit_or_reply(status_msg, "\n".join(lines), reply_markup=search_results_keyboard(hits, tokens))


async def handle_text_or_check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    tg_user = update.effective_user
    chat = update.effective_chat
    if msg is None or tg_user is None or chat is None or not msg.text:
        return

    services = get_services(context)
    user = await load_user(services, update)
    if user.is_banned:
        return

    # Check if awaiting custom target price input
    if context.user_data.get(AWAITING_TARGET_KEY):
        await _handle_custom_target_input(update, context, services, user)
        return

    raw_text = msg.text.strip()
    if context.args is not None if hasattr(context, "args") and context.args else False:
        raw_text = " ".join(context.args).strip()

    url = extract_first_url(raw_text)
    if chat.type != ChatType.PRIVATE and not url and not raw_text.startswith("/check"):
        return  # Ignore normal group chat chatter unless URL or /check command

    if raw_text.startswith("/check"):
        raw_text = raw_text[len("/check") :].strip()
        url = extract_first_url(raw_text)
        if not raw_text:
            await msg.reply_text("Usage: <code>/check https://www.amazon.in/dp/...</code> or <code>/check iPhone 16</code>", parse_mode="HTML")
            return

    hint_text = extract_non_url_text(raw_text) if url else ""

    if not services.rate_limiter.allow(tg_user.id):
        await msg.reply_text(t(user.language, "rate_limited"))
        return

    action_type = "url" if url else "search"
    payload = {"url": url, "hint_text": hint_text} if url else {"query": raw_text}

    allowed = await enforce_forcesub(
        services,
        update,
        context,
        user=user,
        action_type=action_type,
        payload=payload,
    )
    if not allowed:
        return

    if url:
        await execute_product_url(services, msg, user, url, context=context, hint_text=hint_text)
    else:
        await execute_search_query(services, context, msg, user, raw_text)


async def _handle_custom_target_input(
    update: Update, context: ContextTypes.DEFAULT_TYPE, services: AppServices, user: User
) -> None:
    msg = update.effective_message
    assert msg is not None and msg.text is not None
    product_id = context.user_data.pop(AWAITING_TARGET_KEY, None)
    digits = "".join(ch for ch in msg.text if ch.isdigit() or ch == ".")
    try:
        target = float(digits)
    except ValueError:
        await msg.reply_text("❌ Invalid price. Please tap 'Set Target Alert' again and enter a number like <code>14999</code>.", parse_mode="HTML")
        return
    if target <= 0:
        await msg.reply_text("❌ Target price must be greater than ₹0.")
        return

    async with services.db.session() as session:
        prod = await services.price_service.get_product_analysis(product_id)
        if prod is None:
            await msg.reply_text("❌ Product no longer found.")
            return
        product, analysis, _ = prod
        await TrackedItemRepository(session).upsert_track(
            chat_id=msg.chat_id,
            user_id=user.id,
            product=product,
            alert_mode=AlertMode.TARGET_PRICE.value,
            target_price=target,
            priority="high",
        )
    await msg.reply_text(
        f"🎯 Target alert set for <b>{html.escape(product.title[:70])}</b>!\n"
        f"I will notify you immediately when the price drops to or below <b>{format_inr(target)}</b>.",
        parse_mode="HTML",
    )


async def search_pick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or not query.data or query.message is None:
        return
    services = get_services(context)
    user = await load_user(services, update)
    tok = query.data.split(":", 2)[-1]
    url = context.bot_data.get(SEARCH_CACHE_KEY, {}).get(tok)
    if not url:
        await query.answer("⌛ Search result expired. Please search again.", show_alert=True)
        return
    await query.answer("Fetching product details...")
    await safe_edit_or_reply(query.message, t(user.language, "analyzing"))
    await execute_product_url(services, query.message, user, url, context=context, status_msg=query.message)


async def product_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or not query.data or query.message is None:
        return
    services = get_services(context)
    user = await load_user(services, update)
    parts = query.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    product_id = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0

    if action in {"track", "pause", "resume", "stop", "set_target", "set_mode"}:
        if not await is_group_admin_or_private(update, context):
            await query.answer("Only group admins can manage group tracking.", show_alert=True)
            return

    res = await services.price_service.get_product_analysis(product_id)
    if res is None:
        await query.answer("❌ Product not found.", show_alert=True)
        return
    product, analysis, history = res

    if action == "track":
        async with services.db.session() as session:
            await TrackedItemRepository(session).upsert_track(
                chat_id=query.message.chat_id,
                user_id=user.id,
                product=product,
                alert_mode=AlertMode.ANY_DROP.value,
            )
        await query.answer("📌 Added to your watchlist! Monitoring every hour.")
        await send_or_update_product_card(services, query.message, user, product, analysis, edit=True)

    elif action == "pause":
        async with services.db.session() as session:
            item = await TrackedItemRepository(session).get_by_chat_product(query.message.chat_id, product.id)
            if item:
                item.is_active = False
        await query.answer("⏸ Tracking paused.")
        await send_or_update_product_card(services, query.message, user, product, analysis, edit=True)

    elif action == "resume":
        async with services.db.session() as session:
            item = await TrackedItemRepository(session).get_by_chat_product(query.message.chat_id, product.id)
            if item:
                item.is_active = True
        await query.answer("▶️ Tracking resumed!")
        await send_or_update_product_card(services, query.message, user, product, analysis, edit=True)

    elif action == "stop":
        async with services.db.session() as session:
            item = await TrackedItemRepository(session).get_by_chat_product(query.message.chat_id, product.id)
            if item:
                await TrackedItemRepository(session).delete_item(item.id, query.message.chat_id)
        await query.answer("🗑 Removed from watchlist.")
        await send_or_update_product_card(services, query.message, user, product, analysis, edit=True)

    elif action == "target_menu":
        await query.answer()
        await safe_edit_or_reply(
            query.message,
            f"🎯 <b>Set Target Price Alert</b>\n📦 {html.escape(product.title[:80])}\n"
            f"Current: <b>{format_inr(product.current_price)}</b>\n\nChoose a target or enter custom ₹:",
            reply_markup=target_alert_keyboard(product, lang=user.language),
        )

    elif action == "set_target" and len(parts) > 3:
        target = float(parts[3])
        async with services.db.session() as session:
            await TrackedItemRepository(session).upsert_track(
                chat_id=query.message.chat_id,
                user_id=user.id,
                product=product,
                alert_mode=AlertMode.TARGET_PRICE.value,
                target_price=target,
                priority="high",
            )
        await query.answer(f"🎯 Alert set at ≤ {format_inr(target)}!", show_alert=True)
        await send_or_update_product_card(services, query.message, user, product, analysis, edit=True)

    elif action == "custom_target":
        context.user_data[AWAITING_TARGET_KEY] = product.id
        await query.answer()
        await query.message.reply_text(
            f"✍️ Send the target price in ₹ for <b>{html.escape(product.title[:60])}</b> (e.g. <code>19999</code>):",
            parse_mode="HTML",
        )

    elif action == "pct_menu":
        await query.answer()
        await safe_edit_or_reply(
            query.message,
            f"📉 <b>Choose Drop Alert Sensitivity</b>\n📦 {html.escape(product.title[:80])}",
            reply_markup=pct_alert_keyboard(product.id, lang=user.language),
        )

    elif action == "set_mode" and len(parts) > 4:
        mode = parts[3]
        pct = float(parts[4])
        async with services.db.session() as session:
            await TrackedItemRepository(session).upsert_track(
                chat_id=query.message.chat_id,
                user_id=user.id,
                product=product,
                alert_mode=mode,
                target_drop_percent=pct if pct > 0 else None,
            )
        await query.answer("🔔 Alert rule updated!")
        await send_or_update_product_card(services, query.message, user, product, analysis, edit=True)

    elif action == "refresh":
        if not services.rate_limiter.allow(query.from_user.id):
            await query.answer("⏳ Please wait a few seconds before refreshing again.", show_alert=True)
            return
        await query.answer("🔄 Refreshing live price...")
        try:
            updated, new_analysis, _ = await services.price_service.refresh_product(product.id)
            await send_or_update_product_card(services, query.message, user, updated, new_analysis, edit=True)
        except Exception:
            await query.answer("⚠️ Could not refresh right now; site may be rate-limiting.", show_alert=True)

    elif action == "chart":
        await query.answer("📊 Rendering price history chart...")
        chart_buf = render_price_chart(product, history, analysis)
        await query.message.reply_photo(
            photo=chart_buf,
            caption=f"📊 <b>{html.escape(product.title[:90])}</b>\nNow: <b>{format_inr(product.current_price)}</b> · 30d Low: <b>{format_inr(analysis.low_30d)}</b>",
            parse_mode="HTML",
        )

    elif action == "card":
        await query.answer("🪪 Generating shareable deal card...")
        card_buf = render_deal_card(product, analysis)
        buy_url = services.scrapers.decorate_url(product.url, affiliate_enabled=user.affiliate_enabled)
        await query.message.reply_photo(
            photo=card_buf,
            caption=f"🔥 <b>{html.escape(product.title[:90])}</b>\n👉 <a href=\"{html.escape(buy_url)}\">View Deal on {html.escape(product.platform.capitalize())}</a>",
            parse_mode="HTML",
        )

    elif action == "voice":
        await query.answer("🎙 Generating audio summary...")
        try:
            mp3_buf = await render_voice_summary_mp3(product, analysis, lang=user.language)
            await query.message.reply_audio(
                audio=mp3_buf,
                title=product.title[:60],
                performer="Snorlax Price Tracker",
                caption=f"🎙 <b>Audio Deal Summary</b> — {format_inr(product.current_price)} ({analysis.recommendation_action})",
                parse_mode="HTML",
            )
        except Exception as exc:
            log.warning("Voice summary generation failed: %s", exc)
            await query.message.reply_text("⚠️ Audio summary service is temporarily unavailable.")

    elif action == "compare":
        await query.answer("🔍 Checking other Indian stores...")
        short_q = " ".join(product.title.split()[:6])
        hits = await services.price_service.search_products(short_q, exclude_platform=product.platform, limit=5)
        if not hits:
            await query.message.reply_text("😕 No cheaper or similar listings found on other platforms right now.")
            return
        store = context.bot_data.setdefault(SEARCH_CACHE_KEY, {})
        tokens: list[str] = []
        lines = [f"🔍 <b>Cross-Store Alternatives for:</b> {html.escape(short_q)}\n"]
        for i, h in enumerate(hits, start=1):
            tok = secrets.token_urlsafe(6)[:8]
            store[tok] = h.url
            tokens.append(tok)
            lines.append(f"{i}. <b>[{html.escape(h.platform_display)}]</b> {format_inr(h.price)} — {html.escape(h.title[:65])}")
        await query.message.reply_text("\n".join(lines), parse_mode="HTML", reply_markup=search_results_keyboard(hits, tokens))

    elif action == "variants":
        await query.answer()
        variants = json.loads(product.available_variants_json or "[]")
        if not variants:
            await query.answer("No alternate variants detected on this page.", show_alert=True)
            return
        store = context.bot_data.setdefault(SEARCH_CACHE_KEY, {})
        rows = []
        for v in variants[:8]:
            tok = secrets.token_urlsafe(6)[:8]
            store[tok] = v["url"]
            rows.append([InlineKeyboardButton(v["label"][:45], callback_data=f"sr:pick:{tok}")])
        rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"tr:back:{product.id}")])
        await safe_edit_or_reply(
            query.message,
            f"🎨 <b>Select Variant</b> for {html.escape(product.title[:70])}:",
            reply_markup=InlineKeyboardMarkup(rows),
        )

    elif action == "back":
        await query.answer()
        await send_or_update_product_card(services, query.message, user, product, analysis, edit=True)


async def compare_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    tg_user = update.effective_user
    if msg is None or tg_user is None:
        return
    query_text = " ".join(context.args or []).strip()
    if not query_text:
        await msg.reply_text("Usage: <code>/compare iPhone 16 128GB</code>", parse_mode="HTML")
        return
    services = get_services(context)
    user = await load_user(services, update)
    if not services.rate_limiter.allow(tg_user.id):
        await msg.reply_text(t(user.language, "rate_limited"))
        return
    allowed = await enforce_forcesub(
        services,
        update,
        context,
        user=user,
        action_type="search",
        payload={"query": query_text},
    )
    if not allowed:
        return
    await execute_search_query(services, context, msg, user, query_text)


HANDLERS = [
    CommandHandler("check", handle_text_or_check),
    CommandHandler("compare", compare_cmd),
    CallbackQueryHandler(search_pick_callback, pattern=r"^sr:pick:"),
    CallbackQueryHandler(product_callback, pattern=r"^tr:"),
    MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_or_check),
]
