"""Voice/audio deal summary generator (English & Hindi) using gTTS."""

from __future__ import annotations

import asyncio
import io

from gtts import gTTS

from bot.database.models import Product
from bot.services.analytics import PriceAnalysis


def build_voice_summary_text(product: Product, analysis: PriceAnalysis, lang: str = "en") -> str:
    """Build a concise, natural spoken summary of the product's price analysis."""
    title_short = " ".join(product.title.split()[:9])
    cur = int(round(analysis.current_price))
    low = int(round(analysis.low_30d))
    avg = int(round(analysis.avg_30d))

    if lang == "hi":
        verdict = (
            "अभी खरीदना सही रहेगा"
            if analysis.recommendation_action == "Buy now"
            else ("कुछ दिन इंतज़ार करना बेहतर है" if analysis.recommendation_action == "Wait a few days" else "कीमत पर नज़र रखें")
        )
        return (
            f"{title_short}। अभी की कीमत {cur} रुपये है। "
            f"पिछले 30 दिनों का सबसे कम दाम {low} रुपये और औसत {avg} रुपये रहा है। "
            f"डील स्कोर 10 में से {analysis.deal_score} है। "
            f"हमारी सलाह है कि {verdict}।"
        )

    return (
        f"{title_short} on {product.platform}. "
        f"Current price is {cur} rupees. "
        f"Thirty day low is {low} rupees, and the average is {avg} rupees. "
        f"Deal score is {analysis.deal_score} out of 10, rated {analysis.deal_quality}. "
        f"Recommendation: {analysis.recommendation_action}. {analysis.recommendation_reason_en}."
    )


def _synthesize_mp3(text: str, lang: str) -> io.BytesIO:
    tts = gTTS(text=text, lang="hi" if lang == "hi" else "en", slow=False)
    buf = io.BytesIO()
    tts.write_to_fp(buf)
    buf.seek(0)
    buf.name = "deal_summary.mp3"
    return buf


async def render_voice_summary_mp3(product: Product, analysis: PriceAnalysis, lang: str = "en") -> io.BytesIO:
    text = build_voice_summary_text(product, analysis, lang=lang)
    return await asyncio.to_thread(_synthesize_mp3, text, lang)
