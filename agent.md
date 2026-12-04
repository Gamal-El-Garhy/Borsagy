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
- pandas and pandas-ta for analytics.
- SQLite for MVP persistence behind a Repository port; PostgreSQL is a later substitution.
- Streamlit MVP web dashboard.
- python-telegram-bot notifications linking back to the web dashboard.
- pytest unit/integration tests.
- Docker portability is mandatory through a `Dockerfile` and `docker-compose.yml` for one-command deployment. Kubernetes is out of scope for MVP.

Source, once application code exists, lives only in these trees:

| Path | Allowed contents |
| --- | --- |
| `src/domain/` | EGX rules, price-action facts, P&L, entities, value objects. Zero third-party libraries |
| `src/strategies/` | Sample `ISignalStrategy` classes on domain facts. No proprietary weights |
| `src/pipeline/` | `IPipelineStage` chain: sanity veto, `MarketRulesStage`, Shariah tag, geopolitics penalty, fees |
| `src/agents/` | Technical agent, non-blocking Shariah tagger, geopolitical/macro agent |
| `src/adapters/data/` | `IMarketDataProvider`, `INewsProvider`, calendar, disclosures |
| `src/adapters/notifications/` | Telegram and web dashboard subscribers |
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

## Documentation duty

After every completed task, update the Development History table at the bottom of this file. Add one row: the next entry number, the date, and a short record of what was completed. Do not rewrite earlier rows except to fix a factual error.

## Development History

| # | Date | Entry |
| --- | --- | --- |
| 1 | 2026-12-04 | Initialized the Git repository and `.gitignore` (`.venv/`, `__pycache__/`, `.env`, `*.log`, `config/private_alpha/`). Added the SRS (`docs/01_requirements.md`), EGX ambiguity resolutions (`docs/02_ambiguities.md`), and these coding rules. No application code. |
| 2 | 2026-12-04 | Added `BIOC.CA` as the 8th starter ticker and made the Shariah badge informational and non-blocking in `docs/01_requirements.md` and `docs/02_ambiguities.md`. Added `docs/03_diagrams.md` (hexagonal architecture, signal lifecycle, risk and compliance chain) and `docs/04_architecture.md` (source layout, four ports, dependency rule, public versus private weights). Updated these coding rules. No application code. |
| 3 | 2026-12-04 | Locked Shariah badges to `EGX33_VERIFIED` and `NON_EGX33_UNVERIFIED`, and locked geopolitics HIGH RISK to a pass-through with a confidence penalty, a reduced position-size suggestion, and a red warning banner. Hard veto is limited to a halt, a failed data sanity check, or near-zero liquidity. Revised `docs/03_diagrams.md` (added the ports class diagram) and `docs/04_architecture.md` (SOLID plus the four patterns). Updated these coding rules. No application code. |
| 4 | 2026-12-04 | Completed the architecture review fixes and locked the implementation baseline: moved `EventBus` into the core, made `YFinanceAdapter` and `MacroNewsAdapter` concrete input adapters, and replaced the halt/liquidity stage with `MarketRulesStage`. Locked Python 3.12, FastAPI, pandas/pandas-ta, SQLite behind a Repository port, Streamlit, python-telegram-bot, pytest, Docker Compose deployment, and API/CORS/rate-limit targets. Clarified that ingestion normalization belongs to `YFinanceAdapter` while `DataSanityStage` verifies final EGP bounds. No application code. |
