# Architecture Overview

## Modules

- **`main.py`**: Boots configuration, SQLite/PostgreSQL engine, `ScraperRegistry`, `PriceService`, `MonitoringScheduler`, and runs either an `aiohttp` webhook + `/health` HTTP server (for Render/Railway/VPS) or long polling (for local dev).
- **`bot/database/`**: Async SQLAlchemy 2.0 ORM (`User`, `Product`, `PriceHistory`, `TrackedItem`, `PendingRequest`) and repository layer.
- **`bot/scrapers/`**: Modular adapter pattern (`BaseScraper`) with `HttpClient` (rotating browser User-Agents, proxy pool rotation, domain throttling, exponential retries via `tenacity`, TTL cache, optional ScraperAPI fallback) and official API hooks for Amazon PA-API 5.0 and Flipkart Affiliate API.
- **`bot/services/analytics.py` & `sales_calendar.py`**: Computes 30-day low/high/average, 7d/30d % deltas, deal score (0–10), buy/wait verdicts, drop probability & confidence, and Indian sale window detection.
- **`bot/services/charts.py`**: Generates dark-mode Matplotlib PNG price history graphs and shareable PNG Deal Cards.
- **`bot/services/forcesub.py`**: Persists blocked user payloads in `pending_requests` so tapping **🔄 Try Again** after joining `@Snorlax08` replays the exact request seamlessly.
- **`bot/services/scheduler.py`**: `APScheduler` job checking due products every 5 minutes (respecting 30m high-priority / 60m normal intervals) and delivering Daily/Weekly summaries.
