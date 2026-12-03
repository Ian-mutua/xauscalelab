# XAU_ScaleLab

**Precision Through Analysis.**

XAU_ScaleLab is an autonomous Telegram market-intelligence platform for XAUUSD.

## Implemented modules

- FastAPI health/settings API
- aiogram 3 Telegram bot and publisher
- Twelve Data XAUUSD quote/candle provider
- UTC-normalized provider timestamps, market-data freshness states, and stale/future-data rejection
- EMA, RSI, ATR and Bollinger technical analysis
- Independent NO TRADE and candidate signal validation
- Signal lifecycle state calculation
- Scheduled valid-signal generation and price-driven signal lifecycle updates using fresh market data
- NewsAPI retrieval and source-attributed summarization
- Creative Commons CC0/CC BY editorial-image retrieval, verified OHLC charts, and source-attributed news infographics
- Optional Finnhub US economic-calendar reports when `ECONOMIC_CALENDAR_API_KEY` is configured
- Native Telegram polls
- Autonomous randomized news, market, education, question, poll, quote, joke, fact and greeting selection
- Persistent publication history, exact deduplication and pause/resume state
- APScheduler jobs that start automatically at application startup
- Configurable quiet hours and hourly/daily publishing ceilings
- SQLite development database and PostgreSQL-ready SQLAlchemy configuration
- Startup recovery, structured logging and Docker deployment

## Environment variables

Required:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHANNEL_USERNAME` or existing `CHANNEL_USERNAME`
- `TELEGRAM_ADMIN_IDS` or existing `ADMIN_USER_ID`
- `TWELVE_DATA_API_KEY`

Recommended:
- `DATABASE_URL`
- `NEWS_API_KEY`
- `MARKET_DATA_PROVIDER`
- `MT5_SYMBOLS`
- `ECONOMIC_CALENDAR_API_KEY`
- `TIMEZONE=Africa/Nairobi`
- `MARKET_FRESHNESS_SECONDS=300`

Never commit `.env` or log authentication secrets.

## Local setup

```powershell
cd C:\Users\antte\Desktop\xauscalelab
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python XAU_ScaleLab.py
```

Open `http://localhost:8000/health`.

For PostgreSQL:

```env
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/xau_scalelab
```

The application creates SQLAlchemy tables automatically at startup.

## Tests

```powershell
python -m pytest -q
```

## Telegram acceptance test

```powershell
python scripts/telegram_acceptance.py
```

The test sends an explicit text and native poll publication to the configured channel.

## Docker

```powershell
docker compose up --build -d
docker compose logs -f xau-scalelab
```

## Production notes

- Use PostgreSQL rather than SQLite.
- Keep `.env` outside source control.
- Telegram polling and autonomous scheduler run in the application lifecycle. A first eligible post
  is attempted shortly after startup; follow-on checks run every 10 minutes and the default
  publishing throttle is one post per 30 minutes, at most 2 per hour and 12 per rolling day.
- Automation defaults ON and its `/pause` or `/resume` state is persisted in the database.
- News articles and content identities are retained in `content_history`, so duplicate items are
  skipped across restarts. Failed sends can be retried; successful sends are not repeated.
- Set `QUIET_HOURS_START` and `QUIET_HOURS_END` in EAT to control quiet hours; equal values disable
  the quiet window. `MIN_POST_INTERVAL_MINUTES`, `MAX_POSTS_PER_HOUR`, and `MAX_POSTS_PER_DAY`
  configure publishing limits.
- Economic calendar data is not active until a verified calendar provider is implemented and
  configured. `ECONOMIC_CALENDAR_API_KEY` must be a Finnhub API token. Reports include only
  provider-returned upcoming US medium/high-impact events; no events or market reactions are invented.
- Signal generation and updates require a fresh provider quote and sufficient verified OHLC history.
  NO TRADE remains valid when the strategy criteria are not met; levels are analytical scenarios,
  never broker executions.
- XAUUSD market updates are withheld unless the actual provider quote timestamp is within
  `MARKET_FRESHNESS_SECONDS`. Twelve Data's `last_quote_at` is used for tick time; hourly candles are
  explicitly requested in UTC and future or malformed values are rejected.
