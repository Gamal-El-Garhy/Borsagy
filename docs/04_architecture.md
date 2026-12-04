# Borsagy — Software Architecture

**Document:** `docs/04_architecture.md`  
**Status:** Baseline, 2026-12-04  
**Companions:** `docs/01_requirements.md`, `docs/02_ambiguities.md`, `docs/03_diagrams.md`

This document freezes the source layout, the four ports, and the dependency rule. It specifies interfaces. It is not application code. Implementations arrive in a later phase.

## 1. Source layout

```text
src/
  domain/                      # entities, value objects, EGX rules, P&L facts
  strategies/                  # sample ISignalStrategy classes (public)
  pipeline/                    # IPipelineStage chain, Risk Manager gate
  agents/                      # technical, Shariah tagger, geopolitics
  adapters/
    data/                      # IMarketDataProvider, INewsProvider, calendar, disclosures
    notifications/             # Telegram, web dashboard subscribers
tests/                         # pytest; no network and no tokens required
config/
  private_alpha/               # proprietary weights (gitignored, not in src/)
```

| Path | Responsibility |
| --- | --- |
| `src/domain/` | Candles, swings, ranges, settlement class, fee-netted P&L, Shariah badge value, decisions |
| `src/strategies/` | Pluggable price-action strategies. Sample strategies live here and stay free of secret weights |
| `src/pipeline/` | Chain of Responsibility for sanity, liquidity and T+0/T+2, Shariah tag, geopolitical score, fees and net P&L |
| `src/agents/` | Multi-agent engine: technical readout, Shariah tagger, geopolitical and macro scoring |
| `src/adapters/data/` | yfinance, EGX disclosures, news, and the EGX calendar. Only this tree talks to those vendors |
| `src/adapters/notifications/` | Telegram bot and web dashboard. Format and deliver. No business rules |
| `tests/` | Unit tests for domain, strategies, pipeline stages, and in-memory adapters |

`EventBus` and the paper-trading subscriber sit on the output side. The bus is the pub/sub port. The paper-trading store is an `IEventSubscriber`, as are Telegram and the web dashboard. Subscriber implementations that touch I/O live under `src/adapters/`. The bus interface itself stays free of those SDKs so the pipeline can publish without importing them.

## 2. Design patterns and ports

Types named below (`Candle`, `NewsItem`, `Signal`, `DecisionContext`, `DomainEvent`) are domain types. Their fields are defined when the domain is implemented. Signatures here are the contract.

### 2.1 Adapter — `IMarketDataProvider` and `INewsProvider`

Input adapters translate vendor payloads into domain objects. Callers depend on the port.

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
    ) -> Sequence[NewsItem]:
        """Return news items relevant to the given topics as of a timestamp."""
```

The yfinance adapter is one `IMarketDataProvider`. A paid EGX feed is another. Neither is imported by `domain/`, `strategies/`, `pipeline/`, or `agents/`.

### 2.2 Strategy — `ISignalStrategy`

Each price-action rule (swing high/low, retest, higher-close plus volume and upper-wick check) is its own class. The engine holds a sequence of strategies and does not branch on class names.

```python
class ISignalStrategy(ABC):
    """One pluggable price-action strategy. No I/O."""

    @abstractmethod
    def evaluate(self, context: MarketContext) -> Signal:
        """Read domain facts and return a signal. Do not notify or persist."""
```

### 2.3 Chain of Responsibility — `IPipelineStage`

Stages run in order: Sanity Check, Liquidity and T+0/T+2 Check, Shariah Status Badge (non-blocking), Geopolitical Risk Score, EGX Fees and Net P&L Check. A stage returns the context, optionally downgraded or vetoed. The Shariah stage writes the badge and always leaves the decision continuable. It has no veto and no downgrade.

```python
class IPipelineStage(ABC):
    """One step in the risk and compliance chain."""

    @abstractmethod
    def process(self, context: DecisionContext) -> DecisionContext:
        """Return context with this stage applied. Shariah only tags."""
```

The pipeline stops calling later stages after a veto from a stage that is allowed to veto. The Shariah stage is not allowed to veto.

### 2.4 Observer — `EventBus` and `IEventSubscriber`

Signal generation publishes a domain event. Telegram, the web dashboard, and the paper-trading log subscribe. Adding a subscriber does not change strategies or the pipeline.

```python
class IEventSubscriber(ABC):
    """Output adapter. Renders or stores an event. Does not decide it."""

    @abstractmethod
    def handle(self, event: DomainEvent) -> None:
        """Accept one already-gated decision, including its Shariah badge."""

class EventBus:
    """In-process pub/sub. No Telegram, HTTP, or database imports."""

    def subscribe(self, subscriber: IEventSubscriber) -> None:
        """Register a subscriber."""

    def publish(self, event: DomainEvent) -> None:
        """Deliver the event to every subscriber."""
```

## 3. Dependency rule

`src/domain/` depends on the Python standard library only. It does not import `yfinance`, Telegram client libraries, HTTP stacks, or UI frameworks.

Allowed direction:

```text
adapters  -->  pipeline / agents / strategies  -->  domain
tests     -->  any of the above, preferably through ports and fakes
```

`strategies/`, `pipeline/`, and `agents/` may depend on `domain/` and on the abstract ports. They may not depend on adapter packages. Adapters implement the ports and may depend inward on `domain/`.

## 4. Public versus private boundary

| Location | What belongs there | Git |
| --- | --- | --- |
| `src/strategies/` | Sample strategy classes and the `ISignalStrategy` contract usage | Public-ready source |
| `config/private_alpha/` | Proprietary weights and private numeric configs | Gitignored |

Strategies read weights through configuration loaded at the edge. They do not embed proprietary numbers in source, tests, docs, or logs. Sample strategies must still run when `config/private_alpha/` is absent, using documented non-secret defaults.

## 5. Watchlist and Shariah rule (architecture constraints)

The starter universe is eight tickers: `TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, `EFIH.CA`, `ABUK.CA`, `CRST.CA`, and `BIOC.CA` (GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals).

`BIOC.CA`, `ABUK.CA`, and `CRST.CA` are outside EGX 33. The pipeline schedules and evaluates them with the same stages, the same strategies, and the same backtest path as the EGX 33 names. The Shariah stage writes a status badge onto `DecisionContext` and onto the published `DomainEvent`. Subscribers display that badge. They do not drop the event because of it.
