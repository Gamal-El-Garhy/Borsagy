# Borsagy (بورصجي)

A non-custodial decision-support and backtesting platform for the Egyptian Exchange (EGX).

Borsagy analyzes price action, applies EGX market rules, tags Shariah status, scores geopolitical and macro risk, and lets you rehearse decisions with paper trading. **It never places orders**: the system advises, you decide and act through your own licensed broker.

> Not financial advice. Data comes from free third-party feeds and may be delayed or incomplete.

## Screenshots

Taken on a local run with made-up sample prices, not real market data.

**Position advisor**

![Position advisor](docs/screenshots/advisor.png)

**Portfolio**

![Portfolio](docs/screenshots/portfolio.png)

**Backtester**

![Backtester](docs/screenshots/backtest.png)

**Charts and indices**

![Charts and indices](docs/screenshots/charts.png)

**Watchlist**

![Watchlist](docs/screenshots/watchlist.png)

## Features

- **EGX rules as code:** 10% halt / 20% limit checks, Sunday to Thursday calendar, T+0 vs T+2 settlement, fee-netted P&L (0.35%).
- **Price-action strategies:** swing retest and higher-close-with-volume confirmation, with fakeout (upper-wick) filtering.
- **Backtesting:** enters on the next candle open (no lookahead), compounded equity curve, daily-equity Sharpe ratio.
- **Position advisor:** enter a price and quantity to get net P&L, trailing stop, and next resistance target.
- **Watchlist and scanner:** EGX30 / EGX70 / EGX33 / EGX100 universes, per-user starred list, BUY / SELL / HOLD badges.
- **Shariah badge:** EGX 33 membership shown on every row; informational only, never blocks analysis.
- **Macro and geopolitical risk:** RSS-based risk scoring that can reduce suggested position size.
- **Excel import/export:** upload a portfolio `.xlsx` (size and row caps enforced); exports are formula-injection safe. A sample file is in `frontend/public/sample-portfolio.xlsx`.
- **Auth and security:** bcrypt password hashing, JWT (12h), maximum 2 active devices (oldest session evicted), 15-minute password-reset tokens, user-scoped data, CORS allow-list and per-route rate limiting.
- **UI:** Next.js multi-page app with TradingView Lightweight Charts, Arabic (RTL) and English, dark and light themes. A Streamlit dashboard and an optional Telegram bot are also included.

## Architecture

Hexagonal (ports and adapters). Domain rules have no dependency on vendors, the database, or the UI.

```text
src/
  domain/          entities, EGX rules, ports (interfaces)
  auth/            password hashing, JWT, session limits
  strategies/      pluggable signal strategies
  pipeline/        chain of stages: data sanity, market rules, Shariah tag, geopolitics, fees
  backtesting/     backtest engine
  advisor/         position advisor
  portfolio/       valuation and concentration rules
  adapters/        yfinance, TradingView, EGX indices, macro news, Excel, SQLAlchemy, Telegram
  api/             FastAPI REST API
  ui/              Streamlit dashboard
frontend/          Next.js app
tests/             pytest suite (no network or tokens required)
docs/              requirements, architecture, engineering manual, stakeholder overview
```

Stack: Python 3.12, FastAPI, SQLAlchemy, PostgreSQL, pandas / pandas-ta, Next.js 16, React 19, TypeScript, Tailwind, Docker, GitHub Actions.

## Getting started

### Backend with Docker

```bash
cp .env.example .env
# edit .env: set POSTGRES_PASSWORD and JWT_SECRET_KEY (at least 32 random bytes)
docker compose up --build
```

- API: http://localhost:8000 (health check at `/health`, interactive docs at `/docs`)
- Streamlit dashboard: http://localhost:8501
- Telegram bot (optional): set `TELEGRAM_BOT_TOKEN`, then `docker compose --profile telegram up`

### Frontend

```bash
cd frontend
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Open http://localhost:3000.

### Tests and checks

```bash
pip install -r requirements.txt -r requirements-dev.txt
export JWT_SECRET_KEY=any_test_secret_at_least_32_bytes_long
ruff check src tests
mypy src
pytest -v
```

The same checks, plus frontend lint and build, run in CI on every push and pull request.

An optional load script, `scripts/stress_test_egx.py`, scans the EGX100 list in parallel and prints elapsed time and peak memory.

## Configuration

See `.env.example`. Main variables: `DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ALLOWED_ORIGINS`, `API_RATE_LIMIT_PER_MINUTE`, optional `SMTP_*` for password-reset email (without SMTP in development, reset tokens are logged locally), and `TELEGRAM_BOT_TOKEN`.

## Development approach

Spec-driven and AI-assisted: requirements, ambiguities, architecture, and an engineering manual were written first (see `docs/`), then implemented in milestones, each verified by tests and review.

## Author

Gamal Emad Elgarhy, Cairo University. [GitHub](https://github.com/Gamal-El-Garhy)
