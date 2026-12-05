"use client";

import {
  Activity,
  Download,
  LoaderCircle,
  ShieldAlert,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import MarketChart from "@/components/market-chart";
import { apiFetch } from "@/lib/api";
import { COPY, exitReason, warningText } from "@/lib/i18n";
import type {
  Backtest,
  ChartData,
  Language,
  Portfolio,
  Stock,
} from "@/lib/types";
import {
  ErrorNotice,
  MetricCard,
  SectionHeading,
  formatMoney,
  formatNumber,
  formatPercent,
} from "./shared";

type Preset = "1M" | "3M" | "6M" | "1Y" | "3Y";

function dateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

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

async function fetchAnalystData(
  ticker: string,
  start: string,
  end: string,
): Promise<[ChartData, Backtest]> {
  const startTime = `${start}T00:00:00`;
  const endTime = `${end}T23:59:59`;
  const query = new URLSearchParams({
    ticker,
    timeframe: "1d",
    start: startTime,
    end: endTime,
    levels: "nearest",
  });
  return Promise.all([
    apiFetch<ChartData>(`/chart-data?${query}`),
    apiFetch<Backtest>("/backtest", {
      method: "POST",
      body: JSON.stringify({
        ticker,
        timeframe: "1d",
        start: startTime,
        end: endTime,
      }),
    }),
  ]);
}

function csvCell(value: string | number): string {
  const text = String(value);
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
  return `"${safe.replaceAll('"', '""')}"`;
}

function downloadTrades(report: Backtest, language: Language) {
  const copy = COPY[language];
  const rows = [
    [
      copy.ticker,
      copy.csvEntryDate,
      copy.csvExitDate,
      copy.csvEntryPrice,
      copy.csvExitPrice,
      copy.quantity,
      copy.csvNetPnl,
      copy.csvNetReturn,
      copy.exitReasonLabel,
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
      exitReason(trade.exit_reason, language),
    ]),
  ];
  const content = `\uFEFF${rows.map((row) => row.map(csvCell).join(",")).join("\r\n")}`;
  const url = URL.createObjectURL(new Blob([content], { type: "text/csv;charset=utf-8" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "borsagy-trades.csv";
  anchor.click();
  URL.revokeObjectURL(url);
}

export default function AnalystDashboard({
  language,
  refreshKey,
}: {
  language: Language;
  refreshKey: number;
}) {
  const copy = COPY[language];
  const [initialRange] = useState(() => rangeFor("1Y"));
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [ticker, setTicker] = useState("TMGH.CA");
  const [startDate, setStartDate] = useState(initialRange.start);
  const [endDate, setEndDate] = useState(initialRange.end);
  const [preset, setPreset] = useState<Preset | null>("1Y");
  const [chartData, setChartData] = useState<ChartData | null>(null);
  const [report, setReport] = useState<Backtest | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingStocks, setLoadingStocks] = useState(true);
  const [error, setError] = useState(false);
  const [portfolioError, setPortfolioError] = useState(false);
  const lastRefresh = useRef(refreshKey);

  const runAnalysis = useCallback(async (
    selectedTicker: string,
    start: string,
    end: string,
  ) => {
    if (!start || !end || start > end) {
      setError(true);
      return;
    }
    setTicker(selectedTicker);
    setStartDate(start);
    setEndDate(end);
    setLoading(true);
    setError(false);
    try {
      const [chart, backtest] = await fetchAnalystData(
        selectedTicker,
        start,
        end,
      );
      setChartData(chart);
      setReport(backtest);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    void apiFetch<Stock[]>("/stocks")
      .then(async (data) => {
        if (!active) return;
        setStocks(data);
        setLoadingStocks(false);
        const selectedTicker = data[0]?.ticker ?? "TMGH.CA";
        const [chart, backtest] = await fetchAnalystData(
          selectedTicker,
          initialRange.start,
          initialRange.end,
        );
        if (active) {
          setTicker(selectedTicker);
          setChartData(chart);
          setReport(backtest);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) {
          setError(true);
          setLoading(false);
          setLoadingStocks(false);
        }
      });

    return () => {
      active = false;
    };
  }, [initialRange.end, initialRange.start]);

  useEffect(() => {
    let active = true;
    void apiFetch<Portfolio>("/portfolio")
      .then((data) => {
        if (active) {
          setPortfolio(data);
          setPortfolioError(false);
        }
      })
      .catch(() => {
        if (active) setPortfolioError(true);
      });
    return () => {
      active = false;
    };
  }, [refreshKey]);

  useEffect(() => {
    if (lastRefresh.current === refreshKey) return;
    lastRefresh.current = refreshKey;
    void runAnalysis(ticker, startDate, endDate);
  }, [refreshKey, runAnalysis, startDate, endDate, ticker]);

  function choosePreset(value: Preset) {
    const range = rangeFor(value);
    setPreset(value);
    void runAnalysis(ticker, range.start, range.end);
  }

  function submitCustomRange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPreset(null);
    void runAnalysis(ticker, startDate, endDate);
  }

  return (
    <section>
      <SectionHeading
        eyebrow={copy.analystMode}
        title={copy.analystTitle}
        description={copy.analystDescription}
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-[minmax(190px,0.65fr)_minmax(0,1.35fr)]">
        <label className="block">
          <span className="mb-2 block text-sm font-medium text-slate-200">
            {copy.company}
          </span>
          <select
            className="field-control"
            value={ticker}
            disabled={loadingStocks}
            onChange={(event) => {
              const nextTicker = event.target.value;
              void runAnalysis(nextTicker, startDate, endDate);
            }}
          >
            {stocks.map((stock) => (
              <option key={stock.ticker} value={stock.ticker}>
                {language === "ar" ? stock.name_ar : stock.name_en} · {stock.ticker}
              </option>
            ))}
          </select>
        </label>

        <form
          onSubmit={submitCustomRange}
          className="rounded-2xl border border-[#232836] bg-[#141821] p-4"
        >
          <p className="mb-3 text-sm font-medium text-slate-200">
            {copy.dateRange}
          </p>
          <div className="flex flex-wrap gap-2">
            {(["1M", "3M", "6M", "1Y", "3Y"] as const).map((range) => (
              <button
                key={range}
                type="button"
                aria-pressed={preset === range}
                onClick={() => choosePreset(range)}
                className={`min-h-10 rounded-xl px-4 text-sm font-semibold transition ${
                  preset === range
                    ? "bg-blue-500 text-white"
                    : "border border-[#303747] text-slate-300 hover:bg-[#191f2a]"
                }`}
              >
                {range}
              </button>
            ))}
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <label>
              <span className="mb-2 block text-xs text-slate-400">{copy.startDate}</span>
              <input
                className="field-control"
                type="date"
                value={startDate}
                max={endDate || undefined}
                onChange={(event) => {
                  setStartDate(event.target.value);
                  setPreset(null);
                }}
                required
              />
            </label>
            <label>
              <span className="mb-2 block text-xs text-slate-400">{copy.endDate}</span>
              <input
                className="field-control"
                type="date"
                value={endDate}
                min={startDate || undefined}
                onChange={(event) => {
                  setEndDate(event.target.value);
                  setPreset(null);
                }}
                required
              />
            </label>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex min-h-[2.85rem] items-center justify-center gap-2 rounded-xl bg-blue-500 px-4 text-sm font-semibold text-white transition hover:bg-blue-400 disabled:cursor-wait disabled:opacity-60"
            >
              {loading ? (
                <LoaderCircle aria-hidden="true" className="animate-spin" size={16} />
              ) : (
                <Activity aria-hidden="true" size={16} />
              )}
              {copy.runBacktest}
            </button>
          </div>
        </form>
      </div>

      {error ? <ErrorNotice>{copy.backtestError}</ErrorNotice> : null}
      <div className="surface-card mt-5 min-w-0 overflow-hidden p-2 sm:p-4">
        {loading && !chartData ? (
          <div className="flex h-[330px] items-center justify-center text-sm text-slate-400">
            {copy.loading}
          </div>
        ) : chartData ? (
          <MarketChart data={chartData} copy={copy} language={language} />
        ) : (
          <div className="flex h-[330px] items-center justify-center text-sm text-slate-400">
            {copy.chartUnavailable}
          </div>
        )}
      </div>

      <section className="mt-6">
        <h3 className="mb-3 text-base font-semibold text-slate-100">
          {copy.analystTitle}
        </h3>
        {report ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
            <MetricCard
              label={copy.winRate}
              value={formatPercent(report.win_rate, language)}
              tone="positive"
            />
            <MetricCard
              label={copy.netReturn}
              value={formatPercent(report.total_net_return_pct, language)}
              tone={report.total_net_return_pct >= 0 ? "positive" : "negative"}
            />
            <MetricCard
              label={copy.maxDrawdown}
              value={formatPercent(report.max_drawdown_pct, language)}
              tone="negative"
            />
            <MetricCard
              label={copy.sharpeRatio}
              value={formatNumber(report.sharpe_ratio, language)}
            />
            <MetricCard
              label={copy.profitFactor}
              value={
                report.profit_factor === "Infinity"
                  ? "∞"
                  : formatNumber(report.profit_factor, language)
              }
            />
          </div>
        ) : null}
      </section>

      <section className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)]">
        <div className="surface-card min-w-0 p-4 sm:p-5">
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <h3 className="text-base font-semibold text-white">{copy.trades}</h3>
            {report?.trades.length ? (
              <button
                type="button"
                onClick={() => downloadTrades(report, language)}
                className="no-print inline-flex min-h-10 items-center justify-center gap-2 rounded-xl border border-[#303747] px-3 text-sm font-medium text-slate-200 transition hover:bg-[#191f2a]"
              >
                <Download aria-hidden="true" size={16} />
                {copy.downloadTrades}
              </button>
            ) : null}
          </div>
          {report?.trades.length ? (
            <>
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full min-w-[690px] border-collapse text-start text-sm">
                  <thead>
                    <tr className="border-b border-[#303747] text-xs text-slate-400">
                      <th className="px-3 py-3 font-medium">{copy.ticker}</th>
                      <th className="px-3 py-3 font-medium">{copy.startDate}</th>
                      <th className="px-3 py-3 font-medium">{copy.endDate}</th>
                      <th className="px-3 py-3 font-medium">{copy.netPnl}</th>
                      <th className="px-3 py-3 font-medium">{copy.netReturn}</th>
                      <th className="px-3 py-3 font-medium">{copy.exitReasonLabel}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.trades.map((trade, index) => (
                      <tr
                        key={`${trade.ticker}-${trade.entry_timestamp}-${index}`}
                        className="border-b border-[#232836] last:border-0"
                      >
                        <td className="px-3 py-3 font-medium text-slate-100">
                          {trade.ticker}
                        </td>
                        <td className="px-3 py-3 text-slate-300">
                          {new Date(trade.entry_timestamp).toLocaleDateString(
                            language === "ar" ? "ar-EG" : "en-EG",
                          )}
                        </td>
                        <td className="px-3 py-3 text-slate-300">
                          {new Date(trade.exit_timestamp).toLocaleDateString(
                            language === "ar" ? "ar-EG" : "en-EG",
                          )}
                        </td>
                        <td
                          className={`px-3 py-3 font-medium ${
                            trade.net_pnl_egp >= 0
                              ? "text-emerald-300"
                              : "text-rose-300"
                          }`}
                        >
                          {formatMoney(trade.net_pnl_egp, language)} {copy.egp}
                        </td>
                        <td className="px-3 py-3 text-slate-200">
                          {formatPercent(trade.net_return_pct, language)}
                        </td>
                        <td className="px-3 py-3 text-slate-300">
                          {exitReason(trade.exit_reason, language)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="space-y-3 md:hidden">
                {report.trades.map((trade, index) => (
                  <article
                    key={`${trade.ticker}-${trade.entry_timestamp}-${index}`}
                    className="rounded-xl border border-[#232836] bg-[#10141c] p-3"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="font-semibold text-white">{trade.ticker}</p>
                        <p className="mt-1 text-xs text-slate-400">
                          {new Date(trade.entry_timestamp).toLocaleDateString(
                            language === "ar" ? "ar-EG" : "en-EG",
                          )}
                        </p>
                      </div>
                      <span className="rounded-full bg-[#283141] px-2.5 py-1 text-xs text-slate-200">
                        {exitReason(trade.exit_reason, language)}
                      </span>
                    </div>
                    <div className="mt-3 flex items-center justify-between gap-2 text-sm">
                      <span
                        className={
                          trade.net_pnl_egp >= 0
                            ? "text-emerald-300"
                            : "text-rose-300"
                        }
                      >
                        {formatMoney(trade.net_pnl_egp, language)} {copy.egp}
                      </span>
                      <span className="text-slate-300">
                        {formatPercent(trade.net_return_pct, language)}
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            </>
          ) : (
            <p className="py-8 text-center text-sm text-slate-400">
              {report ? copy.noTrades : copy.loading}
            </p>
          )}
        </div>

        <aside className="surface-card p-4 sm:p-5">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <ShieldAlert aria-hidden="true" className="text-amber-300" size={18} />
            {copy.concentrationAlerts}
          </h3>
          {portfolioError ? (
            <p className="mt-4 text-sm leading-6 text-slate-400">
              {copy.requestError}
            </p>
          ) : portfolio?.concentration_warnings.length ? (
            <ul className="mt-4 space-y-3">
              {portfolio.concentration_warnings.map((warning, index) => (
                <li
                  key={`${warning}-${index}`}
                  className="rounded-xl border border-amber-300/20 bg-amber-300/5 px-3 py-2.5 text-sm leading-6 text-amber-100"
                >
                  {warningText(warning, language)}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-sm leading-6 text-slate-400">{copy.noData}</p>
          )}
        </aside>
      </section>
    </section>
  );
}
