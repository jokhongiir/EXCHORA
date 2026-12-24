# EXCHORA

EXCHORA is a Telegram-first currency exchange request platform. This repository contains a first runnable MVP: a FastAPI service with exact decimal calculations and a responsive React client with user and admin views.

## Run locally

1. Copy `.env.example` to `.env` and set secrets before exposing the service.
2. Start the API: `cd apps/backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && uvicorn app.main:app --reload`
3. Start the client: `cd apps/mini-app && npm install && npm run dev`
4. Open `http://localhost:5173`. API docs are at `http://localhost:8000/docs`.

To run the Telegram bot, install `apps/bot/requirements.txt` in a Python environment and run `python apps/bot/main.py` from the repository root. Set `TELEGRAM_BOT_TOKEN` and set `MINI_APP_URL` to the publicly reachable HTTPS URL of the Mini App. Telegram cannot open a local `localhost` address from a user's device.

## Vercel deployment layout

The root `vercel.json` deploys the Vite Mini App at `/`, routes `/api/*` to FastAPI, and runs the polling bot as a single Frankfurt daemon. The bot receives the backend's private service URL through the Vercel-managed `EXCHORA_API_URL` binding and implements `/rates`. Do not manually define that binding variable. Set `DATABASE_URL` to hosted PostgreSQL and set `TELEGRAM_BOT_TOKEN`, `ADMIN_TOKEN`, and `MINI_APP_URL` as Vercel environment variables. Services and daemons are currently Vercel beta features.

The default database is SQLite for local development. Set `DATABASE_URL` to PostgreSQL for deployment. Admin routes use a bearer token configured with `ADMIN_TOKEN`; Telegram login verifies WebApp init data when `TELEGRAM_BOT_TOKEN` is set. The client includes a demo admin view; production authentication and deployment secrets must be configured before use with real users or funds.

## MVP scope

- Currency directions and server-side Decimal quote calculation.
- Request creation with a stored rate snapshot and idempotency key.
- User request listing and cancellation.
- Admin dashboard, request status updates, rate management, and audit log.
- Telegram WebApp authentication endpoint and bot-ready API surface.

No payment is automatically accepted or executed. The admin must explicitly confirm completion.
