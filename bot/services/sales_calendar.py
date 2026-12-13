"""Indian e-commerce sale & festival calendar detector."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class SaleEvent:
    name: str
    month: int
    start_day: int
    end_day: int
    typical_discount_note: str


# Major recurring Indian e-commerce sale windows
INDIAN_SALES: tuple[SaleEvent, ...] = (
    SaleEvent("Republic Day Sale (Great Republic / Big Saving Days)", 1, 14, 26, "Electronics & fashion often drop 10–25%"),
    SaleEvent("Holi / Spring Savings Sale", 3, 1, 10, "Fashion & home essentials see seasonal markdowns"),
    SaleEvent("Summer / Mega Electronics Days", 5, 1, 10, "Appliances, ACs & laptops see bank + coupon offers"),
    SaleEvent("Prime Day & GOAT / Freedom Warmup", 7, 12, 22, "Strong smartphone, laptop & audio deals"),
    SaleEvent("Independence Day Freedom Sale", 8, 6, 16, "Site-wide bank discounts & flash drops"),
    SaleEvent("Festive Early Bird / Navratri Sale", 9, 25, 30, "Pre-Diwali markdowns begin across categories"),
    SaleEvent("Great Indian Festival & Big Billion Days", 10, 1, 25, "Biggest annual discounts in India"),
    SaleEvent("Diwali & Black Friday Cyber Sale", 11, 1, 30, "Festive clearance + Black Friday tech drops"),
    SaleEvent("Year-End / Christmas Clearance Sale", 12, 18, 31, "Apparel, audio & winter clearance deals"),
)


@dataclass(frozen=True)
class SaleProximity:
    status: str  # "active" | "upcoming" | "none"
    event_name: str = ""
    days_away: int = 0
    note: str = ""


def detect_sale_window(today: date | None = None, lookahead_days: int = 14) -> SaleProximity:
    d = today or date.today()
    for ev in INDIAN_SALES:
        try:
            start = date(d.year, ev.month, ev.start_day)
            end = date(d.year, ev.month, ev.end_day)
        except ValueError:
            continue
        if start <= d <= end:
            return SaleProximity(status="active", event_name=ev.name, days_away=0, note=ev.typical_discount_note)
        if d < start <= d + timedelta(days=lookahead_days):
            return SaleProximity(
                status="upcoming",
                event_name=ev.name,
                days_away=(start - d).days,
                note=ev.typical_discount_note,
            )
    # Check January rollover in late December
    if d.month == 12:
        jan_ev = INDIAN_SALES[0]
        start = date(d.year + 1, jan_ev.month, jan_ev.start_day)
        if start <= d + timedelta(days=lookahead_days):
            return SaleProximity(
                status="upcoming",
                event_name=jan_ev.name,
                days_away=(start - d).days,
                note=jan_ev.typical_discount_note,
            )
    return SaleProximity(status="none")
