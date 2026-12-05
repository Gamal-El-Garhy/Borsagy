# Borsagy Frontend

Borsagy is a bilingual, RTL-aware Next.js App Router frontend for the FastAPI
market and portfolio API. It uses TypeScript, Tailwind CSS, and TradingView
Lightweight Charts.

## Run locally

```bash
npm install
npm run dev
```

By default, browser API requests use the same-origin `/api/backend` proxy. The
Next.js rewrite forwards requests to `BACKEND_INTERNAL_URL`, or to
`http://127.0.0.1:8000` when that variable is unset. `NEXT_PUBLIC_API_URL` can
override the browser-facing API base when needed.

The API must be running and configured with `JWT_SECRET_KEY`. Users can
register or sign in at `/login`.

## Pages

- `/watchlist` — searchable EGX stocks, starred-stock scan, and position advice.
- `/portfolio` — open holdings, current valuation, and position actions.
- `/pro/charts` — four-index breadth, market flows, candlestick/volume, RSI-14,
  and relative-performance charts.
- `/pro/backtest` — date-sliced historical strategy results and CSV export.
- `/pro/excel` — authenticated spreadsheet import/export and portfolio
  allocation analysis.

The shared navigation shell provides Arabic/English, dark/light, Investor/Pro
Analyst, and 60-second auto-refresh controls. API requests attach the saved
bearer token; expired or invalidated sessions are cleared and sent back to
`/login`.

## Quality checks

```bash
npm run lint
npm run build
```
