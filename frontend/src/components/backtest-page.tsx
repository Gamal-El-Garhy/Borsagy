"use client";

import { Download, LoaderCircle, Play } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "@/lib/api";
import { TEXT, exitLabel } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import type { Backtest, BacktestTrade, Stock } from "@/lib/types";
import {
  Metric,
  Notice,
  PageTitle,
  dateInputValue,
  formatDate,
  formatMoney,
  formatNumber,
  formatPercent,
} from "./ui";

type Preset = "1M" | "3M" | "6M" | "1Y" | "3Y";
const presets: Preset[] = ["1M", "3M", "6M", "1Y", "3Y"];

function rangeFor(preset: Preset): { start: string; end: string } {
  const end = new Date();
  const start = new Date(end);
  if (preset === "1M") start.setMonth(start.getMonth() - 1);
  if (preset === "3M") start.setMonth(start.getMonth() - 3);
  if (preset === "6M") start.setMonth(start.getMonth() - 6);
  if (preset === "1Y") start.setFullYear(start.getFullYear() - 1);
  if (preset === "3Y") start.setFullYear(start.getFullYear() - 3);
  return { start: dateInputValue(start), end: dateInputValue(end) };
}

function csvCell(value: string | number): string {
  const text = String(value);
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
  return `"${safe.replaceAll('"', '""')}"`;
}

function downloadTrades(report: Backtest, language: "ar" | "en") {
  const t = TEXT[language];
  const rows: (string | number)[][] = [
    [
      t.ticker,
      t.entry,
      t.exit,
      t.entryPrice,
      t.exitPrice,
      t.quantity,
      t.netPnl,
      t.netReturn,
      t.exitReason,
    ],
    ...report.trades.map((trade) => [
      trade.ticker,
      trade.entry_timestamp,
      trade.exit_timestamp,
      trade.entry_price,
      trade.exit_price,
      trade.quantity,
      trade.net_pnl_egp,
      trade.net_return_pct,
      exitLabel(trade.exit_reason, language),
    ]),
  ];
  const content = `\uFEFF${rows.map((row) => row.map(csvCell).join(",")).join("\r\n")}`;
  const objectUrl = URL.createObjectURL(
    new Blob([content], { type: "text/csv;charset=utf-8" }),
  );
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = "borsagy-trades.csv";
  anchor.click();
  URL.revokeObjectURL(objectUrl);
}

function TradeCard({
  trade,
  language,
}: {
  trade: BacktestTrade;
  language: "ar" | "en";
}) {
  const t = TEXT[language];
  const positive = trade.net_pnl_egp >= 0;
  return (
    <article className="rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] p-5 sm:p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-bold text-[var(--text-primary)]">{trade.ticker}</p>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            {formatDate(trade.entry_timestamp, language)} — {formatDate(trade.exit_timestamp, language)}
          </p>
        </div>
        <span className="rounded-full bg-[var(--surface)] px-2.5 py-1 text-xs font-semibold text-[var(--text-secondary)]">
          {exitLabel(trade.exit_reason, language)}
        </span>
      </div>
      <div className="mt-4 grid grid-cols-2 gap-4 text-sm sm:gap-5">
        <div>
          <p className="text-xs text-[var(--text-muted)]">{t.entryPrice}</p>
          <p className="mt-1 font-semibold text-[var(--text-primary)]">
            {formatMoney(trade.entry_price, language)} {t.egp}
          </p>
        </div>
        <div>
          <p className="text-xs text-[var(--text-muted)]">{t.exitPrice}</p>
          <p className="mt-1 font-semibold text-[var(--text-primary)]">
            {formatMoney(trade.exit_price, language)} {t.egp}
          </p>
        </div>
        <div>
          <p className="text-xs text-[var(--text-muted)]">{t.netPnl}</p>
          <p className={`mt-1 font-semibold ${positive ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
            {formatMoney(trade.net_pnl_egp, language)} {t.egp}
          </p>
        </div>
        <div>
          <p className="text-xs text-[var(--text-muted)]">{t.netReturn}</p>
          <p className="mt-1 font-semibold text-[var(--text-primary)]">
            {formatPercent(trade.net_return_pct, language)}
          </p>
        </div>
      </div>
    </article>
  );
}

export default function BacktestPage() {
  const { language } = useAppSettings();
  const t = TEXT[language];
  const [initialRange] = useState(() => rangeFor("1Y"));
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [ticker, setTicker] = useState("TMGH.CA");
  const [startDate, setStartDate] = useState(initialRange.start);
  const [endDate, setEndDate] = useState(initialRange.end);
  const [preset, setPreset] = useState<Preset | null>("1Y");
  const [report, setReport] = useState<Backtest | null>(null);
  const [loadingStocks, setLoadingStocks] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    void apiFetch<Stock[]>("/stocks?index=EGX100")
      .then((result) => {
        if (!active) return;
        setStocks(result);
        if (result.length) {
          setTicker((current) =>
            result.some((stock) => stock.ticker === current) ? current : result[0].ticker,
          );
        }
      })
      .catch(() => {
        if (active) setError(true);
      })
      .finally(() => {
        if (active) setLoadingStocks(false);
      });
    return () => {
      active = false;
    };
  }, []);

  function choosePreset(value: Preset) {
    const range = rangeFor(value);
    setPreset(value);
    setStartDate(range.start);
    setEndDate(range.end);
  }

  async function runBacktest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!startDate || !endDate || startDate > endDate) {
      setError(true);
      return;
    }
    setRunning(true);
    setError(false);
    try {
      const result = await apiFetch<Backtest>("/backtest", {
        method: "POST",
        body: JSON.stringify({
          ticker,
          timeframe: "1d",
          start: `${startDate}T00:00:00`,
          end: `${endDate}T23:59:59`,
        }),
      });
      setReport(result);
    } catch {
      setError(true);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div>
      <PageTitle
        title={t.backtestTitle}
        description={t.backtestDescription}
        eyebrow={t.analystMode}
      />
      {error ? <div className="mb-5"><Notice>{startDate > endDate ? t.invalidDates : t.error}</Notice></div> : null}

      <form onSubmit={runBacktest} className="surface-card mb-6 space-y-5 p-5 sm:p-6">
        <div className="grid gap-4 md:grid-cols-[minmax(220px,0.6fr)_minmax(0,1.4fr)]">
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">{t.chooseTicker}</span>
            <select
              className="field-control"
              value={ticker}
              disabled={loadingStocks}
              onChange={(event) => setTicker(event.target.value)}
            >
              {stocks.map((stock) => (
                <option key={stock.ticker} value={stock.ticker}>
                  {language === "ar" ? stock.name_ar : stock.name_en} · {stock.ticker}
                </option>
              ))}
            </select>
          </label>
          <div>
            <p className="mb-2 text-sm font-semibold text-[var(--text-secondary)]">{t.dateRange}</p>
            <div className="flex flex-wrap gap-2">
              {presets.map((value) => (
                <button
                  type="button"
                  key={value}
                  aria-pressed={preset === value}
                  onClick={() => choosePreset(value)}
                  className={`min-h-10 rounded-xl px-4 text-sm font-bold transition ${
                    preset === value
                      ? "bg-emerald-500 text-white"
                      : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-emerald-500/50"
                  }`}
                >
                  {value}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end sm:gap-5">
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">{t.startDate}</span>
            <input
              className="field-control"
              type="date"
              required
              max={endDate || undefined}
              value={startDate}
              onChange={(event) => {
                setStartDate(event.target.value);
                setPreset(null);
              }}
            />
          </label>
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">{t.endDate}</span>
            <input
              className="field-control"
              type="date"
              required
              min={startDate || undefined}
              value={endDate}
              onChange={(event) => {
                setEndDate(event.target.value);
                setPreset(null);
              }}
            />
          </label>
          <button
            type="submit"
            disabled={running || loadingStocks}
            className="inline-flex min-h-[2.85rem] items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 text-sm font-bold text-white transition hover:bg-emerald-600 disabled:cursor-wait disabled:opacity-60"
          >
            {running ? <LoaderCircle size={17} className="animate-spin" /> : <Play size={16} />}
            {t.runBacktest}
          </button>
        </div>
      </form>

      {report ? (
        <>
          <section className="mb-6 grid grid-cols-2 gap-4 sm:grid-cols-3 sm:gap-5 xl:grid-cols-5">
            <Metric label={t.winRate} value={formatPercent(report.win_rate, language)} />
            <Metric
              label={t.netReturn}
              value={formatPercent(report.total_net_return_pct, language)}
              tone={report.total_net_return_pct >= 0 ? "positive" : "negative"}
            />
            <Metric
              label={t.maxDrawdown}
              value={formatPercent(report.max_drawdown_pct, language)}
              tone="negative"
            />
            <Metric label={t.sharpeRatio} value={formatNumber(report.sharpe_ratio, language)} />
            <Metric
              label={t.profitFactor}
              value={report.profit_factor === "Infinity" ? "∞" : formatNumber(report.profit_factor, language)}
            />
          </section>

          <section className="surface-card min-w-0 p-5 sm:p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-bold text-[var(--text-primary)]">{t.tradeHistory}</h2>
              {report.trades.length ? (
                <button
                  type="button"
                  onClick={() => downloadTrades(report, language)}
                  className="inline-flex min-h-10 items-center justify-center gap-2 rounded-xl border border-[var(--border)] px-3 text-sm font-semibold text-[var(--text-primary)] transition hover:border-emerald-500/50"
                >
                  <Download size={16} />
                  {t.downloadCsv}
                </button>
              ) : null}
            </div>
            {report.trades.length ? (
              <>
                <div className="hidden overflow-x-auto md:block">
                  <table className="w-full min-w-[740px] border-collapse text-start text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] text-xs text-[var(--text-muted)]">
                        <th className="px-3 py-3 font-semibold">{t.ticker}</th>
                        <th className="px-3 py-3 font-semibold">{t.entry}</th>
                        <th className="px-3 py-3 font-semibold">{t.exit}</th>
                        <th className="px-3 py-3 font-semibold">{t.netPnl}</th>
                        <th className="px-3 py-3 font-semibold">{t.netReturn}</th>
                        <th className="px-3 py-3 font-semibold">{t.exitReason}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.trades.map((trade, index) => (
                        <tr
                          key={`${trade.ticker}-${trade.entry_timestamp}-${index}`}
                          className="border-b border-[var(--border)] last:border-0"
                        >
                          <td className="px-3 py-3 font-semibold text-[var(--text-primary)]">{trade.ticker}</td>
                          <td className="px-3 py-3 text-[var(--text-secondary)]">{formatDate(trade.entry_timestamp, language)}</td>
                          <td className="px-3 py-3 text-[var(--text-secondary)]">{formatDate(trade.exit_timestamp, language)}</td>
                          <td className={`px-3 py-3 font-semibold ${trade.net_pnl_egp >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                            {formatMoney(trade.net_pnl_egp, language)} {t.egp}
                          </td>
                          <td className="px-3 py-3 text-[var(--text-primary)]">{formatPercent(trade.net_return_pct, language)}</td>
                          <td className="px-3 py-3 text-[var(--text-secondary)]">{exitLabel(trade.exit_reason, language)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="space-y-3 md:hidden">
                  {report.trades.map((trade, index) => (
                    <TradeCard
                      key={`${trade.ticker}-${trade.entry_timestamp}-${index}`}
                      trade={trade}
                      language={language}
                    />
                  ))}
                </div>
              </>
            ) : (
              <p className="py-8 text-center text-sm text-[var(--text-secondary)]">{t.noTrades}</p>
            )}
          </section>
        </>
      ) : (
        <div className="surface-card px-5 py-10 text-center text-sm text-[var(--text-secondary)]">
          {t.backtestDescription}
        </div>
      )}
    </div>
  );
}
