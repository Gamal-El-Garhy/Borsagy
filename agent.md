# Borsagy — Agent Coding Rules

These rules bind every coding agent working in this repository. Read these before changing behavior:

- `docs/01_requirements.md`
- `docs/02_ambiguities.md`
- `docs/03_diagrams.md`
- `docs/04_architecture.md`

## Architecture

Follow Hexagonal Architecture (Ports and Adapters) as drawn in `docs/03_diagrams.md` and specified in `docs/04_architecture.md`.

## Finalized tech stack and deployment

- Python 3.12.
- FastAPI REST API.
- PyJWT and bcrypt for bearer-token authentication and password hashing.
- pandas and pandas-ta for analytics; Plotly for charts.
- openpyxl for Excel portfolio files and httpx for API clients/tests.
- PostgreSQL application persistence behind Repository ports; SQLite in-memory for isolated tests.
- Next.js App Router, TypeScript, Tailwind CSS, and TradingView Lightweight Charts frontend.
- Streamlit MVP web dashboard.
- python-telegram-bot bot/notifications linking back to the web dashboard.
- pytest unit/integration tests.
- Docker portability is mandatory through a `Dockerfile` and `docker-compose.yml` for one-command deployment. Kubernetes is out of scope for MVP.

Source, once application code exists, lives only in these trees:

| Path | Allowed contents |
| --- | --- |
| `src/domain/` | EGX rules, price-action facts, P&L, entities, value objects. Zero third-party libraries |
| `src/auth/` | Authentication service using domain repository ports |
| `src/portfolio/` | Pure portfolio valuation, fee-netted P&L, allocations, Shariah breakdown, concentration alerts |
| `src/strategies/` | Sample `ISignalStrategy` classes on domain facts. No proprietary weights |
| `src/pipeline/` | `IPipelineStage` chain: sanity veto, `MarketRulesStage`, Shariah tag, geopolitics penalty, fees |
| `src/agents/` | Technical agent, non-blocking Shariah tagger, geopolitical/macro agent |
| `src/adapters/data/` | Market/news providers, Excel portfolio file parsing/export, calendar, disclosures |
| `src/adapters/persistence/` | SQLAlchemy implementations of Repository ports |
| `src/adapters/notifications/` | Telegram bot and notification subscribers |
| `src/api/` | Thin FastAPI routes and application composition |
| `src/ui/` | Bilingual Streamlit presentation; API client only, no business calculations |
| `frontend/` | Next.js browser frontend; API client only, no business calculations |
| `tests/` | `pytest` with in-memory fakes |

Ports and interfaces to use, and not to bypass:

| Name | Pattern | Role |
| --- | --- | --- |
| `IMarketDataProvider` | Adapter | Confirmed candles in normalized EGP |
| `INewsProvider` | Adapter | Macro and geopolitical news |
| `ISignalStrategy` | Strategy | One pluggable price-action class |
| `IPipelineStage` | Chain of Responsibility | One risk/compliance stage |
| `EventBus` | Observer | Publish a decision, including penalty and warning when set |
| `IEventSubscriber` | Observer | Telegram, web dashboard, paper-trading log |
| `IUserRepository` | Repository | User lookup and active-session persistence |
| `IStarredRepository` | Repository | Per-user starred ticker persistence |

`domain/` and `pipeline/` depend on abstract ports. They must not import `yfinance`, `python-telegram-bot`, or any other external library. Those clients stay inside `adapters/`.

## SOLID

- **SRP.** Candle math, piastre normalization, Shariah tagging, the geopolitics penalty, fee netting, and Telegram formatting each live in their own module.
- **OCP.** Add a price-action strategy or a pipeline stage by adding a class. Do not modify the engine or existing stages to teach them the new type.
- **LSP.** Any `IMarketDataProvider` (`YFinanceAdapter` or a future paid EGX feed) is substitutable. The same holds for the other ports.
- **ISP.** Keep the ports small: `IMarketDataProvider`, `INewsProvider`, `ISignalStrategy`, `IPipelineStage`, `IEventSubscriber`.
- **DIP.** `domain/` and `pipeline/` depend on those ports, never on concrete vendor libraries.

## Starter watchlist

Eight tickers, all on the same technical, geopolitical, and backtesting path:

`TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, `EFIH.CA`, `ABUK.CA`, `CRST.CA`, `BIOC.CA` (GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals).

`TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA` are the EGX 33 subset. `BIOC.CA`, `ABUK.CA`, and `CRST.CA` are not.

## Shariah badge

The Shariah stage is a non-blocking tagger. Badge values are only `EGX33_VERIFIED` and `NON_EGX33_UNVERIFIED`. `TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA` start as `EGX33_VERIFIED`. `ABUK.CA`, `CRST.CA`, and `BIOC.CA` start as `NON_EGX33_UNVERIFIED` and still run the full pipeline at the same efficiency. A missing list lookup is `NON_EGX33_UNVERIFIED`. A blank badge on a surfaced signal, paper trade, or backtest is a defect.

## Geopolitics warning

When the technical agent signals BUY and the geopolitics agent flags HIGH RISK, pass the BUY through with a confidence score penalty, a reduced position-size suggestion, and an explicit red warning banner. The operator decides. Do not hide or hard-veto that signal for HIGH RISK.

Hard veto is reserved for a trading halt, a failed data sanity check, or near-zero liquidity.

## Hard rules

1. Never put business logic inside Telegram or UI adapters. Those adapters format and deliver messages the core already decided. Price scale checks, session calendars, halt and limit rules, fee netting, Shariah status, and the risk-gate decision stay in the core.
2. Never hardcode secrets, API tokens, broker credentials, or chat bot tokens. Read them from the environment. Do not log them. Do not commit `.env`.
3. Keep proprietary strategy weights in `config/private_alpha/`. That path is gitignored. Do not paste weights into source, tests, docs, or commit messages.
4. Depend on `IMarketDataProvider` for market data. Do not call yfinance (or a future vendor) from domain or strategy code.
5. Honor the resolutions in `docs/02_ambiguities.md`: normalize piastre scaling before storage, decide on confirmed 1H/1D candles in the MVP, use the Sun–Thu EGX calendar including Egyptian holidays, pass a technical BUY through under HIGH RISK with a confidence penalty, a reduced size suggestion, and a red warning banner, hard-veto only a halt, a failed sanity check, or near-zero liquidity, and always show `EGX33_VERIFIED` or `NON_EGX33_UNVERIFIED`. `ABUK.CA`, `CRST.CA`, and `BIOC.CA` stay on the full pipeline.
6. New domain behavior ships with `pytest` coverage that does not need a network or a token.
7. Do not add live order routing. The product is non-custodial decision support, backtesting, and paper trading.

## Market rules ownership

`MarketRulesStage` owns the EGX market-mechanics checks that affect tradability and settlement context:

- A 10% trading halt and near-zero liquidity are hard vetoes.
- Proximity to the 20% daily price limit is attached as non-veto context.
- The decision receives an explicit `T+0` or `T+2` settlement classification tag.

`YFinanceAdapter` owns 100× piastre-to-EGP normalization during ingestion. `DataSanityStage` strictly verifies final EGP bounds and candle integrity after normalization; it does not re-scale prices.

## Canonical Naming & Signature Contract

Future milestones MUST read `src/domain/ports.py` and this section before generating code.

- Use these exact parameter names and types:
  - `ticker: str`
  - `timeframe: str`
  - `start: datetime`
  - `end: datetime`
  - `topics: Sequence[str]`
  - `as_of: datetime`
  - `context: Any` only in the existing `ISignalStrategy` and `IPipelineStage` placeholders until their domain context types are specified.
- `IMarketDataProvider.get_candles(ticker, timeframe, start, end) -> Sequence[Candle]` is the canonical market-data signature.
- `INewsProvider.fetch(topics, as_of) -> Sequence[GeopoliticalAlert]` is the canonical news signature.
- `ISignalStrategy.evaluate(context) -> TechnicalSignal` and `IPipelineStage.process(context) -> Any` are the canonical strategy/pipeline signatures.
- `IEventSubscriber.handle(event) -> None` is the canonical observer signature.
- `ILLMProvider.generate(prompt: str, **kwargs: Any) -> str` is the canonical future LLM signature.
- `Candle` fields and types are exactly `ticker: str`, `timestamp: datetime`, `timeframe: str`, `open: float`, `high: float`, `low: float`, `close: float`, and `volume: float`.
- `StockMeta` fields are exactly `ticker: str`, `sector: str`, `shariah_status: ShariahStatus`, and optional `reference_bounds: Optional[tuple[float, float]]`.
- `TechnicalSignal` fields are exactly `ticker: str`, `direction: SignalDirection`, `confidence: float`, and `rationale: str`.
- `GeopoliticalAlert` fields are exactly `ticker: str`, `high_risk: bool`, and `rationale: str`.
- `FinalDecision` fields are exactly `ticker: str`, `direction: SignalDirection`, `confidence: float`, `position_size_multiplier: float`, `shariah_status: ShariahStatus`, `settlement_type: SettlementType`, `warning_banners: list[str]`, `veto_reason: Optional[str]`, `warning: bool`, and `settlement_tag: Optional[str]`.
- Exact enum names:
  - `ShariahStatus`: `EGX33_VERIFIED`, `NON_EGX33_UNVERIFIED`
  - `SettlementType`: `T0`, `T2`
  - `SignalDirection`: `BUY`, `SELL`, `HOLD`
- Domain modules under `src/domain/` use only pure Python stdlib types and dataclasses/enums; no third-party library imports.
- Adapters may import vendor and analytics libraries, but must return the canonical domain types and preserve these parameter names and method contracts.
- Do not rename existing canonical classes, enum members, fields, or method parameters in future milestones.
- `TradingViewAdapter` implements `IMarketDataProvider` and strips the `.CA` suffix before querying `TA_Handler(symbol=..., screener="egypt", exchange="EGX", interval=...)`. Its unavailable/error path returns `[]` and never raises from missing indicator data.
- `CompositeMarketDataProvider` implements `IMarketDataProvider`, tries its primary provider first, logs a warning, and calls its fallback provider when the primary raises or returns `[]`.
- `CompositeMarketDataProvider(primary_provider, fallback_provider)` preserves the canonical `get_candles(ticker, timeframe, start, end)` signature for both providers.
- Every adapter returns timezone-aware `Candle.timestamp` values normalized to `Africa/Cairo`.
- `YFinanceAdapter` and `TradingViewAdapter` use per-ticker EGP reference bounds from `StockMeta.reference_bounds`; normalization of 100x piastre values is private to the ingestion adapters. `YFinanceAdapter` bases bounds and global scale checks on the latest five closes, then checks individual candles for sudden 100x anomalies so historical multi-year rallies remain intact.
- Unsupported timeframe values raise `ValueError`; invalid, NaN, or infinite rows are skipped with warning logs. `TradingViewAdapter` also logs unavailable timestamps and out-of-range candles.
- Persistence signatures are `ICandleRepository.upsert_candle(candle: Candle) -> None`, `get_candles(ticker, timeframe, start, end) -> Sequence[Candle]`, `ISignalRepository.save_signal(signal: FinalDecision) -> int`, `IPaperTradeRepository.save_paper_trade(trade: PaperTrade) -> int`, and `get_paper_trades(ticker: str | None = None) -> Sequence[PaperTrade]`.
- `BacktestEngine.run(candles: Sequence[Candle]) -> BacktestReport` evaluates only each prefix through the current bar and enters a BUY at the next bar's open. It applies the 0.175% per-leg fee, compounds trade returns into total net return and drawdown, and annualizes Sharpe from the actual trading span using the optional annual `risk_free_rate`.
- `PositionAdvisor.advise(ticker, entry_price, candles, stock_meta, geopolitical_alert=None) -> PositionAdvice` returns non-custodial guidance with gross/net P&L, support/resistance, the Shariah and settlement tags, and any geopolitical warning. Supports must be below current price; when none exists, the suggested stop uses the configurable `trailing_stop_pct` (default 5%).
- `MacroNewsAdapter.fetch(topics: Sequence[str], as_of: datetime) -> Sequence[GeopoliticalAlert]` is the canonical news-port method. It returns deduplicated, ticker/sector-relevant alerts directly and retries transient network/HTTP failures up to the configured retry count.
- `SqlAlchemyRepository` is the PostgreSQL/SQLite persistence adapter. It owns the four linked tables (`stocks`, `candles`, `signal_logs`, `paper_trades`) and idempotently refreshes all starter-stock metadata; tests use `sqlite:///:memory:`.
- `PortfolioManager.summarize(holdings: Sequence[PaperTrade], current_prices: Mapping[str, float], geopolitical_alerts: Sequence[GeopoliticalAlert] = ()) -> PortfolioSummary` calculates current value, cost basis, fee-net P&L, sector/Shariah value percentages, and >30% stock/sector or matching HIGH RISK warnings. `close_trade(trade: PaperTrade, exit_price: float) -> PaperTrade` applies round-trip fees and marks the trade closed.
- `ExcelPortfolioAdapter.parse_file(file_name: str, content: bytes, opened_at: datetime | None = None) -> list[PaperTrade]` validates and maps English/Arabic input headers; `import_file` has the same arguments and persists via `IPaperTradeRepository`. `export_file(holdings: Sequence[PaperTrade], file_format: str) -> tuple[bytes, str, str]` returns content, media type, and filename.
- `MacroNewsAdapter.fetch(topics: Sequence[str], as_of: datetime) -> Sequence[GeopoliticalAlert]` returns deduplicated ticker/sector-relevant alerts and retries transient feed failures.
- `src/api/main.py` is the composition root. Route handlers use Pydantic schemas and delegate signal, pipeline, advisor, backtest, portfolio, and persistence behavior. `/backtest` passes the requested inclusive date slice to `IMarketDataProvider`.
- The REST contract includes `GET /health`, `/stocks`, `/scan`, `/chart-data`, `/portfolio`, `GET /portfolio/export`, `POST /advise`, `/backtest`, `/portfolio`, `/portfolio/import`, and `PATCH /portfolio/{trade_id}/close`. CORS origins and basic rate limits are environment-configured.
- The Streamlit UI exposes `AR`/`EN` and Investor/Pro Analyst selectors. Its Pro Analyst date slicer passes the selected start/end timestamps to `/backtest`; chart and portfolio calculations remain in API/core services.
- The Next.js App Router frontend in `frontend/` uses `NEXT_PUBLIC_API_URL` for FastAPI requests, supports Arabic RTL and English LTR, and keeps portfolio/chart/backtest calculations in the API/core services.
- `TelegramBotAdapter` formats bilingual `/start`, `/scan`, `/status`, and `/check` replies through the API. `WEB_DASHBOARD_URL` and `TELEGRAM_BOT_TOKEN` are environment values; never log or hardcode the token.
- `TelegramBotAdapter.format_check(advice: Mapping[str, Any], language: str = "EN") -> str`, `format_scan(results: Sequence[Mapping[str, Any]], language: str = "EN") -> str`, and `format_daily_summary(summary: Mapping[str, Any], language: str = "EN") -> str` format API responses only; they do not recalculate decisions or portfolio metrics.
- `Dockerfile` uses `python:3.12-slim` and runtime `requirements.txt`; Compose runs PostgreSQL, API, and dashboard, with Telegram isolated behind its optional profile.

## Mandatory Quality Gates

Every future milestone MUST pass all of these checks before completion:

- `.venv/bin/ruff check src tests`
- `.venv/bin/mypy src`
- `.venv/bin/pytest -v`

Runtime dependencies remain in `requirements.txt`. Development-only tools such as `ruff` and `mypy` belong in `requirements-dev.txt`. Future milestone completion is not valid unless the three gates pass cleanly.

## Documentation duty

After every completed task, update the Development History table at the bottom of this file. Add one row: the next entry number, the date, and a short record of what was completed. Do not rewrite earlier rows except to fix a factual error.

## Development History

| # | Date | Entry |
| --- | --- | --- |
| 1 | 2026-12-04 | Initialized the Git repository and `.gitignore` (`.venv/`, `__pycache__/`, `.env`, `*.log`, `config/private_alpha/`). Added the SRS (`docs/01_requirements.md`), EGX ambiguity resolutions (`docs/02_ambiguities.md`), and these coding rules. No application code. |
| 2 | 2026-12-04 | Added `BIOC.CA` as the 8th starter ticker and made the Shariah badge informational and non-blocking in `docs/01_requirements.md` and `docs/02_ambiguities.md`. Added `docs/03_diagrams.md` (hexagonal architecture, signal lifecycle, risk and compliance chain) and `docs/04_architecture.md` (source layout, four ports, dependency rule, public versus private weights). Updated these coding rules. No application code. |
| 3 | 2026-12-04 | Locked Shariah badges to `EGX33_VERIFIED` and `NON_EGX33_UNVERIFIED`, and locked geopolitics HIGH RISK to a pass-through with a confidence penalty, a reduced position-size suggestion, and a red warning banner. Hard veto is limited to a halt, a failed data sanity check, or near-zero liquidity. Revised `docs/03_diagrams.md` (added the ports class diagram) and `docs/04_architecture.md` (SOLID plus the four patterns). Updated these coding rules. No application code. |
| 4 | 2026-12-04 | Completed the architecture review fixes and locked the implementation baseline: moved `EventBus` into the core, made `YFinanceAdapter` and `MacroNewsAdapter` concrete input adapters, and replaced the halt/liquidity stage with `MarketRulesStage`. Locked Python 3.12, FastAPI, pandas/pandas-ta, SQLite behind a Repository port, Streamlit, python-telegram-bot, pytest, Docker Compose deployment, and API/CORS/rate-limit targets. Clarified that ingestion normalization belongs to `YFinanceAdapter` while `DataSanityStage` verifies final EGP bounds. No application code. |
| 5 | 2026-12-04 | Implemented Milestone 1 on Fedora with Python 3.12: created `.venv`, `.env.example`, `requirements.txt`, pure domain models and ports, in-process `EventBus`, the eight-ticker watchlist, and `YFinanceAdapter` 1d/1h candle mapping with 100x piastre-to-EGP normalization. Added mocked unit tests for domain models, Observer delivery, watchlist badges, and normal/piastre yfinance responses. Confirmed `tests/test_milestone1.py`: 4 passed. |
| 6 | 2026-12-04 | Fixed newer yfinance MultiIndex column handling in `YFinanceAdapter`, adding an explicit mocked MultiIndex regression test, and added the Canonical Naming & Signature Contract to these coding rules. Confirmed the full pytest suite: 5 passed. Live `1d` checks for `TMGH.CA` and `BIOC.CA` returned clean normalized EGP candle data. |
| 7 | 2026-12-04 | Added `tradingview-ta` fallback data support: implemented `TradingViewAdapter` for EGX snapshots and `CompositeMarketDataProvider` for primary/fallback provider selection. Added mocked pytest coverage for fallback on both empty and raised primary-provider responses. Confirmed 7 unit tests pass and live composite checks returned latest EGP closes for all 8 starter tickers, including TradingView fallback data for `CRST.CA`. |
| 8 | 2026-12-04 | Completed the Milestone 1 code audit fixes: added per-ticker EGP reference bounds, removed duplicate public yfinance normalization, hardened exact-ticker MultiIndex flattening and NaN/inf skipping, standardized Africa/Cairo timestamps, and added TradingView timeout, range, timeframe, normalization, and exception logging behavior. Expanded fallback and adapter unit coverage. Confirmed 15 pytest tests pass. |
| 9 | 2026-12-04 | Added automated code-quality tooling: configured Ruff and Mypy in `pyproject.toml`, added `requirements-dev.txt` for `ruff` and `mypy`, and made `ruff check`, `mypy`, and `pytest` mandatory future milestone gates. |
| 10 | 2026-12-04 | Fixed `TradingViewAdapter` naive `analysis.time` localization to treat naive datetimes as Africa/Cairo rather than UTC, preventing +2-hour future shifts. Added a naive-time/end-range regression test and confirmed Ruff, Mypy, and 16 pytest tests pass. Live CompositeMarketDataProvider checks returned valid EGP closes for all 8 starter tickers, including TradingView fallback for `CRST.CA` and Yahoo data for `BIOC.CA`. |
| 11 | 2026-12-04 | Implemented Milestone 2 price-action strategies and the EGX risk/compliance chain: SwingRetestStrategy, HigherCloseVolumeStrategy, StrategyEngine, DataSanityStage, MarketRulesStage, ShariahBadgeStage, GeopoliticsRiskStage, EGXFeesStage, and PipelineRunner. Added synthetic strategy/pipeline tests and a bounded TradingView 1d/1h execution-latency tolerance. Confirmed Ruff, Mypy, and all 24 pytest tests pass. |
| 12 | 2026-12-04 | Completed the Milestone 2 code audit fixes: corrected per-ticker `StockMeta.reference_bounds`, separated swing breakout/retest candles and compared retest volume against breakout volume, excluded the signal candle from higher-close volume baselines, set the EGX halt threshold to 10%, added upward/downward 20% limit proximity checks and T0/T2 settlement assignment, and split round-trip fees across entry and exit legs. Added expanded audit tests and confirmed Ruff, Mypy, and all 30 pytest tests pass. |
| 13 | 2026-12-04 | Implemented Milestone 3A: added pure-domain persistence/backtest/advice models and repository ports; SQLAlchemy PostgreSQL/SQLite four-table persistence with starter-stock seeding and candle upserts; a next-open, zero-lookahead backtester; a non-custodial position advisor; and a timeout-bounded RSS macro/geopolitics adapter. Updated PostgreSQL deployment documentation and added SQLite, backtest, advice, and mocked RSS tests. Ruff and Mypy passed; pytest: 35 passed. |
| 14 | 2026-12-04 | Fixed historical multi-year yfinance bounds handling by basing reference-bound and global piastre-scale checks on the latest five closes while preserving per-candle correction for sudden 100x scale anomalies. Added BIOC.CA three-year rally and individual-spike regressions. Ruff and Mypy passed; pytest: 37 passed. |
| 15 | 2026-12-04 | Fixed Milestone 3A audit issues: compounded backtest returns and drawdown consistently and annualized Sharpe using trading span and optional risk-free rate; restricted advisor support to levels below market and made trailing stops configurable; indexed signal/trade timestamps and made stock seeding update existing rows; changed macro news to deduplicated ticker-specific alerts with transient retries. Added audit regression tests. Ruff and Mypy passed; pytest: 46 passed. |
| 16 | 2026-12-04 | Completed Milestone 3B documentation and application adapters: added pure portfolio valuation/concentration logic, bilingual Excel/CSV import-export, FastAPI scan/advice/backtest/portfolio routes with CORS and rate limiting, bilingual dual-mode Plotly Streamlit UI, Telegram command/summary formatting, and PostgreSQL/API/dashboard/optional-bot Compose deployment. Added API, portfolio, Excel, and Telegram tests; Ruff, Mypy, and the complete pytest suite passed. |
| 17 | 2026-12-05 | Implemented Milestone 4 full EGX index catalogs and filtering, official EGX constituent fallback adapter, concurrent BatchScanner fault isolation, and the Telda-inspired bilingual RTL/mobile Streamlit overhaul with single-stock caching and 3-tab Investor Mode. Added index/parser/scanner tests and an EGX stress benchmark. Ruff, Mypy, and the complete pytest suite pass with zero regressions (54 tests). |
| 18 | 2026-12-05 | Completed dashboard and index edge cases: switched both modes to lazy segmented navigation, deferred export generation, added bilingual freshness and price-aware Market Pulse cards, dynamic TTL-cached EGX constituents with local catalog fallback and bilingual company names, per-position portfolio closing, and print reports. Kept scanner workers away from repository/session state and added focused regressions. Ruff and Mypy passed; pytest: 57 passed (one upstream Starlette/httpx deprecation warning). |
| 19 | 2026-12-05 | Hardened API rate limiting, CORS, error responses, and portfolio import/export; indexed candle timestamps and verified rollback-safe, short-lived repository sessions; updated daily-equity Sharpe, advisor support filtering, scanner timeouts, filtered macro topics, and nearest chart levels. Switched Docker to a non-root API image and required an explicit PostgreSQL password. Added regressions. Ruff and Mypy passed; pytest: 68 passed (one upstream Starlette/httpx deprecation warning). Compose config validated. |
| 20 | 2026-12-05 | Added a bilingual, RTL-aware Next.js App Router frontend with a responsive Investor/Pro Analyst dashboard, FastAPI-backed advisor and portfolio flows, and TradingView Lightweight Charts with nearest support/resistance levels. Added the frontend API origins to CORS and documented the frontend stack. Frontend ESLint and production build passed; backend pytest passed (68 tests, one upstream Starlette/httpx deprecation warning). |
| 21 | 2026-12-05 | Added bcrypt/JWT auth with database-checked single-active-session tokens, user-scoped portfolios, starred-stock repositories and endpoints, official EGX70 EWI lookup (`type=4`), a fail-closed EGX investor-flows adapter, four-index breadth, chart RSI/EGX30-relative series, and a bounded 180-second API response cache with refresh bypass. Added legacy database migration and milestone tests. Ruff and Mypy passed; pytest: 74 passed (one upstream Starlette/httpx deprecation warning). |
| 22 | 2026-12-05 | Hardened all portfolio endpoints with mandatory authentication and per-user position scoping; verified public-only TTL caching, corrected the official EGX70 constituent URL, and allowed valid partial investor-flow summaries. Added regressions for unauthenticated access, cross-user close attempts, partial flow parsing, and EGX70 deduplication. Ruff and Mypy passed; pytest: 77 passed (one upstream Starlette/httpx deprecation warning). |
| 23 | 2026-12-05 | Rebuilt the frontend into authenticated Watchlist, Portfolio, Charts & Indices, Backtester, and Excel Analyzer routes with a bilingual RTL shell, persistent dark/light theme, responsive desktop/mobile navigation, 60-second auto-refresh controls, and a same-origin API proxy with bearer-token invalidation handling. Added candlestick/volume, RSI-14, and EGX30-relative charts, allocation views, and documented local setup. Frontend lint/build passed; backend pytest: 77 passed (one upstream Starlette/httpx deprecation warning). |
| 24 | 2026-12-05 | Added a custom bilingual Borsagy SVG logo and favicon, redesigned Watchlist around a signal-first market-entry view with optional existing-position advice, and tightened logical RTL input padding, card spacing, and Arabic typography. Frontend lint and production build pass. |
| 25 | 2026-12-05 | Expanded authentication to two FIFO-managed device sessions, added a JSON active-session column with legacy `active_session_id` fallback/migration, and made logout invalidate only the current device. Updated API/frontend eviction messaging and added two-device, third-device, and migration regression coverage. Ruff, Mypy, all 77 pytest tests, frontend lint, and production build pass. |
| 26 | 2026-12-05 | Corrected BIOC, ATQA, and CRST bilingual names; made index breadth resilient to per-provider failures and bounded slow calls; added searchable stock autocomplete, Watchlist filter/copy fixes, updated Borsagy branding and dark emerald CTAs, and localized login errors inline. Ruff and Mypy passed; pytest: 79 passed (one upstream Starlette/httpx deprecation warning); frontend lint and production build passed. |
| 27 | 2026-12-05 | Added 15-minute signed password-reset tokens with SMTP delivery or local-development logging, credential/session revocation, reset endpoints, and inline bilingual forgot/reset forms. Watchlist index pills now clear search, and Pro Charts keeps the navigation shell visible with independent stock loading and retryable data errors. Added reset expiry/invalid-token and mocked SMTP tests. Ruff and Mypy passed; pytest: 81 passed (one upstream Starlette/httpx deprecation warning); frontend lint and production build passed. |
| 28 | 2026-12-05 | Scoped all cached market responses by validated user ID or `anon`, with regression coverage proving distinct authenticated users do not share TTL entries. Confirmed Compose requires `POSTGRES_PASSWORD` without a default. Ruff and Mypy passed; pytest: 82 passed (one upstream Starlette/httpx deprecation warning). |
| 29 | 2026-12-05 | Added GitHub Actions CI for Python 3.12 backend checks and Node.js 20 frontend lint/build on pushes and pull requests to `main`. Validated workflow YAML syntax and structure. |
