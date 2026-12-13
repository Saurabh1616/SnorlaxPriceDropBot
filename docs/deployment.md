# Deployment Guide

## 1. Render (Webhook + `/health`)

- Build Command: `pip install -r requirements.txt`
- Start Command: `python main.py`
- Health Check Path: `/health`
- Required Env Vars:
  - `BOT_TOKEN`: Telegram bot token from `@BotFather`
  - `CHANNEL_ID`: `@Snorlax08` (bot must be added as Admin to the channel)
  - `CHANNEL_LINK`: `https://t.me/Snorlax08`
  - `WEBHOOK_SECRET`: Auto-generated random secret string
- Render automatically sets `PORT` and `RENDER_EXTERNAL_URL`. The bot detects `RENDER_EXTERNAL_URL` and automatically registers the Telegram webhook at `https://<service>.onrender.com/webhook`.
- For persistent history across free-tier ephemeral filesystem restarts, attach a **PostgreSQL** database and set `DATABASE_URL`.

## 2. Railway / VPS (Docker Compose)

```bash
docker compose up -d --build
```

In `docker-compose.yml`, PostgreSQL 16 runs alongside the bot container with persistent volume `pgdata`.
