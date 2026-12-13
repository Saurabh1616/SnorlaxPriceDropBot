"""Price analytics, deal scoring, buy/wait advice, drop probability, and message formatting."""

from __future__ import annotations

import html
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from bot.database.models import PriceHistory, Product
from bot.services.sales_calendar import SaleProximity, detect_sale_window


def format_inr(amount: float | None) -> str:
    """Format an INR number with Indian comma grouping (e.g. ₹1,29,999)."""
    if amount is None:
        return "N/A"
    rounded = int(round(amount))
    s = str(abs(rounded))
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        grouped = ",".join(reversed(parts)) + "," + last3
    sign = "-" if rounded < 0 else ""
    return f"{sign}₹{grouped}"


def make_sparkline(prices: Sequence[float], max_points: int = 16) -> str:
    if len(prices) < 2:
        return "—"
    bars = "▁▂▃▄▅▆▇█"
    pts = list(prices[-max_points:])
    lo, hi = min(pts), max(pts)
    if hi - lo < 1e-6:
        return "▄" * len(pts)
    return "".join(bars[min(7, max(0, int((p - lo) / (hi - lo) * 7)))] for p in pts)


@dataclass
class PriceAnalysis:
    current_price: float
    low_30d: float
    low_30d_date: datetime
    high_30d: float
    high_30d_date: datetime
    avg_30d: float
    change_7d_pct: float | None
    change_30d_pct: float | None
    lowest_ever_price: float
    lowest_ever_date: datetime
    pct_above_30d_low: float
    pct_above_lowest_ever: float
    deal_score: float
    deal_quality: str  # Excellent | Good | Average | Poor
    recommendation_action: str  # Buy now | Wait a few days | Neutral / Watch closely
    recommendation_reason_en: str
    recommendation_reason_hi: str
    drop_probability_label: str  # Low | Medium | High
    drop_probability_pct: int
    prediction_confidence: str  # Low | Medium | High
    history_points: int
    sparkline: str
    sale_proximity: SaleProximity


def _nearest_price_before(history: Sequence[PriceHistory], target_dt: datetime) -> float | None:
    candidates = [h for h in history if h.recorded_at <= target_dt]
    if candidates:
        return candidates[-1].price
    return history[0].price if history else None


def analyze_price_history(
    product: Product,
    history: Sequence[PriceHistory],
    *,
    now: datetime | None = None,
) -> PriceAnalysis:
    now_dt = now or datetime.utcnow()
    cur = float(product.current_price)

    if not history:
        low_30d = cur
        low_30d_date = product.last_checked_at
        high_30d = cur
        high_30d_date = product.last_checked_at
        avg_30d = cur
        prices = [cur]
        change_7d_pct = None
        change_30d_pct = None
    else:
        ordered = sorted(history, key=lambda h: h.recorded_at)
        prices = [float(h.price) for h in ordered]
        low_rec = min(ordered, key=lambda h: h.price)
        high_rec = max(ordered, key=lambda h: h.price)
        low_30d = float(low_rec.price)
        low_30d_date = low_rec.recorded_at
        high_30d = float(high_rec.price)
        high_30d_date = high_rec.recorded_at
        avg_30d = sum(prices) / len(prices)

        # If current price is fresher/extreme relative to history list
        if cur < low_30d:
            low_30d = cur
            low_30d_date = now_dt
        if cur > high_30d:
            high_30d = cur
            high_30d_date = now_dt

        p_7d = _nearest_price_before(ordered, now_dt - timedelta(days=7))
        p_30d = ordered[0].price
        change_7d_pct = ((cur - p_7d) / p_7d * 100.0) if (p_7d and len(ordered) >= 2) else None
        change_30d_pct = ((cur - p_30d) / p_30d * 100.0) if (p_30d and len(ordered) >= 2) else None

    pct_above_30d_low = ((cur - low_30d) / low_30d * 100.0) if low_30d > 0 else 0.0
    lowest_ever = min(float(product.lowest_ever_price), low_30d)
    lowest_ever_date = product.lowest_ever_at if product.lowest_ever_price <= low_30d else low_30d_date
    pct_above_ever = ((cur - lowest_ever) / lowest_ever * 100.0) if lowest_ever > 0 else 0.0

    # --- Deal Score (0.0 - 10.0) ---
    span = high_30d - low_30d
    if span > 1.0:
        # 1.0 when at 30d low, 0.0 when at 30d high
        range_pos = max(0.0, min(1.0, (high_30d - cur) / span))
        vs_avg = max(-0.3, min(0.3, (avg_30d - cur) / max(avg_30d, 1.0)))
        raw_score = 3.0 + range_pos * 5.8 + vs_avg * 4.0
    elif product.mrp and product.mrp > cur:
        disc_pct = (product.mrp - cur) / product.mrp * 100.0
        raw_score = 4.5 + min(5.0, disc_pct / 8.0)
    else:
        raw_score = 6.5

    sale = detect_sale_window(now_dt.date())
    if sale.status == "active":
        raw_score += 0.4
    deal_score = round(max(1.0, min(9.9, raw_score)), 1)

    if deal_score >= 8.0:
        deal_quality = "Excellent"
    elif deal_score >= 6.0:
        deal_quality = "Good"
    elif deal_score >= 4.0:
        deal_quality = "Average"
    else:
        deal_quality = "Poor"

    # --- Drop Probability (next 3-7 days) ---
    # Combines trend slope, distance from 30d low, day-of-week effect, and upcoming Indian sales.
    prob = 25
    if span > 1.0:
        if pct_above_30d_low >= 15:
            prob += 25
        elif pct_above_30d_low >= 6:
            prob += 12
        else:
            prob -= 10
    if change_7d_pct is not None:
        if change_7d_pct <= -3.0:
            prob += 15  # Actively trending down
        elif change_7d_pct >= 5.0:
            prob += 10  # Spiked up recently, mean reversion likely
    if sale.status == "upcoming" and sale.days_away <= 7:
        prob += 22
    elif sale.status == "upcoming":
        prob += 12
    # Indian e-commerce weekend/midweek deal refresh effect
    if now_dt.weekday() in (3, 4):  # Thu/Fri ahead of weekend deals
        prob += 6
    drop_prob_pct = max(10, min(88, int(round(prob))))
    if drop_prob_pct >= 60:
        drop_prob_label = "High"
    elif drop_prob_pct >= 35:
        drop_prob_label = "Medium"
    else:
        drop_prob_label = "Low"

    if len(prices) >= 12:
        confidence = "High"
    elif len(prices) >= 4:
        confidence = "Medium"
    else:
        confidence = "Low"

    # --- Buy Now vs Wait Recommendation ---
    if len(prices) < 2:
        if product.mrp and product.mrp > cur:
            disc = (product.mrp - cur) / product.mrp * 100.0
            if sale.status == "upcoming" and sale.days_away <= 7:
                action = "Wait a few days"
                reason_en = f"{sale.event_name} starts in {sale.days_away}d — likely further discount from current {disc:.0f}% off MRP"
                reason_hi = f"{sale.event_name} {sale.days_away} दिन में शुरू हो रहा है — MRP पर {disc:.0f}% छूट से और गिरावट संभव है"
            elif disc >= 25:
                action = "Buy now"
                reason_en = f"Strong {disc:.0f}% discount off MRP ({format_inr(product.mrp)}); tracking started today for deeper drops"
                reason_hi = f"MRP ({format_inr(product.mrp)}) पर {disc:.0f}% की अच्छी छूट; आगे की गिरावट ट्रैक की जा रही है"
            else:
                action = "Neutral / Watch closely"
                reason_en = "First price snapshot recorded today — set a target alert to catch the next drop"
                reason_hi = "आज पहला प्राइस डेटा रिकॉर्ड हुआ — अगली गिरावट पकड़ने के लिए अलर्ट सेट करें"
        else:
            action = "Neutral / Watch closely"
            reason_en = "First price snapshot recorded today — track it to build 30-day history & catch drops"
            reason_hi = "आज पहला प्राइस डेटा रिकॉर्ड हुआ — 30 दिन का इतिहास और अलर्ट पाने के लिए ट्रैक करें"
    elif pct_above_30d_low <= 5.0:
        if sale.status == "upcoming" and sale.days_away <= 5 and drop_prob_pct >= 55:
            action = "Wait a few days"
            reason_en = f"Only {pct_above_30d_low:.1f}% above 30-day low, but {sale.event_name} begins in {sale.days_away}d"
            reason_hi = f"30-दिन के न्यूनतम से सिर्फ {pct_above_30d_low:.1f}% ऊपर, लेकिन {sale.event_name} {sale.days_away} दिन में है"
        else:
            action = "Buy now"
            if pct_above_30d_low < 0.5:
                reason_en = "At its 30-day lowest price right now → Excellent time to buy"
                reason_hi = "अभी 30-दिन के सबसे कम दाम पर है → खरीदने का बेहतरीन समय"
            else:
                reason_en = f"Currently only {pct_above_30d_low:.1f}% above 30-day low → Good time to buy"
                reason_hi = f"30-दिन के न्यूनतम से सिर्फ {pct_above_30d_low:.1f}% ऊपर → खरीदने का अच्छा समय"
    elif pct_above_30d_low >= 15.0 or (change_7d_pct is not None and change_7d_pct <= -4.0 and pct_above_30d_low > 6.0):
        action = "Wait a few days"
        trend_note = " and trending down" if (change_7d_pct is not None and change_7d_pct < 0) else ""
        reason_en = f"Still {pct_above_30d_low:.1f}% above recent 30-day low{trend_note} → Better to wait"
        reason_hi = f"अभी भी 30-दिन के न्यूनतम से {pct_above_30d_low:.1f}% महंगा है → प्रतीक्षा करना बेहतर है"
    else:
        if sale.status == "upcoming":
            action = "Wait a few days"
            reason_en = f"{pct_above_30d_low:.1f}% above 30-day low with {sale.event_name} in {sale.days_away}d → Set an alert"
            reason_hi = f"न्यूनतम से {pct_above_30d_low:.1f}% ऊपर और {sale.days_away} दिन में सेल → अलर्ट लगाएं"
        else:
            action = "Neutral / Watch closely"
            reason_en = f"{pct_above_30d_low:.1f}% above 30-day low (near 30d avg {format_inr(avg_30d)}) → Wait for a 5%+ dip if not urgent"
            reason_hi = f"30-दिन के न्यूनतम से {pct_above_30d_low:.1f}% ऊपर (औसत {format_inr(avg_30d)}) → जरूरी न हो तो गिरावट का इंतज़ार करें"

    return PriceAnalysis(
        current_price=cur,
        low_30d=low_30d,
        low_30d_date=low_30d_date,
        high_30d=high_30d,
        high_30d_date=high_30d_date,
        avg_30d=avg_30d,
        change_7d_pct=change_7d_pct,
        change_30d_pct=change_30d_pct,
        lowest_ever_price=lowest_ever,
        lowest_ever_date=lowest_ever_date,
        pct_above_30d_low=pct_above_30d_low,
        pct_above_lowest_ever=pct_above_ever,
        deal_score=deal_score,
        deal_quality=deal_quality,
        recommendation_action=action,
        recommendation_reason_en=reason_en,
        recommendation_reason_hi=reason_hi,
        drop_probability_label=drop_prob_label,
        drop_probability_pct=drop_prob_pct,
        prediction_confidence=confidence,
        history_points=len(prices),
        sparkline=make_sparkline(prices),
        sale_proximity=sale,
    )


def format_analysis_message(product: Product, analysis: PriceAnalysis, lang: str = "en") -> str:
    """Format the structured analysis card matching the requested layout."""
    title_escaped = html.escape(product.title[:160])
    platform_label = product.platform.capitalize()
    if product.platform == "amazon":
        platform_label = "Amazon.in"
    elif product.platform == "tatacliq":
        platform_label = "Tata Cliq"

    low_date = analysis.low_30d_date.strftime("%d %b %Y")
    stock_badge = "" if product.in_stock else " ⚠️ <i>(Currently Out of Stock)</i>"

    if analysis.change_7d_pct is None:
        change_line = "📉 Change: Tracking started (building 7d/30d trend)" if lang == "en" else "📉 बदलाव: ट्रैकिंग आज शुरू हुई"
    else:
        sign = "+" if analysis.change_7d_pct > 0 else ""
        change_30 = (
            f" | {('+' if analysis.change_30d_pct > 0 else '')}{analysis.change_30d_pct:.1f}% (30d)"
            if analysis.change_30d_pct is not None
            else ""
        )
        change_line = f"📉 Change: {sign}{analysis.change_7d_pct:.1f}% in last 7 days{change_30}"

    mrp_note = ""
    if product.mrp and product.mrp > analysis.current_price:
        off = (product.mrp - analysis.current_price) / product.mrp * 100.0
        mrp_note = f" <i>(MRP {format_inr(product.mrp)} · {off:.0f}% off)</i>"

    reason = analysis.recommendation_reason_hi if lang == "hi" else analysis.recommendation_reason_en
    ever_line = (
        f"\n🏆 Lowest Ever: <b>{format_inr(analysis.lowest_ever_price)}</b> "
        f"({analysis.lowest_ever_date.strftime('%d %b %Y')} · +{analysis.pct_above_lowest_ever:.1f}% now)"
    )

    sale_line = ""
    if analysis.sale_proximity.status == "active":
        sale_line = f"\n🎉 <b>Active Sale:</b> {html.escape(analysis.sale_proximity.event_name)}"
    elif analysis.sale_proximity.status == "upcoming":
        sale_line = (
            f"\n🗓 <b>Upcoming Sale ({analysis.sale_proximity.days_away}d):</b> "
            f"{html.escape(analysis.sale_proximity.event_name)}"
        )

    variant_line = f"\n🎨 Variant: <code>{html.escape(product.variant_key)}</code>" if product.variant_key != "default" else ""
    rating_line = f" · ⭐ {product.rating:.1f}" if product.rating else ""

    return (
        f"📦 <b>{title_escaped}</b>{stock_badge}\n"
        f"🛒 Platform: <b>{html.escape(platform_label)}</b>{rating_line}{variant_line}\n"
        f"💰 Current Price: <b>{format_inr(analysis.current_price)}</b>{mrp_note}\n"
        f"📉 30-Day Low: <b>{format_inr(analysis.low_30d)}</b> (on {low_date})\n"
        f"📈 30-Day High: <b>{format_inr(analysis.high_30d)}</b>\n"
        f"📊 Average (30d): <b>{format_inr(analysis.avg_30d)}</b>\n"
        f"{change_line}"
        f"{ever_line}\n"
        f"〰️ Trend: <code>{analysis.sparkline}</code> ({analysis.history_points} pts)\n\n"
        f"⭐ Deal Score: <b>{analysis.deal_score}/10</b> ({analysis.deal_quality})\n"
        f"🧠 Recommendation: <b>{analysis.recommendation_action}</b> — {html.escape(reason)}\n"
        f"📈 Drop Probability (next 5 days): <b>{analysis.drop_probability_label} (≈{analysis.drop_probability_pct}%)</b> "
        f"· Confidence: <b>{analysis.prediction_confidence}</b>"
        f"{sale_line}"
    )
