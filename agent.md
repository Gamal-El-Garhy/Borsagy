# Borsagy — Agent Coding Rules

These rules bind every coding agent working in this repository. Read these before changing behavior:

- `docs/01_requirements.md`
- `docs/02_ambiguities.md`
- `docs/03_diagrams.md`
- `docs/04_architecture.md`

## Architecture

Follow Hexagonal Architecture (Ports and Adapters) as drawn in `docs/03_diagrams.md` and specified in `docs/04_architecture.md`.

Source, once application code exists, lives only in these trees:

| Path | Allowed contents |
| --- | --- |
| `src/domain/` | EGX rules, price-action facts, P&L, entities, value objects. Zero third-party libraries |
| `src/strategies/` | Sample `ISignalStrategy` classes on domain facts. No proprietary weights |
| `src/pipeline/` | `IPipelineStage` chain and the Risk Manager gate |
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
| `EventBus` | Observer | Publish a gated decision |
| `IEventSubscriber` | Observer | Telegram, web dashboard, paper-trading log |

`domain/` must not import `yfinance`, Telegram, or any other external library. Those clients stay inside `adapters/`.

## Starter watchlist

Eight tickers, all on the same technical, geopolitical, and backtesting path:

`TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, `EFIH.CA`, `ABUK.CA`, `CRST.CA`, `BIOC.CA` (GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals).

`TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA` are the EGX 33 subset. `BIOC.CA`, `ABUK.CA`, and `CRST.CA` are not.

## Shariah badge

The Shariah stage is a non-blocking informational tagger. It writes a status badge onto the final output and then continues. It must not pass, downgrade, veto, skip, or thin the pipeline. Non-EGX 33 names run at the same efficiency as EGX 33 names. A missing badge on any surfaced signal, paper trade, or backtest is a defect. Unknown list lookups tag unknown; they do not default to compliant and they do not halt analysis.

## Hard rules

1. Never put business logic inside Telegram or UI adapters. Those adapters format and deliver messages the core already decided. Price scale checks, session calendars, halt and limit rules, fee netting, Shariah status, and the risk-gate decision stay in the core.
2. Never hardcode secrets, API tokens, broker credentials, or chat bot tokens. Read them from the environment. Do not log them. Do not commit `.env`.
3. Keep proprietary strategy weights in `config/private_alpha/`. That path is gitignored. Do not paste weights into source, tests, docs, or commit messages.
4. Depend on `IMarketDataProvider` for market data. Do not call yfinance (or a future vendor) from domain or strategy code.
5. Honor the resolutions in `docs/02_ambiguities.md`: normalize piastre scaling before storage, decide on confirmed 1H/1D candles in the MVP, use the Sun–Thu EGX calendar including Egyptian holidays, let the Risk Manager gate downgrade or veto a technical BUY under HIGH RISK, and always show an explicit Shariah badge. The badge is non-blocking. `BIOC.CA`, `ABUK.CA`, and `CRST.CA` stay on the full pipeline.
6. New domain behavior ships with `pytest` coverage that does not need a network or a token.
7. Do not add live order routing. The product is non-custodial decision support, backtesting, and paper trading.

## Documentation duty

After every completed task, update the Development History table at the bottom of this file. Add one row: the next entry number, the date, and a short record of what was completed. Do not rewrite earlier rows except to fix a factual error.

## Development History

| # | Date | Entry |
| --- | --- | --- |
| 1 | 2026-12-04 | Initialized the Git repository and `.gitignore` (`.venv/`, `__pycache__/`, `.env`, `*.log`, `config/private_alpha/`). Added the SRS (`docs/01_requirements.md`), EGX ambiguity resolutions (`docs/02_ambiguities.md`), and these coding rules. No application code. |
| 2 | 2026-12-04 | Added `BIOC.CA` as the 8th starter ticker and made the Shariah badge informational and non-blocking in `docs/01_requirements.md` and `docs/02_ambiguities.md`. Added `docs/03_diagrams.md` (hexagonal architecture, signal lifecycle, risk and compliance chain) and `docs/04_architecture.md` (source layout, four ports, dependency rule, public versus private weights). Updated these coding rules. No application code. |
