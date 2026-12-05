# Borsagy — Software Architecture

**Document:** `docs/04_architecture.md`  
**Status:** Revised 2026-12-04
**Companions:** `docs/01_requirements.md`, `docs/02_ambiguities.md`, `docs/03_diagrams.md`

This document defines the source layout, SOLID boundaries, core patterns, public/private split, and implementation contracts.

## 1. Source layout

```text
src/
  domain/                      # entities, value objects, EGX rules, P&L facts
  auth/                         # password/JWT service and active-session enforcement
  core/                        # in-process EventBus and core-only composition types
  strategies/                  # sample ISignalStrategy classes (public)
  pipeline/                    # IPipelineStage chain
  portfolio/                   # pure portfolio calculations and concentration rules
  agents/                      # technical, Shariah tagger, geopolitics
  adapters/
    data/                      # market/news providers and Excel portfolio adapter
    persistence/               # SQLAlchemy repository adapters
    notifications/             # Telegram bot and notification subscribers
  api/                         # FastAPI REST API
  ui/                          # bilingual Streamlit dashboard
tests/                         # pytest; no network and no tokens required
config/
  private_alpha/               # proprietary weights (gitignored, not in src/)
```

| Path | Responsibility |
| --- | --- |
| `src/domain/` | Candles, swings, ranges, settlement class, fee-netted P&L, badge enum, confidence, decisions |
| `src/auth/` | Password hashing, JWT issue/validation, and active-session enforcement through user repository ports |
| `src/core/` | In-process `EventBus` and core-only shared types. No HTTP, vendor, database, UI, or notification imports |
| `src/strategies/` | Pluggable price-action strategies. Sample strategies live here and stay free of secret weights |
| `src/pipeline/` | Chain of Responsibility: data sanity, market rules, Shariah tag, geopolitics multiplier, fees and net P&L |
| `src/portfolio/` | Pure portfolio valuation, fee-netted P&L, Shariah/sector allocation, and concentration warnings |
| `src/agents/` | Technical readout, Shariah tagger, geopolitical and macro scoring |
| `src/adapters/data/` | `YFinanceAdapter`, `MacroNewsAdapter`, Excel import/export, EGX disclosures, and the EGX calendar |
| `src/adapters/persistence/` | SQLAlchemy implementation of candle, signal, paper-trade, user, and starred-stock repository ports |
| `src/adapters/notifications/` | Telegram bot and notification subscribers. Format and deliver. No business rules |
| `src/api/` | FastAPI REST endpoints and API composition |
| `src/ui/` | Bilingual Streamlit dashboard; presentation and input only |
| `tests/` | Unit tests for domain, strategies, pipeline stages, and in-memory adapters |

`EventBus` is an in-process pub/sub component inside `src/core/` for MVP code, with zero external imports. Telegram, the web dashboard, and the paper-trading store implement `IEventSubscriber` in `src/adapters/`. The bus does not import those SDKs.

## 1.1 Technology stack and deployment

The MVP stack is Python 3.12, FastAPI for REST, PyJWT and bcrypt for bearer-token authentication, pandas/pandas-ta for analytics, Plotly for charts, openpyxl for `.xlsx` files, httpx for HTTP clients/tests, PostgreSQL behind Repository ports, SQLite in-memory for isolated tests, Streamlit for the bilingual web dashboard, python-telegram-bot for Telegram notifications, and pytest for tests.

PostgreSQL is the application persistence engine and is accessed only through Repository ports. SQLite in-memory supports fast persistence tests using the same SQLAlchemy adapter. Domain and strategy code must not import either database implementation.

Telegram notifications shall include or provide a link back to the relevant Streamlit web-dashboard view.

Docker portability is mandatory: the repository shall include a `Dockerfile` and `docker-compose.yml` that start the API and Streamlit dashboard for one-command local deployment. Kubernetes manifests and managed orchestration are deferred and out of scope for the MVP.

API targets: non-feed-network operations should meet a 95th-percentile response time of 500 ms in the MVP test environment. External feed calls require bounded timeouts and a bounded response or async/pending state. Basic CORS restrictions and route rate limiting are required.

### 1.2 Portfolio, API, UI, and bot composition

Portfolio calculations live in `src/portfolio/manager.py` and use domain models and repository ports only. A single-stock or sector allocation above 30% of portfolio value is a concentration warning; a matching HIGH RISK geopolitical alert is surfaced without hard-vetoing the holding. The Excel adapter owns English/Arabic header mapping and `.xlsx`/`.csv` parsing/export, and persists holdings only through `IPaperTradeRepository`.

The FastAPI application is the composition root. Route handlers validate and serialize data, then delegate to the strategy/pipeline, advisor, backtester, portfolio manager, Excel adapter, or repositories. `GET /scan`, `POST /advise`, and `POST /backtest` must not duplicate domain calculations. Backtest dates define an inclusive exact candle slice. User passwords are bcrypt-hashed, JWT signing uses the `JWT_SECRET_KEY` environment value, and each user has only one active session identifier. User and starred-stock persistence remains behind repository ports; account-owned paper trades are scoped by `user_id`, while `NULL` remains the legacy anonymous account. Scan, index-summary, and chart JSON responses use a bounded thread-safe 180-second TTL cache with explicit refresh bypass. CORS origins, rate limits, database URL, bot token, and dashboard URL are environment configuration; route throttling must return 429.

The Streamlit UI supports `AR`/`EN` language selection and Investor/Pro Analyst modes. Investor Mode keeps the decision surface concise. Pro Analyst Mode uses Plotly candlestick and volume charts with date slicing, standard zoom ranges, and swing support/resistance annotations; every selected date range is the exact input range to the backtester. The UI calls application services/API and does not implement portfolio or market-rule calculations.

The Telegram bot is an optional output adapter. `/start`, `/scan`, `/status`, and `/check <ticker> <entry_price>` delegate to the same application services as the API/UI. Messages may be rendered in Arabic or English, but the adapter does not calculate signals, position advice, or portfolio metrics. Daily summaries include `WEB_DASHBOARD_URL`. The token is read from the environment and never logged.

Docker Compose starts PostgreSQL, API, and dashboard; Telegram is isolated behind an optional `telegram` profile and requires a configured `TELEGRAM_BOT_TOKEN`. One `python:3.12-slim` image uses runtime dependencies only. Kubernetes remains out of scope.

## 2. SOLID

### 2.1 Single Responsibility (SRP)

Each module owns one reason to change.

| Module | Owns | Does not own |
| --- | --- | --- |
| Candle math in `src/domain/` | Swings, ranges, wicks, higher-close structure | Piastre scaling, Telegram text |
| Data sanity stage | Verify final normalized EGP bounds and candle integrity, then accept or hard-veto | 100× piastre scaling and strategy signals |
| Market rules stage | 10% halt and near-zero-liquidity hard vetoes; 20% limit proximity context; attach `T+0` or `T+2` | Shariah tagging, geopolitical scoring |
| Shariah badge stage | Write `EGX33_VERIFIED` or `NON_EGX33_UNVERIFIED` | Confidence, size, veto |
| Geopolitics risk stage | Confidence penalty, reduced size suggestion, red warning flag | Hiding or vetoing the BUY |
| Fees stage | Brokerage plus EGX/MCDR net P&L | Signal direction |
| Notification adapters | Render the payload, including the red banner | Deciding the payload |

### 2.2 Open/Closed (OCP)

The strategy engine and the pipeline runner are closed to modification. New price-action rules are new `ISignalStrategy` classes registered with the engine. New compliance steps are new `IPipelineStage` classes inserted in the chain. Existing strategy classes and existing stages stay unchanged when a new one is added.

### 2.3 Liskov Substitution (LSP)

Any `IMarketDataProvider` can replace any other. `YFinanceAdapter` and a future paid EGX feed both return normalized EGP candles for the same call. Callers in `domain/`, `strategies/`, `pipeline/`, and `agents/` do not branch on the concrete class. The same rule applies to `INewsProvider`, `ISignalStrategy`, `IPipelineStage`, and `IEventSubscriber`: a substitute honors the contract, including “Shariah only tags” and “HIGH RISK does not hard-veto.”

### 2.4 Interface Segregation (ISP)

Callers depend on small ports, not on a single “platform” interface.

| Port | Callers need |
| --- | --- |
| `IMarketDataProvider` | Confirmed candles |
| `INewsProvider` | Macro and geopolitical items |
| `IUserRepository` | User lookup, registration persistence, and active-session replacement |
| `IStarredRepository` | Per-user starred ticker persistence |
| `ISignalStrategy` | One `evaluate` on a market context |
| `IPipelineStage` | One `process` on a decision context |
| `IEventSubscriber` | One `handle` for an already-built event |

A strategy does not gain news methods. A Telegram subscriber does not gain candle methods.

### 2.5 Dependency Inversion (DIP)

`src/domain/` and `src/pipeline/` depend on abstract ports and domain types. They do not import `yfinance`, `python-telegram-bot`, HTTP clients, or UI frameworks. Concrete adapters in `src/adapters/` implement the ports and are wired at the composition root. Tests substitute in-memory fakes that implement the same ports.

Allowed direction:

```text
adapters  -->  pipeline / agents / strategies  -->  domain
tests     -->  any of the above, through ports and fakes
```

## 3. Design patterns and ports

Types named below (`Candle`, `NewsItem`, `Signal`, `DecisionContext`, `DomainEvent`) are domain types. Fields are defined when the domain is implemented.

Badge values on `DecisionContext` are `EGX33_VERIFIED` and `NON_EGX33_UNVERIFIED`.

### 3.1 Adapter — `IMarketDataProvider` and `INewsProvider`

```python
class IMarketDataProvider(ABC):
    """Confirmed candles only. Implementations normalize scale and timezone."""

    @abstractmethod
    def get_candles(
        self,
        ticker: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> Sequence[Candle]:
        """Return normalized EGP candles for one ticker and timeframe."""

class INewsProvider(ABC):
    """Macro and geopolitical items. Implementations hide source HTTP and parsers."""

    @abstractmethod
    def fetch(
        self,
        topics: Sequence[str],
        as_of: datetime,
    ) -> Sequence[GeopoliticalAlert]:
        """Return deduplicated ticker-specific risk alerts as of a timestamp."""
```

`YFinanceAdapter` is one `IMarketDataProvider`. `PaidEgxFeedAdapter` is the future substitute. `MacroNewsAdapter` is the MVP `INewsProvider`.

The normalization boundary is deliberately split. `YFinanceAdapter` owns the 100× piastre-to-EGP conversion during ingestion and records that normalization before persistence. The core receives EGP candles. `DataSanityStage` never rescales; it validates only the final normalized EGP candle fields and configured final price bounds. A failed final EGP sanity check is a hard veto.

### 3.2 Strategy — `ISignalStrategy`

Swing high/low, retest, and higher-close plus volume and upper-wick checks are separate classes. The engine holds a sequence of strategies and does not branch on class names.

```python
class ISignalStrategy(ABC):
    """One pluggable price-action strategy. No I/O."""

    @abstractmethod
    def evaluate(self, context: MarketContext) -> Signal:
        """Read domain facts and return a signal. Do not notify or persist."""
```

### 3.3 Chain of Responsibility — `IPipelineStage`

Order:

1. Data Sanity Check. Failed sanity is a hard veto.
2. `MarketRulesStage`.
   - It explicitly owns: (a) 10% trading-halt and near-zero-liquidity hard vetoes, (b) 20% daily price-limit proximity as non-veto context, and (c) attaching the `T+0` versus `T+2` settlement classification tag to the decision.
3. Shariah Badge Tagger. Writes the badge and always continues.
4. Geopolitics Risk Multiplier. On HIGH RISK, applies a confidence penalty, a reduced position-size suggestion, and a red warning flag, then continues. It does not hard-veto.
5. EGX Fees and Net P&L Calculator. Writes net P&L and continues.

A hard veto stops later stages and suppresses the actionable alert. The reason is kept on the context.

```python
class IPipelineStage(ABC):
    """One step in the risk and compliance chain."""

    @abstractmethod
    def process(self, context: DecisionContext) -> DecisionContext:
        """Return context with this stage applied."""
```

### 3.4 Observer — `EventBus` and `IEventSubscriber`

The pipeline publishes one domain event. Telegram, the web dashboard, and the paper-trading log subscribe. The red warning banner is already on the event. Subscribers render it. They do not recompute the penalty.

```python
class IEventSubscriber(ABC):
    """Output adapter. Renders or stores an event. Does not decide it."""

    @abstractmethod
    def handle(self, event: DomainEvent) -> None:
        """Accept one decision, including badge, confidence, size, and warning."""

class EventBus:
    """In-process pub/sub. No Telegram, HTTP, or database imports."""

    def subscribe(self, subscriber: IEventSubscriber) -> None:
        """Register a subscriber."""

    def publish(self, event: DomainEvent) -> None:
        """Deliver the event to every subscriber."""
```

## 4. Public versus private boundary

| Location | What belongs there | Git |
| --- | --- | --- |
| `src/strategies/` | Sample strategy classes and `ISignalStrategy` usage | Public-ready source |
| `config/private_alpha/` | Proprietary weights and private numeric configs, including any private confidence-penalty coefficients | Gitignored |

Strategies and the geopolitics stage read weights through configuration loaded at the edge. They do not embed proprietary numbers in source, tests, docs, or logs. Sample strategies must still run when `config/private_alpha/` is absent, using documented non-secret defaults.

## 5. Watchlist and decision rules

The starter universe is eight tickers: `TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, `EFIH.CA`, `ABUK.CA`, `CRST.CA`, and `BIOC.CA` (GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals).

`ABUK.CA`, `CRST.CA`, and `BIOC.CA` are `NON_EGX33_UNVERIFIED`. The pipeline schedules them with the same stages, the same strategies, and the same backtest path as the `EGX33_VERIFIED` names. Subscribers display the badge and do not drop the event because of it.

A BUY plus geopolitical HIGH RISK is published with a lower confidence score, a reduced position-size suggestion, and a red warning banner. Hard veto remains limited to a failed data sanity check, a trading halt, or near-zero liquidity.
