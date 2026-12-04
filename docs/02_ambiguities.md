# Borsagy — EGX Ambiguities and Engineering Resolutions

**Document:** `docs/02_ambiguities.md`  
**Status:** Baseline, refined 2026-12-04 (badge codes locked, geopolitics pass-through, hard veto limited)
**Purpose:** Freeze the market ambiguities that would otherwise leak into strategy code as one-off fixes. Each item states the ambiguity and the exact resolution the implementation must follow.

## 1. Piastres versus EGP (100× scaling bug in free feeds)

**Ambiguity.** Some free EGX feeds quote prices in piastres (1 EGP = 100 piastres) and others quote pounds. A close that is silently 100× too large or too small corrupts ranges, P&L, halt checks, and stored history.

**Resolution.**

- `YFinanceAdapter` owns ingestion-time normalization. Before a bar is stored, it compares the latest close to configured reference bounds for that ticker (plausible EGP price band maintained as reference data).
- If the close is about 100× outside the band in either direction, `YFinanceAdapter` divides or multiplies by 100 so the value falls inside the band, and records that a scale normalization occurred.
- If the close is outside the band and a 100× correction still does not land inside the band, the adapter rejects the bar, logs the rejection, and does not persist it.
- All downstream domain logic (pivots, limits, fees, paper P&L) consumes normalized EGP prices. Only `YFinanceAdapter` performs the 100× piastre-to-EGP ingestion conversion; strategies never re-scale.
- `DataSanityStage` is a separate integrity boundary. It verifies final EGP price bounds and required candle fields on already-normalized values, and it hard-vetoes a bar that fails final sanity. It must not perform or duplicate 100× normalization.

## 2. Free intraday data delay (`yfinance`, about 15–20 minutes)

**Ambiguity.** The free `yfinance` path lags the EGX tape by roughly 15–20 minutes. Treating that stream as real time produces signals that look live and are already stale. A later paid feed must not force a rewrite of strategy code.

**Resolution.**

- The MVP computes decisions only on confirmed 1H and 1D candles. It does not emit signals from unconfirmed intraday ticks or from a lagging “last price” treated as live.
- Market data enters through an `IMarketDataProvider` port. The yfinance adapter is one implementation. A paid real-time EGX adapter can replace or sit beside it.
- Core logic (`src/domain`, `src/strategies`, `src/pipeline`, `src/agents`) depends on the port, not on yfinance types, column names, or symbol quirks. Those stay inside the adapter, which also normalizes scale (see item 1) and session timestamps before the core sees a candle.

## 3. Egyptian market calendar (Sun–Thu week and public holidays)

**Ambiguity.** EGX trades Sunday through Thursday. Friday and Saturday are the weekend. Egyptian public holidays also close the market. A calendar that assumes a Monday–Friday week raises false “missing data” alerts on Friday and Saturday and mis-labels holiday gaps as feed failures.

**Resolution.**

- The session calendar is an EGX calendar: trading days are Sunday–Thursday, excluding Egyptian public holidays maintained as reference data.
- Gap and missing-bar checks run only against expected trading sessions. Friday, Saturday, and listed holidays produce no missing-data alert.
- Candle timestamps are interpreted in Africa/Cairo. Adapters convert provider timestamps into that zone before the domain sees them.
- Strategies ask the calendar port whether a session was expected. They do not hardcode weekday numbers.

## 4. Signal conflict resolution (technical BUY versus geopolitical HIGH RISK)

**Ambiguity.** The technical path can emit BUY while the geopolitical and macro agent flags HIGH RISK for the same name (USD/EGP shock, energy, Red Sea/Suez, aluminum, fertilizer). Dropping the BUY hides a valid technical read. Letting the raw BUY through with unchanged confidence hides the macro warning.

**Resolution.**

- The Risk & Compliance Pipeline in `src/pipeline` is the only component that combines agent outputs into the alert payload.
- When the technical agent signals BUY and the geopolitics agent flags HIGH RISK, the pipeline passes the BUY through. It applies a confidence score penalty, attaches a reduced position-size suggestion, and sets an explicit red warning banner. The operator makes the final decision.
- The pipeline does not hide that BUY and does not hard-veto it because of HIGH RISK.
- Hard veto is reserved for three conditions only: the stock is halted, the data sanity check failed, or liquidity is near zero. A hard veto stops the actionable alert and records the reason.
- The 20% daily limit and `T+0` / `T+2` settlement stay on the payload as context. They are not hard vetoes.
- The Shariah badge travels with the decision and does not change confidence, size, or veto state.
- Paper trading records the passed-through decision, including the penalty, the suggested size, and the red warning when HIGH RISK is set.
- The penalty size and the reduced-size suggestion live in configuration. Proprietary numeric weights, if any, stay under `config/private_alpha/` and out of git.

## 5. Shariah ambiguity (`BIOC.CA`, `CRST.CA`, and `ABUK.CA` are not in EGX 33)

**Ambiguity.** `BIOC.CA` (GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals), `CRST.CA`, and `ABUK.CA` are on the starter watchlist and are not members of the EGX 33 Shariah Index. A watchlist membership check, a sector label (including healthcare), or a missing flag would let the UI present them as compliant. Treating “not in EGX 33” as a reason to skip analysis would also make the badge a hidden block.

**Resolution.**

- The Shariah stage writes exactly one badge: `EGX33_VERIFIED` or `NON_EGX33_UNVERIFIED`. It then always continues. It does not change confidence, position size, or hard-veto state.
- `ABUK.CA`, `CRST.CA`, and `BIOC.CA` run through the exact same full technical, geopolitical, and backtesting pipeline as `TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA`, with equal priority and equal efficiency. No stage may early-return because the badge is `NON_EGX33_UNVERIFIED`.
- `EGX33_VERIFIED` is set only from the published EGX 33 list, not from watchlist membership and not from sector.
- The five verified names display `EGX33_VERIFIED`. `ABUK.CA`, `CRST.CA`, and `BIOC.CA` display `NON_EGX33_UNVERIFIED` on every signal, paper position, and backtest. A blank badge is a defect.
- A missing or failed list lookup is `NON_EGX33_UNVERIFIED`, and the pipeline still runs in full.
- High-volatility risk checks still run for `ABUK.CA` and `CRST.CA`, and the full risk path still runs for `BIOC.CA`. Volatility does not clear the badge, and the badge does not replace a volatility or geopolitical warning.

## Traceability

| Ambiguity | Primary home |
| --- | --- |
| 100× price scale | Market-data adapter, before persistence |
| Delayed free feed | `IMarketDataProvider`; MVP timeframe policy in the pipeline |
| Sun–Thu and holidays | Calendar port; adapters normalize timezone |
| BUY vs HIGH RISK | Pass-through in `src/pipeline`: confidence penalty, reduced size, red warning banner. Hard veto only for halt, failed sanity, or near-zero liquidity |
| Non-EGX 33 names (`ABUK.CA`, `CRST.CA`, `BIOC.CA`) | Badge `NON_EGX33_UNVERIFIED`; same full pipeline as `EGX33_VERIFIED` names |
