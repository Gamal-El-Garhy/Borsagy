# Borsagy — Architecture Diagrams

**Document:** `docs/03_diagrams.md`  
**Status:** Baseline, 2026-12-04  
**Companion:** `docs/04_architecture.md`

Diagrams use Mermaid. The Shariah stage tags status and does not block. `BIOC.CA`, `ABUK.CA`, and `CRST.CA` follow the same path as EGX 33 names.

## Diagram 1: Hexagonal System Architecture

External inputs cross input adapters into the core. The core publishes through output adapters. Vendor SDKs stay in the adapters.

```mermaid
flowchart TB
  subgraph inputs [External Inputs]
    yf[yfinance]
    egx[EGX Disclosures]
    news[Macro/Geopolitical News]
  end

  subgraph inAdapters [Input Adapters]
    market[IMarketDataProvider]
    disclosures[Disclosures Adapter]
    newsPort[INewsProvider]
  end

  subgraph core [Core]
    domain[Domain Models]
    strategies[Strategies]
    agents[Multi-Agent Engine]
    pipeline[Risk and Shariah Pipeline]
  end

  subgraph outAdapters [Output Adapters]
    bus[EventBus]
    telegram[Telegram Bot]
    web[Web Dashboard]
    paper[Paper Trading Store]
  end

  yf --> market
  egx --> disclosures
  news --> newsPort
  market --> domain
  disclosures --> domain
  newsPort --> agents
  domain --> strategies
  strategies --> agents
  agents --> pipeline
  pipeline --> bus
  bus --> telegram
  bus --> web
  bus --> paper
```

## Diagram 2: Signal Lifecycle

One confirmed candle, from schedule to notification and paper log. Scale repair happens before strategy code sees the bar. The pipeline attaches the Shariah badge and does not drop non-EGX 33 names.

```mermaid
sequenceDiagram
  participant Scheduler
  participant Provider as IMarketDataProvider
  participant Sanity as DataSanityFilter
  participant Strategy as StrategyEngine
  participant Geo as GeopoliticsAgent
  participant Pipe as RiskAndShariahPipeline
  participant Bus as EventBus
  participant Out as Notifier and PaperTrader

  Scheduler->>Provider: Request confirmed 1H or 1D candle
  Provider-->>Sanity: Raw OHLCV
  Note over Sanity: Piastres versus EGP scale check
  Sanity->>Strategy: Normalized EGP candle
  Note over Strategy: Swing High/Low, Retest, Higher-Close plus Volume
  Strategy->>Geo: Technical signal
  Geo->>Pipe: Signal and geopolitical score
  Note over Pipe: Shariah badge tags only and does not block
  Pipe->>Bus: Gated decision plus Shariah badge
  Bus->>Out: Notify and record paper trade
```

## Diagram 3: Risk and Compliance Pipeline

Chain of Responsibility. Each stage may pass, downgrade, or veto, except the Shariah stage, which only tags and always continues. A veto stops the chain. A downgrade continues and is visible on the final decision. Fees and net P&L run for every name that reaches that stage, including `BIOC.CA`, `ABUK.CA`, and `CRST.CA`.

```mermaid
flowchart LR
  startNode([Context in]) --> sanity[Sanity Check]
  sanity -->|Pass| liquidity[Liquidity and T+0/T+2 Check]
  sanity -->|Veto| vetoNode([Veto])
  liquidity -->|Pass| shariah["Shariah Status Badge<br/>Non-Blocking"]
  liquidity -->|Downgrade| shariah
  liquidity -->|Veto| vetoNode
  shariah -->|"Tag only, always continue"| geo[Geopolitical Risk Score]
  geo -->|Pass| fees[EGX Fees and Net P&L Check]
  geo -->|Downgrade| fees
  geo -->|Veto| vetoNode
  fees -->|Pass| passNode([Pass])
  fees -->|Downgrade| downNode([Downgrade])
  fees -->|Veto| vetoNode
```
