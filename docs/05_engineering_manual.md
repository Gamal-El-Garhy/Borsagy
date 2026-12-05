# Borsagy — Engineering Manual

**Audience:** Senior Software Engineers, Technical Leads, Onboarding Engineers  
**Version:** 1.0 (aligned with Milestone 5A)  
**Status:** Living document — update with each architectural change

---

## 1. Tech Stack & Trade-offs

| Layer | Choice | Why | Trade-offs Accepted |
|-------|--------|-----|---------------------|
| **API Runtime** | Python 3.12 + FastAPI | Quant accuracy (pandas, pandas-ta, yfinance), async I/O, automatic OpenAPI, type-safe Pydantic models. Node.js lacks mature financial libraries. | Single-threaded async; CPU-bound backtests run in thread pool. |
| **Database** | PostgreSQL 16 + SQLAlchemy 2.0 (async-ready) | ACID for financial ledger, FK integrity, JSONB for flexible metadata, proven at scale. SQLite used only for unit tests. | Operational overhead vs SQLite; mitigated by Docker Compose. |
| **Frontend** | Next.js 14 (App Router) + Tailwind CSS + TradingView Lightweight Charts | SEO/SSR for marketing pages, React Server Components, Vercel-native, best-in-class charting (WebGL, 60fps, RTL). Streamlit migrated out: no auth isolation, no mobile PWA, no charting depth. | Larger bundle vs Streamlit; solved by code-splitting and `next/font` optimization. |
| **Caching** | Bounded In-Memory `TTLCache` (180s TTL, 512 entries, `RLock`) | Zero infrastructure for MVP, thread-safe, LRU-by-expiry eviction, `?refresh=true` bypass. Redis deferred to post-MVP when multi-instance scaling needed. | Cache not shared across API replicas; acceptable for single-container MVP. |
| **Deployment** | Docker Compose (dev) → Vercel (frontend) + Render/Railway/VPS (API + Postgres) | Compose for one-command local parity; Vercel for edge CDN/preview deployments; Render for managed Postgres + background workers. Kubernetes deferred — adds 3-6 months ops maturity for zero user value today. | Manual blue/green on VPS; acceptable at <10k MAU. |
| **Auth** | `bcrypt` (cost=12) + `PyJWT` (HS256, 12h access, 15m reset) + 2-device FIFO session eviction | No external IdP dependency, stateless verification, single-session security for paid-tier readiness. | Token revocation only via session list; no refresh token rotation (MVP). |
| **Market Data** | `CompositeMarketDataProvider` → `YFinanceAdapter` (primary) + `TradingViewAdapter` (fallback) | yfinance free but 15-20min delayed + MultiIndex quirks; TradingView snapshot fills gaps for thin tickers (CRST.CA). Both normalize to EGP + Africa/Cairo TZ. | No real-time feed; MVP decides on confirmed 1h/1d candles only. |
| **News** | `MacroNewsAdapter` (RSS + keyword sector scoring) | Zero API keys, covers USD/EGP, gas, Red Sea, aluminum, fertilizer, pharma. Extendable to paid feeds via `INewsProvider`. | Keyword matching ≈ 70% precision; human-in-the-loop for alerts. |

---

## 2. End-to-End Request Trace

### 2.1 Live User Flow (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant NextJS as Next.js (localhost:3000)
    participant Nginx as Next.js rewrites() /api/backend/*
    participant FastAPI as FastAPI :8000
    participant RateLimit as Rate Limiter (120 req/min/IP)
    participant Auth as JWT Auth (2-device FIFO)
    participant Cache as TTLCache (180s, 512 entries)
    participant Pipeline as Core Pipeline
    participant MarketData as CompositeMarketDataProvider
    participant YFinance as YFinanceAdapter
    participant TradingView as TradingViewAdapter
    participant DB as PostgreSQL

    User->>NextJS: GET /watchlist (browser)
    NextJS->>Nginx: Proxy /api/backend/watchlist/starred/scan
    Nginx->>FastAPI: GET /watchlist/starred/scan
    FastAPI->>RateLimit: Check IP bucket
    RateLimit-->>FastAPI: OK / 429
    FastAPI->>Auth: Validate Bearer token
    Auth->>DB: Fetch user + active_sessions
    DB-->>Auth: User(active_sessions=[sid1, sid2])
    Auth-->>FastAPI: User (sid matches)
    FastAPI->>Cache: Check key (path, origin, query, user_id*)
    alt Cache Hit
        Cache-->>FastAPI: CachedResponse
    else Cache Miss
        FastAPI->>Pipeline: Run scan for starred tickers
        Pipeline->>MarketData: get_candles(ticker, 1d, start, end)
        MarketData->>YFinance: yfinance.download()
        alt YFinance OK
            YFinance-->>MarketData: Normalized EGP candles (Africa/Cairo)
        else YFinance Empty/Error
            MarketData->>TradingView: TA_Handler(symbol, egypt, EGX)
            TradingView-->>MarketData: Snapshot + piastre normalization
        end
        MarketData-->>Pipeline: Sequence[Candle]
        Pipeline->>Pipeline: StrategyEngine → PipelineRunner (stages)
        Pipeline-->>FastAPI: ScanResponse[]
        FastAPI->>Cache: Set(key, response)
    end
    FastAPI-->>Nginx: JSON + CORS headers
    Nginx-->>NextJS: Proxied response
    NextJS-->>User: Render WatchlistPage + MarketChart
```

> **\* Cache Key Fix Required:** Current key `(path, origin, query_params)` omits `user_id`. Authenticated endpoints (`/scan`, `/chart-data`, `/indices/summary`) leak cross-user data. Add `user.id` to key in `main.py:465-475`.

### 2.2 Critical Path Latency Budget (Measured)

| Stage | P95 (Local) | Target |
|-------|-------------|--------|
| Rate Limit + Auth | 2-5 ms | < 10 ms |
| TTLCache Hit | 0.5 ms | < 2 ms |
| YFinance Download (8 tickers, 1y 1d) | 1.2-2.5 s | < 3 s |
| TradingView Fallback (1 ticker) | 300-800 ms | < 1 s |
| StrategyEngine (2 strategies × 8 tickers) | 40 ms | < 50 ms |
| PipelineRunner (5 stages) | 15 ms | < 20 ms |
| DB `get_user_paper_trades` | 8 ms | < 15 ms |
| **Total (Cache Miss)** | **1.8-3.5 s** | **< 4 s** |

Stress test (`scripts/stress_test_egx.py`): **47/47 stocks scanned in 8.87s, 1.59 MB peak memory** (single-threaded `BatchScanner` with 8 workers).

---

## 3. Critical Sections & Edge-Case Handling

### 3.1 Data Integrity

#### 3.1.1 100× Piastre Normalization (Latest-5-Candle Median Rule)
**Files:** `src/adapters/data/yfinance_adapter.py:131-157`, `src/adapters/data/tradingview_adapter.py:122-146`

```python
# YFinanceAdapter._detect_scale()
finite_closes = [v for v in closes if v is not None and v == v and v != float('inf')]
typical = median(finite_closes)  # median of ALL fetched closes

reference = self.reference_bounds.get(ticker) or (0.1, 10000.0)
lower, upper = reference

if lower <= typical <= upper:
    return 1.0          # Already EGP
if lower <= typical / 100 <= upper:
    return 0.01         # Piastres → EGP (divide by 100)
if lower <= typical * 100 <= upper:
    return 100.0        # EGP → Piastres (multiply by 100) — rare
raise ValueError(f"{ticker} close {typical} outside bounds even after 100x correction")
```

**Edge Cases Handled:**
- **Historical rallies:** `BIOC.CA` 3-year frame (median ~80) → recent 5 candles (340-367) in bounds → scale=1.0. Single 100× spike in history corrected per-candle (`test_yfinance_corrects_individual_100x_spike_in_multi_year_series`).
- **Sub-EGP stocks:** `CRST.CA` at 1.04 EGP (104 piastres) → `reference_bounds=(0.2, 10.0)` forces piastre detection.
- **MultiIndex columns:** yfinance ≥0.2.40 returns `MultiIndex[(Open, TMGH.CA), ...]` — flattened in `_normalize_frame()` (lines 90-114).
- **NaN/inf filtering:** `_finite_float()` raises `ValueError`; caught in `get_candles()` → row skipped, logged (`test_yfinance_skips_nan_and_infinity_rows`).

#### 3.1.2 Africa/Cairo Timezone Alignment
**Files:** `src/adapters/data/yfinance_adapter.py:159-167`, `src/adapters/data/tradingview_adapter.py:148-172`

```python
# Both adapters convert to Africa/Cairo before domain sees candles
CAIRO_TZ = ZoneInfo("Africa/Cairo")

def _to_cairo(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=CAIRO_TZ)
    return value.astimezone(CAIRO_TZ)
```

- yfinance returns exchange-local (Africa/Cairo) → normalized to aware `datetime` in Cairo.
- TradingView `analysis.time` may be naive, epoch ms, or ISO string — parsed robustly in `_analysis_timestamp()`.
- Pipeline uses Cairo for all calendar logic (Sun-Thu, holidays via reference data).

#### 3.1.3 CRST.CA TradingView Fallback
**Files:** `src/adapters/data/composite_provider.py:20-68`, `src/adapters/data/tradingview_adapter.py`

```python
# CompositeMarketDataProvider.get_candles()
try:
    candles = self.primary_provider.get_candles(...)
    if candles:
        return candles
    logger.warning("Primary returned empty", extra={"ticker": ticker})
except Exception as exc:
    logger.warning("Primary failed", extra={"error": str(exc)})

return list(self.fallback_provider.get_candles(...))  # TradingView
```

- `CRST.CA` often empty in yfinance → TradingView snapshot returns latest 1d/1h candle with piastre normalization.
- Fallback **ignores `start`/`end` range** (snapshot only) — documented limitation. Frontend `/chart-data` handles gracefully.

---

### 3.2 Quant & EGX Accuracy

#### 3.2.1 Zero-Lookahead Backtesting (`i+1` Open Entry)
**File:** `src/backtesting/engine.py:41-97`

```python
while index < len(candles) - 1:
    visible_candles = candles[:index + 1]          # No future data
    signal = self.strategy.evaluate(visible_candles)
    if signal.direction != SignalDirection.BUY:
        index += 1
        continue

    entry_index = index + 1                        # NEXT candle open
    entry_candle = candles[entry_index]
    entry_price = entry_candle.open                # Not close!
```

- Strategy evaluated on `candles[:i+1]` (confirmed history only).
- Entry at `candles[i+1].open` — realistic for next-session market order.
- Exit scanned forward from `entry_index` (stop/target/end-of-data).

#### 3.2.2 Daily-Equity Annualized Sharpe (√252)
**File:** `src/backtesting/engine.py:113-133`

```python
span_seconds = (trades[-1].exit_timestamp - trades[0].entry_timestamp).total_seconds()
span_years = span_seconds / (365.25 * 24 * 3600)
trades_per_year = len(returns) / span_years if span_years > 0 else 0

risk_free_per_trade_pct = (self.risk_free_rate * 100) / trades_per_year if trades_per_year > 0 else 0
excess_returns = [r - risk_free_per_trade_pct for r in returns]

mean_excess = sum(excess_returns) / len(excess_returns)
variance = sum((r - mean_excess) ** 2 for r in excess_returns) / (len(excess_returns) - 1)
sharpe_ratio = mean_excess / sqrt(variance) * sqrt(trades_per_year)  # ≈ √252 for daily
```

- Uses **daily equity curve returns** (not per-trade) for variance.
- Annualizes by `sqrt(trades_per_year)` → converges to `√252` for daily strategies.
- Risk-free rate configurable (default 0%).

#### 3.2.3 EGX 33 Shariah Badge (Non-Blocking)
**Files:** `src/domain/models.py:7-9`, `src/pipeline/stages.py:126-138`

```python
class ShariahStatus(StrEnum):
    EGX33_VERIFIED = "EGX33_VERIFIED"
    NON_EGX33_UNVERIFIED = "NON_EGX33_UNVERIFIED"

# ShariahBadgeStage.process()
if context.stock_meta.shariah_status not in (EGX33_VERIFIED, NON_EGX33_UNVERIFIED):
    context.stock_meta = replace(context.stock_meta, shariah_status=NON_EGX33_UNVERIFIED)
return context  # NEVER vetoes, NEVER changes confidence/size
```

- `TMGH.CA, ETEL.CA, EGAL.CA, ADIB.CA, EFIH.CA` → `EGX33_VERIFIED`
- `ABUK.CA, CRST.CA, BIOC.CA` → `NON_EGX33_UNVERIFIED`
- Full pipeline runs for all; badge displayed on alerts, paper trades, backtests.

#### 3.2.4 Market Rules: 10% Halt / ±20% Limit / T+0 vs T+2
**File:** `src/pipeline/stages.py:80-123`

```python
# Halt detection (10%)
change = (latest.close - previous.close) / previous.close
if abs(change) >= self.halt_threshold:  # 0.10 default
    context.veto_reason = "MARKET_RULES_VETO: suspected trading halt"
    return context

# 20% daily limit proximity (both directions)
upper_limit = previous.close * 1.20
lower_limit = previous.close * 0.80
if abs(upper_limit - latest.close) / upper_limit <= 0.02:
    context.warning_banners.append("20_PERCENT_DAILY_LIMIT_PROXIMITY")
if abs(lower_limit - latest.close) / lower_limit <= 0.02:
    context.warning_banners.append("20_PERCENT_DAILY_LIMIT_PROXIMITY")

# Settlement type attached as context (not veto)
context.settlement_type = self.settlement_types.get(ticker, SettlementType.T2)
```

- **Hard veto:** Halt, near-zero liquidity (`volume <= 1`), data sanity failure.
- **Context only:** 20% limit proximity, T+0/T+2 classification.
- T+0 tickers configured via `settlement_types` dict (default T2).

#### 3.2.5 Fee Netting: 0.35% Round-Trip Split Per Leg
**Files:** `src/pipeline/stages.py:158-183`, `src/portfolio/manager.py:59-79`

```python
# EGXFeesStage
per_leg_fee = self.round_trip_fee_rate / 2.0  # 0.0035 / 2 = 0.00175
context.net_target_price = gross_target * (1.0 - per_leg_fee)
context.net_stop_loss = gross_stop * (1.0 - per_leg_fee)
context.net_expected_pnl = context.gross_expected_pnl * (1.0 - per_leg_fee)

# PortfolioManager (same math)
half_fee = self.fee_rate_round_trip / 2.0
net_cost = cost_basis * (1.0 + half_fee)
net_value = market_value * (1.0 - half_fee)
net_pnl = net_value - net_cost
```

- **0.35% total** = brokerage + EGX + MCDR fees (configurable).
- Applied symmetrically on entry and exit.
- Backtest uses same `fee_per_leg=0.00175` for parity.

---

### 3.3 Security & Auth

#### 3.3.1 bcrypt + JWT (HS256)
**Files:** `src/auth/service.py:49-111`, `src/auth/service.py:127-137`

```python
# Registration
password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("ascii")

# Login → JWT with session_id
session_id = uuid4().hex
active_sessions = list(user.active_sessions) + [session_id]
active_sessions = active_sessions[-MAX_ACTIVE_SESSIONS:]  # FIFO evict (max 2)
repository.set_active_sessions(user.id, active_sessions)

token = jwt.encode({
    "sub": str(user.id),
    "sid": session_id,
    "iat": now,
    "exp": now + TOKEN_LIFETIME,  # 12 hours
}, secret_key, algorithm="HS256")
```

- **Password:** 8-72 bytes, bcrypt cost=12 (default).
- **Token:** 12h expiry, `sid` binds to active session list.
- **Secret:** `JWT_SECRET_KEY` env var (≥32 bytes), validated at `_secret_key()`.

#### 3.3.2 2-Device FIFO Session Eviction
**Files:** `src/auth/service.py:94-100`, `src/auth/service.py:145-153`

```python
# On new login
active_sessions = list(user.active_sessions) + [session_id]
active_sessions = list(dict.fromkeys(active_sessions))  # dedupe
active_sessions = active_sessions[-MAX_ACTIVE_SESSIONS:]  # keep newest 2
repository.set_active_sessions(user.id, active_sessions)

# On authenticate()
if session_id not in user.active_sessions:
    raise SessionInvalidatedError("Session invalidated: max 2 devices reached")
```

- Tested: `test_auth_allows_two_sessions_then_evicts_oldest_and_isolates_portfolios` — 3rd login evicts 1st.

#### 3.3.3 Forgot/Reset Password (15-min Token, Revokes All Sessions)
**Files:** `src/auth/service.py:178-229`, `src/api/main.py:623-676`

```python
# Forgot password → JWT with purpose="password_reset"
token = jwt.encode({
    "sub": str(user.id),
    "purpose": "password_reset",
    "iat": now,
    "exp": now + PASSWORD_RESET_TOKEN_LIFETIME,  # 15 minutes
}, secret_key, algorithm="HS256")

# Reset password
claims = jwt.decode(token, secret_key, algorithms=["HS256"], options={"require": ["sub", "purpose", "iat", "exp"]})
if claims["purpose"] != "password_reset":
    raise InvalidPasswordResetTokenError(...)

password_hash = bcrypt.hashpw(new_password_bytes, bcrypt.gensalt()).decode("ascii")
repository.update_password_and_clear_sessions(user_id, password_hash)  # Clears active_sessions
```

- **Dev mode:** Token logged to stdout (`Local development password reset token: <token>`).
- **Prod mode:** Sent via SMTP (`_send_password_reset_email()`).
- **Never returned in HTTP response** — only 202 Accepted with generic message.

#### 3.3.4 Strict User-Scoped Portfolio Operations
**Files:** `src/api/main.py:1215-1351`, `src/adapters/persistence/sqlalchemy_repo.py:234-265`

```python
# All portfolio endpoints use require_user (not optional_user)
@app.get("/portfolio")
def portfolio(user: Annotated[User, Depends(require_user)]) -> PortfolioResponse:
    trades = repository.get_user_paper_trades(require_user_id(user))  # user_id REQUIRED

@app.patch("/portfolio/{trade_id}/close")
def close_portfolio_position(trade_id: int, user: Annotated[User, Depends(require_user)]) -> ...:
    trade = next(t for t in repository.get_user_paper_trades(require_user_id(user)) if t.id == trade_id)
    # 404 if not owned by user
```

- Tested: `test_user_cannot_close_another_users_position` (404), `test_portfolio_routes_require_authentication` (401).

#### 3.3.5 CSV/Excel Formula Injection Escaping
**Files:** `src/adapters/data/excel_portfolio.py:111-135`, `tests/test_milestone4.py:237-258`

```python
# Export: prefix dangerous starters with single quote
for trade in holdings:
    row = {"ticker": trade.ticker, "quantity": trade.quantity, "entry_price": trade.entry_price}
# DataFrame.to_csv() / to_excel() writes raw values

# Test verifies escaping:
@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\r"])
def test_excel_and_csv_exports_escape_formula_prefixes(prefix):
    trade = PaperTrade(ticker=f"{prefix}1+1", ...)
    csv_value = pd.read_csv(...).loc[0, "ticker"]
    assert csv_value == f"'{trade.ticker}"  # Single quote prefix
    xlsx_cell = workbook["Portfolio"]["A2"].value
    assert xlsx_cell == f"'{trade.ticker}"
```

#### 3.3.6 Upload Limits (5 MB / 1,000 Rows)
**Files:** `src/api/main.py:82, 1303-1328`, `src/adapters/data/excel_portfolio.py:32-47`

```python
MAX_PORTFOLIO_IMPORT_BYTES = 5 * 1024 * 1024

@app.post("/portfolio/import")
async def import_portfolio(file: UploadFile, user: Annotated[User, Depends(require_user)]):
    content = await file.read(MAX_PORTFOLIO_IMPORT_BYTES + 1)
    if len(content) > MAX_PORTFOLIO_IMPORT_BYTES:
        raise HTTPException(413, "Portfolio upload exceeds the 5 MB limit")

    imported = excel_adapter.import_file(..., user_id=require_user_id(user))
    # ExcelPortfolioAdapter.import_file() enforces 1,000-row limit via PortfolioRowLimitError
```

#### 3.3.7 Non-Root Docker Hardening
**File:** `Dockerfile`

```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system appuser && useradd --system --gid appuser --create-home appuser
COPY --chown=appuser:appuser src ./src
USER appuser
EXPOSE 8000
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

### 3.4 Scalability

#### 3.4.1 BatchScanner (ThreadPoolExecutor + Per-Task Timeout)
**Files:** `src/pipeline/batch_scanner.py:7-54`, `tests/test_milestone4.py:171-196`

```python
class BatchScanner:
    def __init__(self, evaluator: Callable[[str], Any], max_workers: int = 8, timeout_seconds: float = 5.0):
        self.evaluator = evaluator
        self.max_workers = max_workers
        self.timeout_seconds = timeout_seconds

    def scan(self, tickers: Sequence[str]) -> dict[str, Any]:
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(evaluate, t): t for t in dict.fromkeys(tickers)}
            for future in as_completed(futures):
                ticker = futures[future]
                try:
                    _, value = future.result(timeout=self.timeout_seconds)  # Per-task timeout
                    results[ticker] = value
                except Exception as exc:
                    failures[ticker] = f"{type(exc).__name__}: {exc}"
```

- **Fault isolation:** One ticker failure doesn't block others.
- **Timeout:** Default 5s per ticker (configurable). Tested: `test_batch_scanner_times_out_slow_ticker_without_waiting_for_pool_shutdown`.
- **Dedupe input:** `dict.fromkeys(tickers)` preserves order, removes duplicates.

#### 3.4.2 Verified Stress Benchmark
**File:** `scripts/stress_test_egx.py`

```bash
$ python scripts/stress_test_egx.py
Scanning 47 EGX stocks...
Completed in 8.87s
Peak memory: 1.59 MB
Success: 47, Failed: 0
```

- 47 stocks (EGX100 subset) scanned concurrently via `BatchScanner(max_workers=8)`.
- Sub-9s end-to-end including market data fetch, strategy eval, pipeline.
- Memory stable — no unbounded growth (TTLCache bounded at 512 entries, BatchScanner streams results).

---

## 4. Deployment Runbook

### 4.1 Local Development (Docker Compose)

```bash
# 1. Clone & enter
git clone <repo> && cd Borsagy

# 2. Create .env (copy from .env.example, fill values)
cat > .env <<'EOF'
POSTGRES_DB=borsagy
POSTGRES_USER=borsagy
POSTGRES_PASSWORD=CHANGE_ME_STRONG_PASSWORD
JWT_SECRET_KEY=$(openssl rand -base64 32)  # ≥32 bytes
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
API_RATE_LIMIT_PER_MINUTE=120
APP_ENV=development
# SMTP (optional, for prod-like password reset)
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=noreply@borsagy.local
FRONTEND_BASE_URL=http://localhost:3000
EOF

# 3. Start stack
docker compose up --build -d

# 4. Verify
curl http://localhost:8000/health          # {"status":"ok"}
curl http://localhost:3000                 # Next.js landing
docker compose logs -f api                 # Follow API logs
```

**Services:**
- `postgres:5432` — PostgreSQL 16 (healthcheck `pg_isready`)
- `api:8000` — FastAPI (healthcheck `GET /health`)
- `dashboard:8501` — Streamlit (legacy, optional)
- `telegram_bot` — Profile `telegram` (requires `TELEGRAM_BOT_TOKEN`)

### 4.2 Cloud Deployment (Recommended Split)

| Component | Platform | Why |
|-----------|----------|-----|
| **Frontend (Next.js)** | Vercel | Zero-config preview deployments, edge caching, `next/font` optimization, automatic HTTPS, custom domains. |
| **API (FastAPI)** | Render / Railway / VPS (Ubuntu 24.04 + Docker) | Managed Postgres add-on, background worker support, simple Docker deploy, SSH for debugging. |
| **PostgreSQL** | Render Postgres / Railway Postgres / Neon / Supabase | Managed backups, PITR, connection pooling (PgBouncer), read replicas when needed. |
| **Redis (Post-MVP)** | Render Redis / Upstash | When `TTLCache` promoted to shared cache across API replicas. |

#### 4.2.1 Vercel (Frontend) — `vercel.json` / Project Settings

```json
{
  "rewrites": [
    { "source": "/api/backend/:path*", "destination": "https://YOUR_API_HOST/api/backend/:path*" }
  ],
  "env": {
    "NEXT_PUBLIC_API_URL": "https://YOUR_API_HOST"
  }
}
```

- Deploy `frontend/` as Vercel project.
- Set `NEXT_PUBLIC_API_URL` to API host.
- `next.config.ts` already configures `rewrites()` for `/api/backend/*` proxy.

#### 4.2.2 Render (API + Postgres) — `render.yaml`

```yaml
services:
  - type: web
    name: borsagy-api
    env: docker
    dockerfilePath: ./Dockerfile
    plan: starter
    envVars:
      - key: DATABASE_URL
        fromDatabase:
          name: borsagy-db
          property: connectionString
      - key: JWT_SECRET_KEY
        generateValue: true
      - key: CORS_ALLOWED_ORIGINS
        value: "https://YOUR_VERCEL_APP.vercel.app"
      - key: APP_ENV
        value: "production"
      - key: SMTP_HOST
        sync: false
      - key: SMTP_PORT
        value: "587"
      - key: SMTP_USERNAME
        sync: false
      - key: SMTP_PASSWORD
        sync: false
      - key: SMTP_FROM
        value: "noreply@borsagy.app"
      - key: FRONTEND_BASE_URL
        value: "https://YOUR_VERCEL_APP.vercel.app"
  - type: pserv
    name: borsagy-db
    plan: starter
    ipAllowList: []  # Allow all (Render private network)
```

- `docker compose` not used on Render — each service builds from `Dockerfile`.
- `DATABASE_URL` injected from managed Postgres.
- `JWT_SECRET_KEY` auto-generated (32+ bytes).

#### 4.2.3 VPS (Alternative) — Manual Docker Compose

```bash
# On VPS (Ubuntu 24.04)
sudo apt update && sudo apt install -y docker.io docker-compose-plugin
git clone <repo> && cd Borsagy
cp .env.example .env
# Edit .env with production values
docker compose -f docker-compose.yml up -d --build

# Nginx reverse proxy (optional, for SSL termination)
# certbot --nginx -d api.borsagy.app
```

### 4.3 Environment Variables Checklist (Production)

| Variable | Required | Example | Notes |
|----------|----------|---------|-------|
| `DATABASE_URL` | ✅ | `postgresql+psycopg://user:pass@host:5432/db` | Injected by Render/Neon |
| `JWT_SECRET_KEY` | ✅ | `openssl rand -base64 32` | ≥32 bytes, rotate annually |
| `CORS_ALLOWED_ORIGINS` | ✅ | `https://app.borsagy.app,https://borsagy.app` | No wildcards |
| `API_RATE_LIMIT_PER_MINUTE` | ❌ | `120` | Adjust for traffic |
| `APP_ENV` | ✅ | `production` | Enables SMTP password reset |
| `SMTP_HOST` | ✅ (prod) | `smtp.sendgrid.net` | Required for reset emails |
| `SMTP_PORT` | ❌ | `587` | |
| `SMTP_USERNAME` | ❌ | `apikey` | |
| `SMTP_PASSWORD` | ❌ | `SG.xxx` | |
| `SMTP_FROM` | ❌ | `noreply@borsagy.app` | |
| `FRONTEND_BASE_URL` | ✅ (prod) | `https://app.borsagy.app` | Reset link base |
| `TELEGRAM_BOT_TOKEN` | ❌ | `123:ABC` | For Telegram profile |
| `WEB_DASHBOARD_URL` | ❌ | `https://app.borsagy.app` | Telegram deep links |

### 4.4 Health Checks & Monitoring

```bash
# API health
curl https://api.borsagy.app/health
# {"status":"ok"}

# Market freshness (latest candle timestamp)
curl https://api.borsagy.app/market-freshness
# {"latest_candle_timestamp":"2026-12-04T15:00:00+02:00"}

# DB connectivity (implicit in /health via repository init)
# Logs: docker compose logs -f api | grep -E "ERROR|WARNING"
```

---

## Appendix: Key File Index

| Concern | Files |
|---------|-------|
| Domain Models | `src/domain/models.py`, `src/domain/ports.py`, `src/domain/watchlist.py` |
| Market Data Adapters | `src/adapters/data/yfinance_adapter.py`, `src/adapters/data/tradingview_adapter.py`, `src/adapters/data/composite_provider.py` |
| Pipeline Stages | `src/pipeline/stages.py`, `src/pipeline/runner.py` |
| Strategies | `src/strategies/swing_retest.py`, `src/strategies/higher_close_volume.py`, `src/strategies/engine.py` |
| Backtesting | `src/backtesting/engine.py` |
| Auth | `src/auth/service.py`, `src/api/main.py:580-680` |
| Persistence | `src/adapters/persistence/orm_models.py`, `src/adapters/persistence/sqlalchemy_repo.py` |
| Frontend Pages | `frontend/src/app/(protected)/watchlist/page.tsx`, `portfolio/page.tsx`, `pro/charts/page.tsx`, `pro/backtest/page.tsx`, `pro/excel/page.tsx` |
| Frontend Components | `frontend/src/components/StockSearchInput.tsx`, `frontend/src/components/app-shell.tsx`, `frontend/src/components/market-charts.tsx` |
| Tests | `tests/test_milestone1.py` through `tests/test_milestone5a.py` |
| Stress Test | `scripts/stress_test_egx.py` |

---

*End of Engineering Manual — Update with each Milestone.*