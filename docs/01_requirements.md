# Borsagy — Software Requirements Specification

**Document:** `docs/01_requirements.md`  
**Status:** Baseline, refined 2026-12-04 (8 tickers, `EGX33_VERIFIED` / `NON_EGX33_UNVERIFIED` badge, geopolitics pass-through)
**Audience:** Engineering, research, and compliance reviewers

## 1. Project Vision

Borsagy is a reliable, non-custodial decision-support and backtesting assistant for the Egyptian Exchange (EGX).

The platform analyzes price action, applies EGX market rules, tags Shariah status, scores geopolitical and macro risk, and validates strategies on historical data before it issues alerts. It supports paper trading so operators can rehearse decisions without sending orders to a broker.

Borsagy does **not** place live orders. Automated live execution is out of scope because of Financial Regulatory Authority (FRA) constraints and the absence of a public retail broker API suitable for unattended order routing. The system advises; the operator decides and acts outside the platform.

Design goals for this baseline:

- Institutional-grade separation of domain rules from data sources and notification channels.
- Scalable ingestion so a delayed free feed can later be replaced by a paid real-time EGX feed.
- Maintainable modules that can be unit-tested without a network, a broker, or a chat client.

## 2. Starter Watchlist

The MVP watches eight EGX tickers. Symbols use the `.CA` suffix so data providers and storage agree on identity. Every name runs through the same technical, geopolitical, and backtesting pipeline. Shariah status is a badge on the output, not a reason to skip or thin out that work.

| Ticker | Name / sector | Shariah badge |
| --- | --- | --- |
| `TMGH.CA` | Core watchlist | `EGX33_VERIFIED` |
| `ETEL.CA` | Core watchlist | `EGX33_VERIFIED` |
| `EGAL.CA` | Core watchlist | `EGX33_VERIFIED` |
| `ADIB.CA` | Core watchlist | `EGX33_VERIFIED` |
| `EFIH.CA` | Core watchlist | `EGX33_VERIFIED` |
| `ABUK.CA` | Extended watchlist | `NON_EGX33_UNVERIFIED`. Full pipeline, plus high-volatility risk checks. |
| `CRST.CA` | Extended watchlist | `NON_EGX33_UNVERIFIED`. Full pipeline, plus high-volatility risk checks. |
| `BIOC.CA` | GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals | `NON_EGX33_UNVERIFIED`. Full pipeline, equal to every other ticker. |

`TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA` start as `EGX33_VERIFIED`. `ABUK.CA`, `CRST.CA`, and `BIOC.CA` start as `NON_EGX33_UNVERIFIED` and still run the full technical, geopolitical, and backtesting pipeline. Membership must be re-checked against the published EGX 33 list; the table above is the starter assumption, not a permanent legal determination.

## 3. Functional Requirements

### 3.1 Candle and Price Action Engine

The engine reads confirmed OHLCV candles and produces structured price-action facts for downstream strategies and agents.

It shall:

- Identify the active trading range (range high, range low, and whether price is inside, breaking, or retesting the range).
- Mark swing structure with Pivot High and Pivot Low.
- Detect support and resistance retest zones, including failed breaks that return into the prior zone.
- Validate consecutive higher closes only when both of the following confirm the sequence:
  - Volume ratio versus a recent baseline is sufficient (a higher close on weak volume does not confirm).
  - Upper-wick / fakeout detection does not classify the bar as a rejection (a long upper wick relative to the body invalidates a naive higher-close reading).

Outputs are domain facts (levels, swings, confirmation flags). They are not broker orders and they are not notification text.

### 3.2 EGX Market Rules Engine

The rules engine encodes market mechanics that change position value and whether a signal is tradable.

It shall:

- Distinguish `T+0` stocks (same-day sell permitted) from `T+2` settlement stocks (sale constrained by the settlement cycle). Settlement class is carried on the decision. It is not a hard veto.
- Treat a trading halt and near-zero liquidity as hard vetoes. Remain aware of the 10% trading halt and the 20% daily price limit, and show when price is pressed against the daily limit. The daily limit is context for the operator. It is not itself a hard veto.
- Compute net profit and loss after brokerage and after EGX and MCDR fees. Gross price change is not reported as P&L.

Fee amounts and the T+0 / T+2 classification are configuration or reference data consumed by the domain, not constants buried in a notifier.

### 3.3 Shariah Status Badge (informational, non-blocking)

The Shariah stage is strictly an informational badge. The only badge values are `EGX33_VERIFIED` and `NON_EGX33_UNVERIFIED`. The stage attaches one of those values and continues. It does not change confidence, position size, or the pass/veto outcome, and it does not skip later stages.

It shall:

- Set `EGX33_VERIFIED` only when the ticker is on the published EGX 33 list. The starter verified set is `TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA`.
- Set `NON_EGX33_UNVERIFIED` for every other name, including `ABUK.CA`, `CRST.CA`, and `BIOC.CA`. A missing or failed list lookup uses `NON_EGX33_UNVERIFIED`.
- Run `ABUK.CA`, `CRST.CA`, and `BIOC.CA` through the exact same full technical, geopolitical, and backtesting pipeline as verified names, with equal priority and equal efficiency. The badge is the only Shariah difference on the output.
- Show the badge on alerts, paper trades, and backtest reports. Compliance is not inferred from sector, name, or prior user preference.

The badge is decision support for the operator. It is not a fatwa.

### 3.4 Geopolitical and Macro Risk Agent

The agent ingests macro and regional news and scores likely sector impact for the watchlist.

Coverage for the MVP includes:

- USD/EGP moves
- Gas and energy developments
- Red Sea and Suez disruptions
- Global aluminum and fertilizer prices

The agent emits a risk score and a short sector-impact rationale. It does not place orders. When the technical agent signals BUY and this agent flags HIGH RISK, the pipeline keeps the BUY and attaches a confidence score penalty, a reduced position-size suggestion, and an explicit red warning banner. The operator makes the final decision. See ambiguities: signal conflict resolution.

### 3.5 Backtesting and Paper Trading Engine

No alert is issued for a strategy until that strategy has been validated on history.

The engine shall:

- Run strategies over 3–5 years of historical EGX data where that history exists for the ticker.
- Report at least Win Rate, Maximum Drawdown, and Sharpe Ratio.
- Support paper trading so signals can be tracked forward without live execution.
- Apply the same market-rules netting (brokerage and EGX/MCDR fees) used in the live decision path, so backtests do not look better than paper results by ignoring costs or settlement.
- Backtest every starter ticker, including `ABUK.CA`, `CRST.CA`, and `BIOC.CA`, on that same path. Attach `EGX33_VERIFIED` or `NON_EGX33_UNVERIFIED`. Do not omit or down-rank a name because its badge is `NON_EGX33_UNVERIFIED`.

Alerts are a consequence of a validated strategy plus current market facts. A HIGH RISK geopolitics flag travels with the alert as a penalty, a smaller suggested size, and a red warning banner. A hard veto, reserved for a failed data sanity check, a trading halt, or near-zero liquidity, stops the actionable alert.

### 3.6 Portfolio Management

The platform shall provide non-custodial portfolio management backed by `IPaperTradeRepository`.

- Users can add holdings, close holdings, view open and closed trades, and export current portfolio data.
- Portfolio files can be imported from `.xlsx` and `.csv`. Import accepts English headers (`ticker`, `quantity`, `entry_price`) and Arabic headers (`السهم`, `الكمية`, `سعر الشراء`).
- Bare starter symbols such as `TMGH` are normalized to the canonical `.CA` ticker format. Invalid rows are reported without silently accepting malformed holdings.
- Portfolio reporting includes total market value, cost basis, net P&L after EGX round-trip fees, Shariah-status breakdown, and sector allocation.
- A concentration warning is shown when a single stock or sector exceeds 30% of total portfolio value. Any holding with a matching geopolitical HIGH RISK alert also receives a prominent warning.
- Portfolio business calculations and concentration rules live in `src/portfolio/manager.py`; file parsing/export lives in the Excel adapter.

### 3.7 REST API

The FastAPI adapter exposes health and starter-stock metadata, market scan, position advice, date-sliced backtesting, and portfolio read/add/close/import/export operations. Routes validate requests and serialize responses but delegate business rules and calculations to the strategy, pipeline, backtesting, advisor, portfolio, and repository services.

The API includes:

- `GET /health` and `GET /stocks`.
- `GET /scan` for a current watchlist scan.
- `POST /advise` and `POST /backtest`; backtests use the exact inclusive `start` and `end` candle slice requested.
- `GET /portfolio`, `POST /portfolio`, `PATCH /portfolio/{trade_id}/close`, `POST /portfolio/import`, and `GET /portfolio/export`.

### 3.8 Bilingual Web Dashboards

The Next.js App Router frontend and Streamlit MVP dashboard shall support Arabic (`AR`) and English (`EN`) and switch between Investor and Pro Analyst modes. Both are API clients; domain calculations remain in the backend.

- The Next.js frontend uses TypeScript, Tailwind CSS, and TradingView Lightweight Charts. Its Investor and Pro Analyst views call the FastAPI endpoints for advice, portfolio operations, nearest chart levels, and date-sliced backtests.
- The Streamlit dashboard remains available as the MVP client and follows the same API/core ownership boundary.
- Investor Mode presents the “I hold a stock, what should I do?” advisor flow, all eight watchlist badges, red geopolitical warnings, and a concise portfolio summary.
- Pro Analyst Mode provides interactive Plotly candlestick and volume charts, range slider and `1M`/`3M`/`6M`/`1Y`/`3Y` range controls, and visible swing support/resistance levels.
- A date-range slicer reruns a backtest on the exact selected candle slice and displays Win Rate, Net Return, Maximum Drawdown, Sharpe Ratio, Profit Factor, trade history, and CSV export.
- Portfolio management supports `.xlsx` and `.csv` import, add/close operations, sector and Shariah allocation charts, concentration/geopolitical warnings, and updated portfolio exports.
- Arabic language mode localizes interface text and labels; canonical tickers and Shariah enum values remain unchanged.

### 3.9 Telegram Bot

The Telegram adapter shall support `/start`, `/scan`, `/status`, and `/check <ticker> <entry_price>`. It formats scan and advisor results in Arabic or English without duplicating business calculations. A daily post-close summary links to the dashboard using `WEB_DASHBOARD_URL`. Bot tokens are read from the environment, and bot service startup is optional.

## 4. Non-Functional Requirements

### 4.0 Technology stack

The MVP shall use:

- Python 3.12.
- FastAPI for the REST API.
- Next.js App Router, TypeScript, and Tailwind CSS for the browser frontend.
- TradingView Lightweight Charts for the Next.js candlestick and volume chart.
- pandas and pandas-ta for analytics and price-action indicators.
- Plotly for interactive financial charts and portfolio allocation charts.
- openpyxl for `.xlsx` portfolio import/export.
- python-telegram-bot for Telegram notifications and bot commands.
- httpx for asynchronous API clients and integration testing.
- PostgreSQL for application persistence, accessed only through a Repository port; SQLite in-memory is supported for isolated tests.
- Streamlit for the MVP web dashboard.
- pytest for unit and integration tests.
- Docker with a `Dockerfile` and `docker-compose.yml` for one-command local deployment.

Kubernetes and managed container orchestration are out of scope for the MVP.

### 4.1 Hexagonal Architecture (Ports and Adapters)

Business rules live inside the application core. External systems connect through ports.

Application module ownership:

| Path | Responsibility |
| --- | --- |
| `src/domain` | Entities, value objects, EGX rules, price-action facts, P&L netting |
| `src/portfolio` | Pure portfolio valuation, allocation, Shariah breakdown, and concentration calculations |
| `src/strategies` | Strategy definitions and signal generation on domain facts |
| `src/pipeline` | Orchestration, including the Risk Manager gate |
| `src/agents` | Technical, Shariah, and geopolitical/macro agents |
| `src/adapters/data` | Market data, calendars, news, and Excel portfolio file parsing/export |
| `src/adapters/persistence` | Repository implementations for PostgreSQL and SQLite |
| `src/adapters/notifications` | Telegram and other notification delivery |
| `src/api` | FastAPI routes and application composition |
| `src/ui` | Bilingual Streamlit presentation and interactive chart controls |

Domain and strategy code must not import Telegram, HTTP clients, or vendor SDKs. Adapters implement ports such as `IMarketDataProvider`. Replacing yfinance with a paid EGX feed must not require edits to strategy or price-action logic.

### 4.2 API, web access, and deployment

- The REST API shall return HTTP response status within 500 ms at the 95th percentile for non-feed-network operations in the MVP test environment.
- Feed and external-news requests may take longer, but the API shall return a bounded response or a documented async/pending state rather than waiting indefinitely.
- FastAPI endpoints shall have CORS restricted to configured dashboard origins; credentials and wild-card CORS origins shall not be combined.
- The MVP shall apply basic rate limiting to public API routes and shall return HTTP 429 when a client exceeds the configured limit.
- Authentication/authorization for the initial local deployment may remain configurable, but secret-bearing endpoints shall not be exposed without a configured authentication mechanism.
- Docker portability is mandatory: the repository shall provide a `Dockerfile` and `docker-compose.yml` that start PostgreSQL, the API, and Streamlit dashboard with one command. The Telegram bot is an optional Compose profile and requires `TELEGRAM_BOT_TOKEN`. Kubernetes manifests and Kubernetes-only dependencies are out of scope.

### 4.3 Testability

Domain modules, strategies, the rules engine, and the risk gate shall be unit-testable with `pytest` using in-memory fixtures. Tests must not require a live feed, a broker, or a Telegram token.

### 4.4 Logging

The platform shall log operational events (data normalization, calendar skips, hard vetoes, geopolitics confidence penalties, paper-trade marks, alert decisions) through a single logging approach. Secrets, tokens, and proprietary strategy weights must never appear in logs.

### 4.5 Privacy of proprietary weights

Strategy architecture may be prepared for a public-ready repository. Numeric proprietary weights belong under `config/private_alpha/` and are gitignored. Application code must load them from configuration, not embed them in source.

## 5. Out of Scope (MVP)

- Automated live order routing or custody of client assets
- Retail broker API integration
- Sub-hourly decisioning that depends on a real-time tick feed (the MVP decides on confirmed 1H and 1D candles)
- Treating `ABUK.CA`, `CRST.CA`, or `BIOC.CA` as `EGX33_VERIFIED`
- Using the Shariah badge to block, skip, or thin the technical, geopolitical, or backtesting pipeline
- Hiding or hard-vetoing a technical BUY because the geopolitics agent flagged HIGH RISK
