# Borsagy — Architecture Diagrams

**Document:** `docs/03_diagrams.md`  
**Status:** Revised 2026-12-04
**Companion:** `docs/04_architecture.md`

Diagrams use Mermaid. Shariah tags `EGX33_VERIFIED` or `NON_EGX33_UNVERIFIED` and continues. Geopolitical HIGH RISK keeps the signal and adds a confidence penalty, a smaller suggested size, and a red warning banner. Hard veto is limited to failed data sanity, a trading halt, or near-zero liquidity.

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
    yFinance[YFinanceAdapter]
    disclosures[DisclosuresAdapter]
    macroNews[MacroNewsAdapter]
  end

  subgraph core [Core]
    marketPort[IMarketDataProvider]
    newsPort[INewsProvider]
    bus[EventBus]
    domain[Domain Models]
    strategies[Strategies]
    agents[Multi-Agent Engine]
    pipeline[Risk and Compliance Pipeline]
  end

  subgraph outAdapters [Output Adapters]
    telegram[Telegram Bot]
    web[Web Dashboard]
    paper[Paper Trading Store]
  end

  yf --> yFinance
  egx --> disclosures
  news --> macroNews
  yFinance -. implements .-> marketPort
  macroNews -. implements .-> newsPort
  marketPort --> domain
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

One confirmed candle, from schedule to notification and paper log. `YFinanceAdapter` normalizes ingestion data to EGP; `DataSanityStage` rejects a bar that fails final EGP bounds or integrity checks. HIGH RISK annotates the signal. It does not drop it.

```mermaid
sequenceDiagram
  participant Scheduler
  participant Provider as IMarketDataProvider / YFinanceAdapter
  participant Sanity as DataSanityStage
  participant Strategy as StrategyEngine
  participant Geo as GeopoliticsAgent
  participant Pipe as RiskAndCompliancePipeline
  participant Bus as EventBus
  participant Out as Notifier and PaperTrader

  Scheduler->>Provider: Request confirmed 1H or 1D candle
  Provider-->>Sanity: Raw OHLCV normalized to EGP by YFinanceAdapter
  Note over Sanity: Verify final EGP bounds and integrity; no 100x rescaling
  Sanity->>Strategy: Validated normalized EGP candle
  Note over Strategy: Swing High/Low, Retest, Higher-Close plus Volume
  Strategy->>Geo: Technical signal
  Geo->>Pipe: Signal and geopolitical score
  Note over Pipe: Shariah badge tags only. HIGH RISK adds penalty and red warning
  Pipe->>Bus: Decision, badge, confidence, suggested size
  Bus->>Out: Notify and record paper trade
```

## Diagram 3: Risk and Compliance Pipeline

Chain of Responsibility. Hard veto stops the actionable alert. The Shariah stage only tags. The geopolitics stage always continues and, on HIGH RISK, penalizes confidence and raises a red warning. Fees run for every context that was not hard-vetoed, including `ABUK.CA`, `CRST.CA`, and `BIOC.CA`.

```mermaid
flowchart LR
  startNode([Context in]) --> sanity["Data Sanity Check<br/>Hard Veto on fail"]
  sanity -->|Pass| market["MarketRulesStage<br/>10% halt / near-zero liquidity hard veto<br/>20% limit proximity context<br/>T+0 / T+2 tag"]
  sanity -->|Hard Veto| vetoNode([Hard Veto])
  market -->|Pass| shariah["Shariah Badge Tagger<br/>Non-Blocking"]
  market -->|Hard Veto| vetoNode
  shariah -->|Tag and continue| geo["Geopolitics Risk Multiplier<br/>Confidence Penalty + Red Warning"]
  geo -->|Continue| fees[EGX Fees and Net P&L Calculator]
  fees --> outNode([Alert payload])
```

## Diagram 4: Core Ports and Design Patterns

Abstract ports and the concrete types that implement them. `EventBus` holds subscribers. It does not implement `IEventSubscriber`.

```mermaid
classDiagram
  class IMarketDataProvider {
    <<interface>>
    +get_candles()
  }
  class YFinanceAdapter
  class PaidEgxFeedAdapter
  IMarketDataProvider <|.. YFinanceAdapter
  IMarketDataProvider <|.. PaidEgxFeedAdapter

  class INewsProvider {
    <<interface>>
    +fetch()
  }
  class MacroNewsAdapter
  INewsProvider <|.. MacroNewsAdapter

  class ISignalStrategy {
    <<interface>>
    +evaluate()
  }
  class SwingHighLowStrategy
  class RetestStrategy
  class HigherCloseVolumeStrategy
  ISignalStrategy <|.. SwingHighLowStrategy
  ISignalStrategy <|.. RetestStrategy
  ISignalStrategy <|.. HigherCloseVolumeStrategy

  class IPipelineStage {
    <<interface>>
    +process()
  }
  class DataSanityStage
  class MarketRulesStage
  class ShariahBadgeStage
  class GeopoliticsRiskStage
  class FeesNetPnlStage
  IPipelineStage <|.. DataSanityStage
  IPipelineStage <|.. MarketRulesStage
  IPipelineStage <|.. ShariahBadgeStage
  IPipelineStage <|.. GeopoliticsRiskStage
  IPipelineStage <|.. FeesNetPnlStage

  class IEventSubscriber {
    <<interface>>
    +handle()
  }
  class TelegramNotifier
  class WebDashboardSubscriber
  class PaperTradingStore
  IEventSubscriber <|.. TelegramNotifier
  IEventSubscriber <|.. WebDashboardSubscriber
  IEventSubscriber <|.. PaperTradingStore

  class EventBus {
    +subscribe()
    +publish()
  }
  EventBus o--> IEventSubscriber : notifies
```
