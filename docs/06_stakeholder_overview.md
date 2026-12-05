# Borsagy — Stakeholder Overview

**Audience:** Non-Technical Decision Makers, Investors, Brokerage Partners, Regulators  
**Version:** 1.0  
**Language:** Arabic Executive Summary + English Body

---

## الملخص التنفيذي (Arabic Executive Summary)

**بورصجي (Borsagy)** منصةDecision Support غير احتجازية (Non-Custodial) مصممة خصيصاً للسوق المصري (EGX). توفر المنصة:

- **تحليل فني آلي** لـ 47+ سهم مصري مع قواعد EGX الدقيقة (حدود 10%/20%، تسوية T+0/T+2، عمولات 0.35%)
- **شارة شرعية شفافة** — مؤشر EGX 33 فقط، لا تحجب التحليل
- **مخاطر جيوسياسية** — تنبيهات حمراء عند مخاطر عالية (البحر الأحمر، سعر الدولار، الغاز) مع تخفيض حجم المركز المقترح
- **محاكاة تداول (Paper Trading)** — اختبر استراتيجياتك على بيانات تاريخية 3-5 سنوات بدون مخاطرة رأس مال
- **أمان بنكي** — تشفير bcrypt، جلسات بحد أقصى جهازين، استعادة كلمة مرور بـ token لمدة 15 دقيقة فقط
- **أداء مثبت** — 81 اختبار آلي، مسح 47 سهم في أقل من 9 ثوانٍ، استهلاك ذاكرة 1.6 MB فقط

**الوضع القانوني:** بورصجي **لا تنفذ أوامر** — هي مساعد قرار فقط. المستخدم يقرر وينفذ خارج المنصة عبر وسيطه المرخص. متوافقة مع قيود FRA (الهيئة العامة للرقابة المالية).

---

## 1. The Problem & Borsagy's Solution

### The Problem
Egyptian retail investors and brokerage analysts face three systemic gaps:

| Gap | Current Reality | Cost to User |
|-----|-----------------|--------------|
| **Data + Rules Mismatch** | Free feeds (yfinance) quote in piastres/EGP randomly; no EGX calendar (Sun–Thu), no 10% halt / 20% limit logic, no T+0 vs T+2 distinction | False signals, wrong P&L, missed halts |
| **No Trustworthy Backtesting** | Excel sheets or generic platforms ignore EGX fees, settlement, Shariah status | Strategies look profitable but lose in live trading |
| **Security & Compliance** | Most tools store credentials, lack session control, export CSVs vulnerable to formula injection | Account takeover risk, regulatory non-compliance |

### Borsagy's Solution
A **purpose-built, non-custodial decision-support platform** for EGX that:

1. **Normalizes & Validates Data** — Automatic 100× piastre/EGP detection, Africa/Cairo timezone, NaN/inf filtering, TradingView fallback for thin tickers.
2. **Encodes EGX Rules as Code** — 10% halt veto, ±20% limit warnings, T+0/T+2 classification, 0.35% split-fee netting, EGX 33 Shariah badge (non-blocking).
3. **Quant-Grade Backtesting** — Zero lookahead (enter next candle open), daily-equity Sharpe (√252), same fee/settlement math as live path.
4. **Bank-Grade Security** — bcrypt + JWT (HS256), 2-device FIFO session eviction, 15-min password reset tokens, strict user-scoped data, formula-injection-safe exports, 5MB/1000-row upload caps.
5. **Modern UX** — Next.js + TradingView Lightweight Charts, Arabic RTL, Dark/Light, mobile PWA, 2-mode shell (Investor / Analyst).

---

## 2. Product Walkthrough

> **Screenshot placeholders** — replace with actual captures before sharing externally.

### 2.1 Login & 2-Device Protection
![Login Screen](screenshots/01_login.png)

**User Value:**
- **Secure by default:** bcrypt + 12h JWT, max 2 concurrent devices (3rd login evicts oldest).
- **Forgot password:** 15-min email token (never shown in UI), revokes all sessions on reset.
- **Bilingual:** Arabic RTL / English LTR toggle in header.

### 2.2 Watchlist — Market Entry Decision First
![Watchlist](screenshots/02_watchlist.png)

**User Value:**
- **8 Starter tickers + EGX 30/70/33/100** — search by ticker, Arabic name, or English name (no long dropdowns).
- **Index pills** (ALL / EGX30 / EGX70 / EGX33 / EGX100) clear stale search instantly.
- **Market Entry Decision** shown **before** asking for entry price: BUY/SELL/HOLD + confidence + volume confirmation + support/resistance + geopolitical red banner if HIGH RISK.
- **Starred Watchlist** — personal list with live scan (BUY/SELL/HOLD badges, daily change %, current price).
- **Shariah badge** on every row (`EGX33_VERIFIED` / `NON_EGX33_UNVERIFIED`) — never hidden, never blocks analysis.

### 2.3 Position Advisor — Entry Price → Net P&L + Risk Plan
![Advisor Panel](screenshots/03_advisor.png)

**User Value:**
- Enter **your** entry price + quantity → instant **net P&L%** (after 0.35% fees), trailing stop, next resistance target.
- **Action codes:** `HOLD_TRAILING_STOP`, `TAKE_PROFIT_ZONE`, `CAUTION_SUPPORT_BREAK` — plain language, no jargon.
- **Geopolitical HIGH RISK** → red banner + 50% position size suggestion + confidence penalty.
- **One-click "Save to Portfolio"** — paper trade recorded with timestamp, user-scoped.

### 2.4 Pro Charts — 4 EGX Indices Breadth + Institutional Flows
![Pro Charts](screenshots/04_pro_charts.png)

**User Value:**
- **Market Breadth** for EGX 30/70/33/100 — advancers/decliners/unchanged bars, auto-refresh.
- **Investor Flows** (Institutions vs Individuals) + **Nationality Flows** (Egyptians / Arabs / Foreigners) — buy/sell/net in EGP, sourced from EGX daily summary (fails closed if unavailable).
- **Per-stock charts** with nearest 2 support / 2 resistance levels, RSI(14), EGX 30 relative performance.
- **Error resilience** — AppShell stays visible, retry button on any failed widget.

### 2.5 Pro Backtest — Strategy Validation on EGX History
![Pro Backtest](screenshots/05_pro_backtest.png)

**User Value:**
- Presets: 1M / 3M / 6M / 1Y / 3Y + custom date range.
- **Metrics that matter:** Win Rate, Net Return %, Max Drawdown %, Sharpe (annualized √252), Profit Factor (∞ if no losses).
- **Trade log** with entry/exit timestamps, prices, net P&L (EGP), exit reason (TARGET / STOP_LOSS / END_OF_DATA).
- **CSV download** — formula-injection safe (prefixes `=`, `+`, `-`, `@` with `'`).

### 2.6 Pro Excel — Client Portfolio Analyzer
![Pro Excel](screenshots/06_pro_excel.png)

**User Value:**
- **Import** client holdings (.xlsx / .csv, Arabic or English headers) — 5MB / 1,000 row limits.
- **Dashboard:** Total value, open positions count, net P&L (EGP + %), sector allocation bars, Shariah allocation (Verified / Not Verified).
- **Concentration warnings** — stock >30% or sector >30% flagged automatically.
- **Export** XLSX/CSV/Print — clean, client-ready reports.

---

## 3. Trust, Shariah Transparency & Legal Positioning

### 3.1 Non-Custodial by Design
| What Borsagy Does | What Borsagy NEVER Does |
|-------------------|-------------------------|
| Analyzes price action & news | Holds client funds or securities |
| Runs backtests on historical data | Places live orders via broker API |
| Records paper trades locally | Executes trades automatically |
| Sends Telegram alerts with deep links | Requires broker credentials |

**Regulatory Alignment:** FRA (Financial Regulatory Authority) permits decision-support tools; automated order routing requires separate licensing and broker API access (not available for retail in Egypt). Borsagy stays firmly in the "advise-only" lane.

### 3.2 Transparent Delayed-Data Badge
- **Primary feed:** yfinance (15–20 min delayed, free).
- **Fallback:** TradingView snapshot (latest candle, normalized).
- **UI badge:** "Delayed Data — Confirm with Broker Before Acting" on every chart and scan.
- **No illusion of real-time** — MVP decides on confirmed 1h/1d candles only.

### 3.3 Shariah Filtering: Transparent, Non-Blocking
| Ticker | EGX 33 Status | Badge Shown | Pipeline Treatment |
|--------|---------------|-------------|-------------------|
| TMGH.CA, ETEL.CA, EGAL.CA, ADIB.CA, EFIH.CA | Member | `EGX33_VERIFIED` | Full pipeline |
| ABUK.CA, CRST.CA, BIOC.CA | Not Member | `NON_EGX33_UNVERIFIED` | **Same full pipeline** |

- **No hidden blocking:** Non-verified tickers run identical technical, geopolitical, backtesting paths.
- **Badge on every output:** Alerts, paper trades, backtest reports — operator decides.
- **Not a fatwa:** Disclaimer on every screen — "Shariah status based on EGX 33 membership only. Consult your advisor."

---

## 4. Proven Performance & Reliability

| Metric | Value | Evidence |
|--------|-------|----------|
| **Automated Test Coverage** | 81 tests across 6 milestones | `tests/test_milestone*.py` — run `pytest -v` |
| **EGX Scan Speed** | 47 stocks in 8.87s | `scripts/stress_test_egx.py` (CI-verified) |
| **Peak Memory** | 1.59 MB | Same stress test |
| **Uptime Target** | 99.5% (single-container) | Docker healthchecks + restart policy |
| **API Latency (P95)** | < 4s cold, < 200ms cached | TTLCache 180s TTL, 512 entries |
| **Security** | 0 critical findings | bcrypt, JWT, 2-device FIFO, formula-escape, upload caps |
| **Data Integrity** | 100× piastre auto-correct | 12 unit tests for normalization edge cases |

### Test Categories Covered
- **Milestone 1:** Domain models, EventBus, watchlist badges, yfinance/TradingView piastre normalization, Africa/Cairo TZ, MultiIndex handling.
- **Milestone 2:** SwingRetest / HigherCloseVolume math (no lookahead, fakeout rejection), Pipeline stages (sanity, halt, Shariah, geopolitics, fees), settlement T0/T2, 20% limit proximity.
- **Milestone 3A:** BacktestEngine zero-lookahead + daily-equity Sharpe, PositionAdvisor support/resistance/trailing stop, SQLAlchemy ORM (FK, upsert, migration), MacroNewsAdapter RSS parsing + retry + dedupe.
- **Milestone 3B:** PortfolioManager concentration/Shariah/geopolitics warnings, Excel import/export (Arabic/English headers, formula escape, limits), Telegram bilingual formatting, chart-data nearest levels.
- **Milestone 4:** Full API endpoints, TTL caching + `?refresh=true`, CORS + rate limit, error sanitization (no stack traces in response).
- **Milestone 5A:** Auth (register/login/logout, 2-device FIFO, forgot/reset password), EGX 70 dynamic + local catalog merge, EGX Flows parse + fail-closed, cross-user portfolio isolation, TTLCache user-key fix (pending).

---

## 5. Roadmap Highlights (Post-MVP)

| Quarter | Focus | Value |
|---------|-------|-------|
| **Q1 2027** | Real-time EGX feed integration (paid) | Sub-minute signals, WebSocket price stream |
| **Q2 2027** | Multi-user Redis cache + horizontal API scaling | Support 10k+ concurrent users |
| **Q3 2027** | Broker API partnership (read-only positions) | Auto-sync paper → live P&L |
| **Q4 2027** | Strategy marketplace + parameter optimization | Community-driven alpha, walk-forward validation |

---

## Appendix: Key Screenshots Checklist

| Slot | Screen | Description |
|------|--------|-------------|
| `screenshots/01_login.png` | Login / Reset Password | Bilingual, 2-device notice, token flow |
| `screenshots/02_watchlist.png` | Watchlist (Investor Mode) | Index pills, search, market entry decision, starred scan |
| `screenshots/03_advisor.png` | Position Advisor Panel | Net P&L, trailing stop, red banner, save button |
| `screenshots/04_pro_charts.png` | Pro Charts (Analyst Mode) | 4-index breadth, flows, per-stock chart + RSI + relative |
| `screenshots/05_pro_backtest.png` | Pro Backtest | Presets, metrics table, trade log, CSV download |
| `screenshots/06_pro_excel.png` | Pro Excel | Import, allocation charts, concentration warnings, export |

---

**Contact:** For technical due diligence, demo access, or partnership discussions — reach out to the Borsagy engineering team.

*Borsagy — Decide with Data. Trade with Confidence.*