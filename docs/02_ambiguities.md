# Borsagy — EGX Ambiguities and Engineering Resolutions

**Document:** `docs/02_ambiguities.md`  
**Status:** Baseline, refined 2026-12-04 (non-blocking Shariah badge, `BIOC.CA` included)  
**Purpose:** Freeze the market ambiguities that would otherwise leak into strategy code as one-off fixes. Each item states the ambiguity and the exact resolution the implementation must follow.

## 1. Piastres versus EGP (100× scaling bug in free feeds)

**Ambiguity.** Some free EGX feeds quote prices in piastres (1 EGP = 100 piastres) and others quote pounds. A close that is silently 100× too large or too small corrupts ranges, P&L, halt checks, and stored history.

**Resolution.**

- Before a bar is stored, compare its latest close to configured reference bounds for that ticker (plausible EGP price band maintained as reference data).
- If the close is about 100× outside the band in either direction, divide or multiply by 100 so the value falls inside the band, and record that a scale normalization occurred.
- If the close is outside the band and a 100× correction still does not land inside the band, reject the bar, log the rejection, and do not persist it.
- All downstream domain logic (pivots, limits, fees, paper P&L) consumes only normalized EGP prices. Adapters perform the check; strategies never re-scale.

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

**Ambiguity.** The technical path can emit BUY while the geopolitical and macro agent flags HIGH RISK for the same name (USD/EGP shock, energy, Red Sea/Suez, aluminum, fertilizer). Leaving both outputs unranked double-signals the operator or, worse, lets the technical alert win by default.

**Resolution.**

- A Risk Manager gate in `src/pipeline` is the only component that turns agent outputs into an alert decision.
- Inputs that can downgrade or veto are the technical signal, the geopolitical risk score, and market-rule blocks (halt, daily limit, liquidity, settlement). Shariah status travels with the decision as a badge and is not one of those inputs.
- If the technical agent says BUY and the geopolitical agent flags HIGH RISK, the gate downgrades the action (BUY becomes a reduced-conviction or watch state) or vetoes it. It must not pass the raw BUY through unchanged.
- The alert payload records the gate outcome and the reason (which agent downgraded or vetoed). Paper trading marks the gated decision, not the pre-gate technical signal.
- Veto and downgrade thresholds live in configuration, including non-secret risk policy. Proprietary numeric weights, if any, stay under `config/private_alpha/` and out of git.

## 5. Shariah ambiguity (`BIOC.CA`, `CRST.CA`, and `ABUK.CA` are not in EGX 33)

**Ambiguity.** `BIOC.CA` (GlaxoSmithKline Egypt — Healthcare & Pharmaceuticals), `CRST.CA`, and `ABUK.CA` are on the starter watchlist and are not members of the EGX 33 Shariah Index. A watchlist membership check, a sector label (including healthcare), or a missing flag would let the UI present them as compliant. Treating “not in EGX 33” as a reason to skip analysis would also make the badge a hidden block.

**Resolution.**

- The Shariah stage is strictly an informational badge and tagger. It does not pass, downgrade, or veto. It tags, then the chain always continues.
- `BIOC.CA`, `ABUK.CA`, and `CRST.CA` run through the exact same full technical, geopolitical, and backtesting pipeline as `TMGH.CA`, `ETEL.CA`, `EGAL.CA`, `ADIB.CA`, and `EFIH.CA`, with equal priority and equal efficiency. No stage may early-return because the badge is non-EGX 33.
- Status comes from the EGX 33 list, not from “present on the watchlist” and not from sector.
- The five verified EGX 33 names still display a badge driven by that status.
- `BIOC.CA`, `CRST.CA`, and `ABUK.CA` display an explicit badge that states they are not EGX 33 names. The badge is mandatory on every signal, paper position, and backtest; a blank badge is a defect.
- The system never defaults a missing or failed list lookup to “compliant.” Unknown is tagged unknown, and the pipeline still runs in full.
- High-volatility risk checks still run for `ABUK.CA` and `CRST.CA`, and the full risk path still runs for `BIOC.CA`. Volatility does not clear the Shariah badge, and the badge does not replace or block a volatility or geopolitical check.

## Traceability

| Ambiguity | Primary home |
| --- | --- |
| 100× price scale | Market-data adapter, before persistence |
| Delayed free feed | `IMarketDataProvider`; MVP timeframe policy in the pipeline |
| Sun–Thu and holidays | Calendar port; adapters normalize timezone |
| BUY vs HIGH RISK | Risk Manager gate in `src/pipeline` |
| Non-EGX 33 names (`BIOC.CA`, `ABUK.CA`, `CRST.CA`) | Non-blocking Shariah badge on the final output; same full pipeline as EGX 33 names |
