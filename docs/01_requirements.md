# Borsagy — Software Requirements Specification

**Document:** `docs/01_requirements.md`  
**Status:** Baseline, refined 2026-12-04 (8-ticker watchlist, non-blocking Shariah badge)  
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

| Ticker | Name / sector | Compliance note |
| --- | --- | --- |
| `TMGH.CA` | Core watchlist | Verified member of the EGX 33 Shariah Index |
| `ETEL.CA` | Core watchlist | Verified member of the EGX 33 Shariah Index |
| `EGAL.CA` | Core watchlist | Verified member of the EGX 33 Shariah Index |
| `ADIB.CA` | Core watchlist | Verified member of the EGX 33 Shariah Index |
| `EFIH.CA` | Core watchlist | Verified member of the EGX 33 Shariah Index |
| `ABUK.CA` | Extended watchlist | Not in EGX 33. Informational Shariah badge plus high-volatility risk checks. Full pipeline. |
| `CRST.CA` | Extended watchlist | Not in EGX 33. Informational Shariah badge plus high-volatility risk checks. Full pipeline. |
| `BIOC.CA` | GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals | Not in EGX 33. Informational Shariah badge. Full pipeline, equal to every other ticker. |

`TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA` are the verified EGX 33 subset. `ABUK.CA`, `CRST.CA`, and `BIOC.CA` are non-EGX 33 names: they receive the same analysis and the final output shows their Shariah status badge. Membership must be re-checked against the published EGX 33 list; the table above is the starter assumption, not a permanent legal determination.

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

- Distinguish `T+0` stocks (same-day sell permitted) from `T+2` settlement stocks (sale constrained by the settlement cycle).
- Remain aware of the 10% trading halt and the 20% daily price limit, and surface when a name is halted or pressed against the daily limit so signals are not treated as freely executable.
- Compute net profit and loss after brokerage and after EGX and MCDR fees. Gross price change is not reported as P&L.

Fee amounts and the T+0 / T+2 classification are configuration or reference data consumed by the domain, not constants buried in a notifier.

### 3.3 Shariah Status Badge (informational, non-blocking)

The Shariah component is strictly an informational badge and tagger. It cross-checks each ticker against the EGX 33 list and attaches the result to the final output. It does not block, veto, downgrade, skip, or shorten any other stage.

It shall:

- Mark verified EGX 33 names with a compliant badge.
- Tag names that are absent or disputed. In the starter set those names are `BIOC.CA`, `ABUK.CA`, and `CRST.CA`.
- Run `BIOC.CA`, `ABUK.CA`, and `CRST.CA` through the exact same full technical, geopolitical, and backtesting pipeline as EGX 33 names, with equal priority and equal efficiency. The only difference in the output is the Shariah status badge.
- Expose the badge for alerts, paper trades, and backtest reports. The system must not infer compliance from sector, name, or prior user preference, and it must not drop a name because the badge is non-EGX 33.

The badge is decision support. It is not a fatwa, not a substitute for the operator’s own review, and not a risk-gate input.

### 3.4 Geopolitical and Macro Risk Agent

The agent ingests macro and regional news and scores likely sector impact for the watchlist.

Coverage for the MVP includes:

- USD/EGP moves
- Gas and energy developments
- Red Sea and Suez disruptions
- Global aluminum and fertilizer prices

The agent emits a risk score and a short sector-impact rationale. It does not place orders. When its score conflicts with a technical signal, the Risk Manager gate in the pipeline resolves the conflict (see ambiguities: signal conflict resolution).

### 3.5 Backtesting and Paper Trading Engine

No alert is issued for a strategy until that strategy has been validated on history.

The engine shall:

- Run strategies over 3–5 years of historical EGX data where that history exists for the ticker.
- Report at least Win Rate, Maximum Drawdown, and Sharpe Ratio.
- Support paper trading so signals can be tracked forward without live execution.
- Apply the same market-rules netting (brokerage and EGX/MCDR fees) used in the live decision path, so backtests do not look better than paper results by ignoring costs or settlement.
- Backtest every starter ticker, including `BIOC.CA`, `ABUK.CA`, and `CRST.CA`, on that same path. Attach the Shariah badge to the report. Do not omit or down-rank a name because it is outside EGX 33.

Alerts are a consequence of a validated strategy plus current market facts plus the risk gate. They are not a side effect of a single indicator print.

## 4. Non-Functional Requirements

### 4.1 Hexagonal Architecture (Ports and Adapters)

Business rules live inside the application core. External systems connect through ports.

Intended layout (created in later phases, not in this step):

| Path | Responsibility |
| --- | --- |
| `src/domain` | Entities, value objects, EGX rules, price-action facts, P&L netting |
| `src/strategies` | Strategy definitions and signal generation on domain facts |
| `src/pipeline` | Orchestration, including the Risk Manager gate |
| `src/agents` | Technical, Shariah, and geopolitical/macro agents |
| `src/adapters` | Market data, calendars, news, persistence, Telegram, and other I/O |

Domain and strategy code must not import Telegram, HTTP clients, or vendor SDKs. Adapters implement ports such as `IMarketDataProvider`. Replacing yfinance with a paid EGX feed must not require edits to strategy or price-action logic.

### 4.2 Testability

Domain modules, strategies, the rules engine, and the risk gate shall be unit-testable with `pytest` using in-memory fixtures. Tests must not require a live feed, a broker, or a Telegram token.

### 4.3 Logging

The platform shall log operational events (data normalization, calendar skips, risk-gate vetoes, paper-trade marks, alert decisions) through a single logging approach. Secrets, tokens, and proprietary strategy weights must never appear in logs.

### 4.4 Privacy of proprietary weights

Strategy architecture may be prepared for a public-ready repository. Numeric proprietary weights belong under `config/private_alpha/` and are gitignored. Application code must load them from configuration, not embed them in source.

## 5. Out of Scope (MVP)

- Automated live order routing or custody of client assets
- Retail broker API integration
- Sub-hourly decisioning that depends on a real-time tick feed (the MVP decides on confirmed 1H and 1D candles)
- Treating `BIOC.CA`, `ABUK.CA`, or `CRST.CA` as EGX 33 names without an explicit Shariah status badge
- Using Shariah status to block, skip, or thin the technical, geopolitical, or backtesting pipeline
