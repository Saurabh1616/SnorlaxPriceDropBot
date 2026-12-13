"""Handler registration order."""

from bot.handlers import admin, product, settings, start, watchlist

ALL_HANDLERS = [
    *start.HANDLERS,
    *watchlist.HANDLERS,
    *settings.HANDLERS,
    *admin.HANDLERS,
    *product.HANDLERS,  # Must be last because it includes catch-all text handler
]
