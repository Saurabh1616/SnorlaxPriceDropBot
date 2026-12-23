"""Inline keyboard builders for main menu, product cards, alerts, variants, watchlist, and settings."""

from __future__ import annotations

import json

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from bot.database.models import AlertMode, Product, TrackedItem
from bot.i18n import t
from bot.scrapers.base import SearchHit
from bot.services.analytics import format_inr


def main_menu_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(t(lang, "menu_watchlist"), callback_data="menu:watchlist"),
                InlineKeyboardButton(t(lang, "menu_settings"), callback_data="menu:settings"),
            ],
            [
                InlineKeyboardButton(t(lang, "menu_help"), callback_data="menu:help"),
                InlineKeyboardButton(t(lang, "menu_about"), callback_data="menu:about"),
            ],
            [
                InlineKeyboardButton(t(lang, "menu_ping"), callback_data="menu:ping"),
            ],
        ]
    )


def back_home_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(t(lang, "menu_back"), callback_data="menu:home")]])


def product_action_keyboard(
    product: Product,
    *,
    tracked: TrackedItem | None,
    buy_url: str,
    lang: str = "en",
) -> InlineKeyboardMarkup:
    if tracked is None:
        track_btn = InlineKeyboardButton(t(lang, "btn_track"), callback_data=f"tr:track:{product.id}")
    elif tracked.is_active:
        track_btn = InlineKeyboardButton(t(lang, "btn_tracking_active"), callback_data=f"tr:pause:{product.id}")
    else:
        track_btn = InlineKeyboardButton(t(lang, "btn_tracking_paused"), callback_data=f"tr:resume:{product.id}")

    rows = [
        [
            track_btn,
            InlineKeyboardButton(t(lang, "btn_target_alert"), callback_data=f"tr:target_menu:{product.id}"),
        ],
        [
            InlineKeyboardButton(t(lang, "btn_pct_alert"), callback_data=f"tr:pct_menu:{product.id}"),
            InlineKeyboardButton(t(lang, "btn_refresh"), callback_data=f"tr:refresh:{product.id}"),
        ],
        [
            InlineKeyboardButton(t(lang, "btn_chart"), callback_data=f"tr:chart:{product.id}"),
            InlineKeyboardButton(t(lang, "btn_compare"), callback_data=f"tr:compare:{product.id}"),
        ],
        [
            InlineKeyboardButton(t(lang, "btn_deal_card"), callback_data=f"tr:card:{product.id}"),
            InlineKeyboardButton(t(lang, "btn_voice_summary"), callback_data=f"tr:voice:{product.id}"),
        ],
        [
            InlineKeyboardButton(t(lang, "btn_buy_now"), url=buy_url),
        ],
    ]

    extra_row: list[InlineKeyboardButton] = []
    if product.available_variants_json:
        try:
            variants = json.loads(product.available_variants_json)
            if variants:
                extra_row.append(InlineKeyboardButton(t(lang, "btn_variants"), callback_data=f"tr:variants:{product.id}"))
        except json.JSONDecodeError:
            pass
    if tracked is not None:
        extra_row.append(InlineKeyboardButton(t(lang, "btn_stop"), callback_data=f"tr:stop:{product.id}"))
    if extra_row:
        rows.append(extra_row)

    return InlineKeyboardMarkup(rows)


def target_alert_keyboard(product: Product, lang: str = "en") -> InlineKeyboardMarkup:
    cur = product.current_price
    presets = [
        (round(cur * 0.95), "-5%"),
        (round(cur * 0.90), "-10%"),
        (round(cur * 0.85), "-15%"),
        (round(cur * 0.80), "-20%"),
    ]
    row1 = [
        InlineKeyboardButton(f"{format_inr(p)} ({lbl})", callback_data=f"tr:set_target:{product.id}:{p}")
        for p, lbl in presets[:2]
    ]
    row2 = [
        InlineKeyboardButton(f"{format_inr(p)} ({lbl})", callback_data=f"tr:set_target:{product.id}:{p}")
        for p, lbl in presets[2:]
    ]
    return InlineKeyboardMarkup(
        [
            row1,
            row2,
            [InlineKeyboardButton(t(lang, "btn_custom_target"), callback_data=f"tr:custom_target:{product.id}")],
            [InlineKeyboardButton(t(lang, "btn_back"), callback_data=f"tr:back:{product.id}")],
        ]
    )


def pct_alert_keyboard(product_id: int, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🔔 Any Drop", callback_data=f"tr:set_mode:{product_id}:{AlertMode.ANY_DROP.value}:0"),
                InlineKeyboardButton("⚡ Significant (≥5%)", callback_data=f"tr:set_mode:{product_id}:{AlertMode.SIGNIFICANT_DROP.value}:5"),
            ],
            [
                InlineKeyboardButton("📉 10% Drop", callback_data=f"tr:set_mode:{product_id}:{AlertMode.PERCENT_DROP.value}:10"),
                InlineKeyboardButton("🔥 20% Drop", callback_data=f"tr:set_mode:{product_id}:{AlertMode.PERCENT_DROP.value}:20"),
            ],
            [InlineKeyboardButton(t(lang, "btn_back"), callback_data=f"tr:back:{product_id}")],
        ]
    )


def search_results_keyboard(hits: list[SearchHit], token_map: list[str]) -> InlineKeyboardMarkup:
    rows = []
    for idx, (hit, tok) in enumerate(zip(hits, token_map, strict=False), start=1):
        price_str = format_inr(hit.price) if hit.price else "Check"
        label = f"{idx}. [{hit.platform_display}] {price_str} — {hit.title[:28]}"
        rows.append([InlineKeyboardButton(label, callback_data=f"sr:pick:{tok}")])
    return InlineKeyboardMarkup(rows)


def watchlist_keyboard(items: list[TrackedItem], lang: str = "en") -> InlineKeyboardMarkup:
    rows = []
    for item in items[:10]:
        p = item.product
        state = "🟢" if item.is_active else "⏸"
        rows.append(
            [
                InlineKeyboardButton(
                    f"{state} {p.title[:26]} ({format_inr(p.current_price)})",
                    callback_data=f"tr:back:{p.id}",
                ),
                InlineKeyboardButton(
                    "⏸" if item.is_active else "▶️",
                    callback_data=f"wl:toggle:{item.id}",
                ),
                InlineKeyboardButton("🗑", callback_data=f"wl:del:{item.id}"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(t(lang, "btn_refresh_all"), callback_data="wl:refresh_all"),
            InlineKeyboardButton(t(lang, "btn_export_csv"), callback_data="wl:export"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def settings_keyboard(lang: str, digest: str, affiliate: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"🌐 Language: {'English' if lang == 'en' else 'हिन्दी'}",
                    callback_data="st:lang",
                )
            ],
            [
                InlineKeyboardButton(
                    f"📬 Digest: {digest.upper()}",
                    callback_data="st:digest",
                )
            ],
            [
                InlineKeyboardButton(
                    f"🏷 Affiliate Tags: {'ON' if affiliate else 'OFF'}",
                    callback_data="st:aff",
                )
            ],
            [InlineKeyboardButton(t(lang, "menu_back"), callback_data="menu:home")],
        ]
    )
