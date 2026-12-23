<p align="center">
  <img src="assets/logo.png" width="160" alt="Snorlax Price Drop Bot Logo" />
</p>

# Snorlax Price Drop Bot (India)

[![CI](https://github.com/Saurabh1616/SnorlaxPriceDropBot/actions/workflows/ci.yml/badge.svg)](https://github.com/Saurabh1616/SnorlaxPriceDropBot/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A production-ready Telegram Price Drop Tracker & Smart Buying Advisor for major Indian e-commerce stores — **Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq, Snapdeal**, plus modular Schema.org fallback for other Indian stores.

- **Live Bot**: [@PriceDrop08_AlertBot](https://t.me/PriceDrop08_AlertBot)
- **Channel**: [@Snorlax08](https://t.me/Snorlax08)
- **Health Endpoint**: `https://snorlax-price-drop-bot.onrender.com/health`

## Key Features

1. **Instant Product Analysis (Link or Search Query)**
   - Current price, 30-day low (with date), 30-day high, 30-day average, 7d/30d % change, and lowest-ever tracking
   - **Deal Score (0–10)** + Deal Quality rating (`Excellent`, `Good`, `Average`, `Poor`)
   - **Should I buy now or wait?** recommendation with transparent reasoning
   - **3–7 Day Drop Probability** & prediction confidence using trend slope, range position, day-of-week effect, and the Indian festive/sale calendar (Republic Day, Prime Day, Freedom Sale, Great Indian Festival / Big Billion Days, Diwali, etc.)
   - **Matplotlib PNG Price History Charts**, shareable **Deal Cards**, & **EN/HI Audio Summaries** (`gTTS`)
   - **Cross-Platform Price Comparison** ("Compare Sites" / `/compare`) & variant selection

2. **Real-Time Price Drop Alerts & Monitoring**
   - Alert rules: **Target Price (≤ ₹X)**, **% Drop (X%)**, **Significant Drop (≥5%)**, or **Any Drop**
   - Continuous background monitoring via `APScheduler` (30 min for high-priority/target alerts, 60 min for normal items)
   - Instant Telegram notification with old → new price, % drop, product link, and updated Buy/Wait advice
   - Pause / Resume / Stop / Refresh controls + Daily & Weekly watchlist digests + CSV export

3. **Force-Subscribe with Zero-Friction "Try Again"**
   - Checks channel membership (`CHANNEL_ID`, e.g., `@Snorlax08`)
   - Persists the user's exact link or search query in the database before showing **📢 Join Channel** + **🔄 Try Again**
   - Tapping **🔄 Try Again** after joining automatically processes the saved request without asking the user to re-send it

4. **Multi-Language & Group Support**
   - Full **English** and **हिन्दी (Hindi)** UI toggle in `/settings`
   - Group chat support (group admins can manage shared group watchlists)
   - User-controlled affiliate tagging on buy links

## Bot Commands

| Command | Description |
| :--- | :--- |
| `/start` | Interactive main menu & quick start guide |
| `/check <url or query>` | Analyze a product link (or share text + link) or search |
| `/compare <query>` | Compare prices across Amazon, Flipkart, Meesho, Myntra & Snapdeal |
| `/myproducts` (`/watchlist`) | View & manage tracked products (Pause/Resume/Stop/Chart/Export) |
| `/refresh` | Refresh live prices for your tracked products |
| `/settings` | Toggle Language (EN/HI), Daily/Weekly Digest, and Affiliate tags |
| `/export` | Export your watchlist as a CSV file |
| `/pause <id>` / `/resume <id>` / `/stop <id>` | Control tracking for a specific watchlist item |
| `/about` | Bot version, supported stores & privacy details |
| `/ping` | Check bot response latency & uptime |
| `/help` | Full command reference & supported stores |
| `/admin` / `/forcecheck` / `/broadcast` | Admin stats, manual scheduler run & broadcast (`ADMIN_IDS`) |

## Quick Local Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set BOT_TOKEN (from @BotFather)
python main.py
```

## Docker Deployment (with PostgreSQL)

```bash
cp .env.example .env
# Set BOT_TOKEN in .env
docker compose up -d --build
```

## Render Deployment

1. Push to GitHub (includes `render.yaml` with `/health` check and webhook auto-setup via `RENDER_EXTERNAL_URL`).
2. Create a **Web Service** on Render using `render.yaml` or Python runtime (`pip install -r requirements.txt` -> `python main.py`).
3. Set `BOT_TOKEN` in Render Environment Variables (plus `DATABASE_URL` if using Render Postgres).

## Adding a New Platform Scraper

1. Create `bot/scrapers/<store>.py` subclassing `BaseScraper`.
2. Implement `platform_key`, `platform_display`, `domains`, `extract_product_id()`, `fetch_product()`, and optionally `search()`.
3. Register an instance in `ScraperRegistry.adapters` inside `bot/scrapers/registry.py`.

## Testing & Linting

```bash
pip install -r requirements-dev.txt
ruff check bot tests main.py
pytest -v
```

## Contributing & License

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before submitting a pull request.

Licensed under the [MIT License](LICENSE).
