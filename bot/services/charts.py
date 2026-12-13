"""Price history chart and shareable deal card image generation via Matplotlib."""

from __future__ import annotations

import io
from collections.abc import Sequence
from textwrap import wrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from bot.database.models import PriceHistory, Product
from bot.services.analytics import PriceAnalysis, format_inr


def render_price_chart(product: Product, history: Sequence[PriceHistory], analysis: PriceAnalysis) -> io.BytesIO:
    """Render a crisp dark-mode 30-day price history chart as PNG bytes."""
    ordered = sorted(history, key=lambda h: h.recorded_at)
    if not ordered:
        dates = [product.last_checked_at]
        prices = [product.current_price]
    else:
        dates = [h.recorded_at for h in ordered]
        prices = [float(h.price) for h in ordered]

    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=150)
    fig.patch.set_facecolor("#0f172a")
    ax.set_facecolor("#111c33")

    if len(dates) >= 2:
        ax.plot(dates, prices, color="#38bdf8", linewidth=2.5, marker="o", markersize=4, label="Price (₹)")
        ax.fill_between(dates, prices, min(prices) * 0.96, color="#38bdf8", alpha=0.14)
    else:
        ax.scatter(dates, prices, color="#38bdf8", s=90, zorder=5, label="Current Price")

    ax.axhline(analysis.low_30d, color="#22c55e", linestyle="--", linewidth=1.3, alpha=0.85, label=f"30d Low: {format_inr(analysis.low_30d)}")
    ax.axhline(analysis.avg_30d, color="#f59e0b", linestyle=":", linewidth=1.3, alpha=0.85, label=f"30d Avg: {format_inr(analysis.avg_30d)}")

    title_wrapped = "\n".join(wrap(product.title[:95], width=55))
    ax.set_title(
        f"{title_wrapped}\n{product.platform.upper()} · Now {format_inr(analysis.current_price)} · Deal Score {analysis.deal_score}/10",
        color="#f8fafc",
        fontsize=11,
        fontweight="bold",
        pad=12,
        loc="left",
    )
    ax.set_ylabel("Price (INR ₹)", color="#cbd5e1", fontsize=10)
    ax.tick_params(colors="#94a3b8", labelsize=8.5)
    ax.grid(color="#1e293b", linestyle="-", linewidth=0.8)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color("#334155")

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.autofmt_xdate(rotation=25)

    legend = ax.legend(loc="upper right", frameon=True, facecolor="#0f172a", edgecolor="#334155", fontsize=8.5)
    for txt in legend.get_texts():
        txt.set_color("#e2e8f0")

    fig.text(
        0.99,
        0.02,
        f"Snorlax Price Tracker · {analysis.recommendation_action}",
        ha="right",
        va="bottom",
        color="#64748b",
        fontsize=8,
    )

    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    buf.name = "price_history.png"
    return buf


def render_deal_card(product: Product, analysis: PriceAnalysis) -> io.BytesIO:
    """Render a shareable social/group PNG Deal Card."""
    fig, ax = plt.subplots(figsize=(8.2, 4.4), dpi=160)
    fig.patch.set_facecolor("#0b1120")
    ax.set_facecolor("#0b1120")
    ax.axis("off")

    score_color = "#22c55e" if analysis.deal_score >= 8 else ("#eab308" if analysis.deal_score >= 6 else "#f97316")

    # Header pill
    ax.text(0.04, 0.90, f"SNORLAX DEAL CARD  ·  {product.platform.upper()}", color="#38bdf8", fontsize=11, fontweight="bold")
    ax.text(
        0.96,
        0.90,
        f"SCORE {analysis.deal_score}/10 ({analysis.deal_quality.upper()})",
        color=score_color,
        fontsize=11,
        fontweight="bold",
        ha="right",
    )

    # Product title
    wrapped = "\n".join(wrap(product.title[:110], width=48))
    ax.text(0.04, 0.72, wrapped, color="#f8fafc", fontsize=14, fontweight="bold", va="top")

    # Big price
    ax.text(0.04, 0.43, format_inr(analysis.current_price), color="#22c55e", fontsize=28, fontweight="bold")
    if product.mrp and product.mrp > analysis.current_price:
        off = (product.mrp - analysis.current_price) / product.mrp * 100.0
        ax.text(0.42, 0.45, f"MRP {format_inr(product.mrp)} ({off:.0f}% OFF)", color="#94a3b8", fontsize=12)

    # Stats strip
    stats = (
        f"30d Low: {format_inr(analysis.low_30d)}    |    "
        f"30d Avg: {format_inr(analysis.avg_30d)}    |    "
        f"30d High: {format_inr(analysis.high_30d)}"
    )
    ax.text(0.04, 0.25, stats, color="#cbd5e1", fontsize=10.5)

    # Recommendation
    ax.text(
        0.04,
        0.11,
        f"Verdict: {analysis.recommendation_action} — {analysis.recommendation_reason_en[:95]}",
        color="#e2e8f0",
        fontsize=10,
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#1e293b", edgecolor=score_color, linewidth=1.2),
    )

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    buf.seek(0)
    buf.name = "deal_card.png"
    return buf
