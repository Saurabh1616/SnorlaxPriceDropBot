# Contributing to Snorlax Price Drop Bot

Thank you for your interest in contributing to **Snorlax Price Drop Bot**!

## Development Setup

1. Fork the repository and create a new branch from `main`:
   ```bash
   git checkout -b feat/your-feature-name
   ```
2. Set up a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
   pip install -r requirements-dev.txt
   ```
3. Copy `.env.example` to `.env` if you plan to run the bot locally.

## Code Quality & Testing

Before opening a pull request, make sure linting and all unit tests pass:

```bash
ruff check bot tests main.py
pytest -v
```

## Adding a Store Scraper

1. Create `bot/scrapers/<store>.py` subclassing `BaseScraper`.
2. Implement `platform_key`, `platform_display`, `domains`, `extract_product_id()`, `fetch_product()`, and optionally `search()`.
3. Register the adapter in `ScraperRegistry.adapters` inside `bot/scrapers/registry.py`.
4. Add unit tests with fixture HTML/JSON in `tests/test_scrapers.py`.

## Pull Request Guidelines

- Keep pull requests focused on a single bug fix, scraper, or feature.
- Update `README.md` or `docs/` if you add new commands, environment variables, or supported stores.
- Ensure GitHub Actions CI passes before merging.
