"use client";

import {
  ArrowDownRight,
  ArrowUpRight,
  ChevronDown,
  LoaderCircle,
  Search,
  ShieldAlert,
  Sparkles,
  Star,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { apiFetch } from "@/lib/api";
import { TEXT, recommendationLabel, statusLabel } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import type {
  Advice,
  ChartData,
  IndexCode,
  PaperTrade,
  ScanRow,
  StarredScanRow,
  StarredStock,
  Stock,
} from "@/lib/types";
import { MarketChart } from "./market-charts";
import { StockSearchInput } from "./StockSearchInput";
import { Metric, Notice, PageTitle, formatMoney, formatPercent } from "./ui";

const indexes: { value: IndexCode; label: "egx30" | "egx70" | "egx33" | "egx100" }[] = [
  { value: "EGX30", label: "egx30" },
  { value: "EGX70", label: "egx70" },
  { value: "EGX33", label: "egx33" },
  { value: "EGX100", label: "egx100" },
];

export default function WatchlistPage() {
  const { language, theme, refreshCount } = useAppSettings();
  const t = TEXT[language];
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [stockIndices, setStockIndices] = useState<Record<string, IndexCode[]>>({});
  const [starred, setStarred] = useState<StarredStock[]>([]);
  const [starScans, setStarScans] = useState<StarredScanRow[]>([]);
  const [index, setIndex] = useState<IndexCode | "ALL">("ALL");
  const [query, setQuery] = useState("");
  const [ticker, setTicker] = useState("");
  const [entryPrice, setEntryPrice] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [marketSnapshot, setMarketSnapshot] = useState<{
    ticker: string;
    scanIndex: string;
    refreshCount: number;
    entry: ScanRow | null;
    chart: ChartData | null;
    status: "loading" | "ready" | "error";
  }>({
    ticker: "",
    scanIndex: "",
    refreshCount: -1,
    entry: null,
    chart: null,
    status: "loading",
  });
  const [advice, setAdvice] = useState<Advice | null>(null);
  const [chartOpen, setChartOpen] = useState(false);
  const [holdingSectionOpen, setHoldingSectionOpen] = useState(false);
  const [loadingStocks, setLoadingStocks] = useState(true);
  const [loadingStars, setLoadingStars] = useState(true);
  const [loadingAdvice, setLoadingAdvice] = useState(false);
  const [loadingChart, setLoadingChart] = useState(false);
  const [saving, setSaving] = useState(false);
  const [busyStar, setBusyStar] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState(false);
  const memberships = stockIndices[ticker] ?? [];
  const scanIndex = index !== "ALL" && memberships.includes(index)
    ? index
    : memberships[0] ?? "EGX100";
  const snapshotMatches =
    marketSnapshot.ticker === ticker &&
    marketSnapshot.scanIndex === scanIndex &&
    marketSnapshot.refreshCount === refreshCount;
  const marketEntry = snapshotMatches ? marketSnapshot.entry : null;
  const chartData = snapshotMatches ? marketSnapshot.chart : null;
  const loadingMarketEntry =
    Boolean(ticker) && (!snapshotMatches || marketSnapshot.status === "loading");

  useEffect(() => {
    let active = true;
    void Promise.all(
      indexes.map(({ value }) =>
        apiFetch<Stock[]>(`/stocks?index=${value}${refreshCount ? "&refresh=true" : ""}`),
      ),
    )
      .then((pages) => {
        if (!active) return;
        const distinct = new Map<string, Stock>();
        const memberships: Record<string, IndexCode[]> = {};
        pages.forEach((page, pageIndex) => {
          page.forEach((stock) => {
            distinct.set(stock.ticker, stock);
            const memberIndices = memberships[stock.ticker] ?? [];
            memberIndices.push(indexes[pageIndex].value);
            memberships[stock.ticker] = memberIndices;
          });
        });
        setStocks([...distinct.values()].sort((a, b) => a.ticker.localeCompare(b.ticker)));
        setStockIndices(memberships);
        setError(false);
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
  }, [refreshCount]);

  useEffect(() => {
    if (loadingStocks || !ticker) return;
    let active = true;
    const scanQuery = new URLSearchParams({ index: scanIndex });
    const chartQuery = new URLSearchParams({ ticker, levels: "nearest" });
    void Promise.all([
      apiFetch<ScanRow[]>(`/scan?${scanQuery}`),
      apiFetch<ChartData>(`/chart-data?${chartQuery}`),
    ])
      .then(([signals, chart]) => {
        if (!active) return;
        setError(false);
        setMarketSnapshot({
          ticker,
          scanIndex,
          refreshCount,
          entry: signals.find((item) => item.ticker === ticker) ?? null,
          chart,
          status: "ready",
        });
      })
      .catch(() => {
        if (!active) return;
        setMarketSnapshot({
          ticker,
          scanIndex,
          refreshCount,
          entry: null,
          chart: null,
          status: "error",
        });
        setError(true);
      });
    return () => {
      active = false;
    };
  }, [loadingStocks, refreshCount, scanIndex, ticker]);

  useEffect(() => {
    let active = true;
    void Promise.all([
      apiFetch<StarredStock[]>("/watchlist/starred"),
      apiFetch<StarredScanRow[]>("/watchlist/starred/scan"),
    ])
      .then(([list, scans]) => {
        if (!active) return;
        setStarred(list);
        setStarScans(scans);
      })
      .catch(() => {
        if (active) setError(true);
      })
      .finally(() => {
        if (active) setLoadingStars(false);
      });
    return () => {
      active = false;
    };
  }, [refreshCount]);

  const starredTickers = useMemo(
    () => new Set(starred.map((stock) => stock.ticker)),
    [starred],
  );
  const visibleStocks = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return stocks
      .filter(
        (stock) =>
          Boolean(needle) ||
          index === "ALL" ||
          stockIndices[stock.ticker]?.includes(index),
      )
      .filter(
        (stock) =>
          !needle ||
          stock.ticker.toLocaleLowerCase().includes(needle) ||
          stock.name_ar.toLocaleLowerCase().includes(needle) ||
          stock.name_en.toLocaleLowerCase().includes(needle),
      )
      .slice(0, 40);
  }, [index, query, stockIndices, stocks]);
  const selectedStock = stocks.find((stock) => stock.ticker === ticker);

  async function reloadStars() {
    const [list, scans] = await Promise.all([
      apiFetch<StarredStock[]>("/watchlist/starred"),
      apiFetch<StarredScanRow[]>("/watchlist/starred/scan"),
    ]);
    setStarred(list);
    setStarScans(scans);
  }

  async function toggleStar(stock: Stock) {
    setBusyStar(stock.ticker);
    setError(false);
    try {
      if (starredTickers.has(stock.ticker)) {
        await apiFetch<void>(`/watchlist/starred/${encodeURIComponent(stock.ticker)}`, {
          method: "DELETE",
        });
      } else {
        await apiFetch<StarredStock>(
          `/watchlist/starred/${encodeURIComponent(stock.ticker)}`,
          { method: "POST" },
        );
      }
      await reloadStars();
    } catch {
      setError(true);
    } finally {
      setBusyStar(null);
    }
  }

  function chooseStock(stock: Pick<Stock, "ticker">) {
    setTicker(stock.ticker);
    setEntryPrice("");
    setAdvice(null);
    setChartOpen(false);
    setHoldingSectionOpen(false);
    setSaved(false);
    setError(false);
    document.getElementById("advisor-panel")?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  }

  async function getAdvice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const price = Number(entryPrice);
    if (!Number.isFinite(price) || price <= 0) return;
    setLoadingAdvice(true);
    setError(false);
    setSaved(false);
    try {
      const result = await apiFetch<Advice>("/advise", {
        method: "POST",
        body: JSON.stringify({ ticker, entry_price: price }),
      });
      setAdvice(result);
    } catch {
      setError(true);
    } finally {
      setLoadingAdvice(false);
    }
  }

  async function toggleDetails() {
    const opening = !chartOpen;
    setChartOpen(opening);
    if (!opening || chartData) return;
    setLoadingChart(true);
    setError(false);
    try {
      const chart = await apiFetch<ChartData>(
        `/chart-data?${new URLSearchParams({ ticker, levels: "nearest" })}`,
      );
      setMarketSnapshot((current) =>
        current.ticker === ticker &&
        current.scanIndex === scanIndex &&
        current.refreshCount === refreshCount
          ? { ...current, chart }
          : current,
      );
    } catch {
      setError(true);
    } finally {
      setLoadingChart(false);
    }
  }

  async function savePosition() {
    const amount = Number(quantity);
    const price = Number(entryPrice);
    if (!advice || !Number.isFinite(amount) || amount <= 0) return;
    setSaving(true);
    setError(false);
    try {
      await apiFetch<PaperTrade>("/portfolio", {
        method: "POST",
        body: JSON.stringify({
          ticker: advice.ticker,
          quantity: amount,
          entry_price: price,
        }),
      });
      setSaved(true);
    } catch {
      setError(true);
    } finally {
      setSaving(false);
    }
  }

  const nameFor = (stock: Stock | StarredScanRow) =>
    language === "ar" ? stock.name_ar : stock.name_en;
  const marketCandles = chartData?.candles ?? [];
  const latestCandle = marketCandles.at(-1);
  const previousCandle = marketCandles.at(-2);
  const dailyChange =
    marketEntry?.daily_change_pct ??
    (latestCandle && previousCandle && previousCandle.close > 0
      ? ((latestCandle.close - previousCandle.close) / previousCandle.close) * 100
      : null);
  const priorVolumes = marketCandles.slice(
    Math.max(0, marketCandles.length - 21),
    marketCandles.length - 1,
  );
  const averagePriorVolume =
    priorVolumes.length >= 5
      ? priorVolumes.reduce((total, candle) => total + candle.volume, 0) /
        priorVolumes.length
      : null;
  const volumeState =
    latestCandle && averagePriorVolume != null && averagePriorVolume > 0
      ? latestCandle.volume > averagePriorVolume
        ? t.volumeConfirmed
        : t.volumeNotConfirmed
      : t.volumeUnavailable;
  const marketReason =
    marketEntry?.direction === "BUY"
      ? t.marketEntryBuyReason
      : marketEntry?.direction === "SELL"
        ? t.marketEntrySellReason
        : t.marketEntryHoldReason;
  const marketPricePositive = (dailyChange ?? 0) >= 0;

  return (
    <div>
      <PageTitle
        title={t.watchlist}
        description={t.adviceDescription}
        eyebrow={t.investorMode}
      />
      {error ? <Notice>{t.error}</Notice> : null}

      <section className="mb-7">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-[var(--text-primary)]">{t.searchStocks}</h2>
          </div>
        </div>
        <div className="mb-4 flex flex-wrap gap-2" aria-label={t.index}>
          {[
            { value: "ALL" as const, label: t.allIndexes },
            ...indexes.map((item) => ({
              value: item.value,
              label: item.value === "EGX33" ? t.egx33Shariah : item.value.replace("EGX", "EGX "),
            })),
          ].map((item) => (
            <button
              type="button"
              key={item.value}
              aria-pressed={index === item.value}
              onClick={() => {
                setIndex(item.value);
                setQuery("");
              }}
              className={`min-h-10 rounded-full px-4 text-sm font-semibold transition ${
                index === item.value
                  ? "bg-[#059669] text-white hover:bg-[#047857]"
                  : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-emerald-500/50"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="relative mb-4">
          <Search
            aria-hidden="true"
            className="absolute start-3.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)]"
            size={18}
          />
          <input
            className={`field-control ps-11 py-2.5 ${query ? "pe-11" : "pe-4"}`}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t.searchStocks}
            aria-label={t.searchStocks}
          />
          {query ? (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label={t.clearSearch}
              className="absolute end-3.5 top-1/2 flex size-7 -translate-y-1/2 items-center justify-center rounded-full text-[var(--text-muted)] transition hover:bg-[var(--surface-muted)] hover:text-[var(--text-primary)]"
            >
              <X size={16} aria-hidden="true" />
            </button>
          ) : null}
        </div>

        {loadingStocks ? (
          <div className="surface-card flex min-h-24 items-center justify-center text-sm text-[var(--text-secondary)]">
            {t.loading}
          </div>
        ) : visibleStocks.length ? (
          <div className="grid gap-4 sm:grid-cols-2 sm:gap-5 xl:grid-cols-3">
            {visibleStocks.map((stock) => {
              const isStarred = starredTickers.has(stock.ticker);
              return (
                <article key={stock.ticker} className="surface-card min-w-0 p-5 sm:p-6">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="truncate font-bold text-[var(--text-primary)]">
                        {nameFor(stock)}
                      </h3>
                      <p className="mt-1 text-xs text-[var(--text-muted)]">{stock.ticker}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void toggleStar(stock)}
                      disabled={busyStar === stock.ticker}
                      aria-label={isStarred ? t.removeStar : t.addStar}
                      aria-pressed={isStarred}
                      className={`flex size-10 shrink-0 items-center justify-center rounded-xl border transition ${
                        isStarred
                          ? "border-amber-400/30 bg-amber-400/10 text-amber-500"
                          : "border-[var(--border)] text-[var(--text-muted)] hover:text-amber-500"
                      }`}
                    >
                      {busyStar === stock.ticker ? (
                        <LoaderCircle size={17} className="animate-spin" />
                      ) : (
                        <Star size={18} fill={isStarred ? "currentColor" : "none"} />
                      )}
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => chooseStock(stock)}
                    className="mt-3 min-h-10 text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
                  >
                    {t.useForAdvice}
                  </button>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="surface-card px-5 py-10 text-center text-sm text-[var(--text-secondary)]">
            {t.noSearchResults}
          </div>
        )}
      </section>

      <section className="mb-8">
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-[var(--text-primary)]">{t.starredStocks}</h2>
          {loadingStars ? <LoaderCircle className="animate-spin text-emerald-500" size={18} /> : null}
        </div>
        {starScans.length ? (
          <div className="grid gap-4 sm:grid-cols-2 sm:gap-5 xl:grid-cols-3">
            {starScans.map((stock) => {
              const positive = (stock.daily_change_pct ?? 0) >= 0;
              return (
                <article key={stock.ticker} className="surface-card min-w-0 p-5 sm:p-6">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="truncate font-bold text-[var(--text-primary)]">
                        {nameFor(stock)}
                      </h3>
                      <p className="mt-1 text-xs text-[var(--text-muted)]">{stock.ticker}</p>
                    </div>
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-bold ${
                        stock.status === "BUY"
                          ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                          : stock.status === "SELL"
                            ? "bg-rose-500/10 text-rose-700 dark:text-rose-300"
                            : "bg-[var(--surface-muted)] text-[var(--text-secondary)]"
                      }`}
                    >
                      {statusLabel(stock.status, language)}
                    </span>
                  </div>
                  <div className="mt-4 flex items-end justify-between gap-2">
                    <div>
                      <p className="text-xs text-[var(--text-muted)]">{t.currentPrice}</p>
                      <p className="mt-1 text-lg font-bold text-[var(--text-primary)]">
                        {stock.current_price_egp == null
                          ? t.noData
                          : `${formatMoney(stock.current_price_egp, language)} ${t.egp}`}
                      </p>
                    </div>
                    {stock.daily_change_pct != null ? (
                      <p
                        className={`inline-flex items-center gap-1 text-sm font-semibold ${
                          positive
                            ? "text-emerald-600 dark:text-emerald-400"
                            : "text-rose-600 dark:text-rose-400"
                        }`}
                      >
                        {positive ? <ArrowUpRight size={15} /> : <ArrowDownRight size={15} />}
                        {formatPercent(stock.daily_change_pct, language)}
                      </p>
                    ) : null}
                  </div>
                  <button
                    type="button"
                    onClick={() => chooseStock(stock)}
                    className="mt-3 min-h-10 text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
                  >
                    {t.useForAdvice}
                  </button>
                </article>
              );
            })}
          </div>
        ) : !loadingStars ? (
          <div className="surface-card px-5 py-8 text-center text-sm text-[var(--text-secondary)]">
            {t.noStarred}
          </div>
        ) : null}
      </section>

      <section id="advisor-panel" className="scroll-mt-36">
        <PageTitle title={t.adviceTitle} description={t.adviceDescription} />
        <div className="space-y-5">
          {!ticker ? (
            <div className="surface-card p-5 text-sm leading-relaxed text-[var(--text-secondary)] sm:p-6">
              {t.noStockSelected}
            </div>
          ) : (
          <>
            <article className="surface-card min-w-0 p-5 sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0">
                <p className="text-sm font-semibold text-emerald-700 dark:text-emerald-400">
                  {t.marketEntryTitle}
                </p>
                <h2 className="mt-1 truncate text-xl font-bold text-[var(--text-primary)]">
                  {selectedStock ? nameFor(selectedStock) : ticker}
                </h2>
                <p className="mt-1 text-sm text-[var(--text-muted)]">{ticker}</p>
                <p className="mt-2 text-sm text-[var(--text-secondary)]">
                  {t.marketEntryDescription}
                </p>
              </div>
              {marketEntry ? (
                <span
                  className={`rounded-full px-4 py-2 text-sm font-bold ${
                    marketEntry.direction === "BUY"
                      ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                      : marketEntry.direction === "SELL"
                        ? "bg-rose-500/10 text-rose-700 dark:text-rose-300"
                        : "bg-[var(--surface-muted)] text-[var(--text-secondary)]"
                  }`}
                >
                  {statusLabel(marketEntry.direction, language)}
                </span>
              ) : null}
            </div>

            <div className="mt-5 grid gap-4 sm:grid-cols-2 sm:gap-5">
              <Metric
                label={t.currentPrice}
                value={
                  (marketEntry?.last_close ?? latestCandle?.close) == null
                    ? t.noData
                    : `${formatMoney(marketEntry?.last_close ?? latestCandle?.close ?? 0, language)} ${t.egp}`
                }
              />
              <Metric
                label={t.dailyChange}
                value={
                  dailyChange == null
                    ? t.noData
                    : formatPercent(dailyChange, language)
                }
                tone={
                  dailyChange == null
                    ? "neutral"
                    : marketPricePositive
                      ? "positive"
                      : "negative"
                }
              />
            </div>

            {loadingMarketEntry ? (
              <div className="mt-5 flex min-h-14 items-center gap-2 text-sm text-[var(--text-secondary)]">
                <LoaderCircle className="animate-spin text-emerald-500" size={18} />
                {t.loading}
              </div>
            ) : marketEntry ? (
              <>
                <div className="mt-5 rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] p-4 sm:p-5">
                  <p className="font-semibold text-[var(--text-primary)]">{marketReason}</p>
                  <p className="mt-2 text-sm text-[var(--text-secondary)]">
                    {t.volumeConfirmation}: {volumeState}
                  </p>
                </div>
                {marketEntry.warning_banners.length ? (
                  <div className="mt-4 flex items-start gap-3 rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 dark:text-rose-300">
                    <ShieldAlert className="mt-0.5 shrink-0" size={18} />
                    <span>{t.highRisk}</span>
                  </div>
                ) : null}
                <div className="mt-4 grid gap-4 sm:grid-cols-2 sm:gap-5">
                  <Metric
                    label={t.support}
                    value={
                      chartData?.nearest_supports[0]
                        ? `${formatMoney(chartData.nearest_supports[0].price, language)} ${t.egp}`
                        : t.noData
                    }
                  />
                  <Metric
                    label={t.resistance}
                    value={
                      chartData?.nearest_resistances[0]
                        ? `${formatMoney(chartData.nearest_resistances[0].price, language)} ${t.egp}`
                        : t.noData
                    }
                  />
                </div>
                <button
                  type="button"
                  aria-expanded={chartOpen}
                  onClick={() => void toggleDetails()}
                  className="mt-5 flex min-h-11 w-full items-center justify-between rounded-xl border border-[var(--border)] px-4 text-sm font-semibold text-[var(--text-primary)] transition hover:border-emerald-500/50"
                >
                  {chartOpen ? t.hideChart : t.showChart}
                  <ChevronDown
                    size={17}
                    className={`transition-transform ${chartOpen ? "rotate-180" : ""}`}
                  />
                </button>
                {chartOpen ? (
                  <div className="mt-4">
                    {loadingChart ? (
                      <div className="surface-card flex h-[350px] items-center justify-center text-sm text-[var(--text-secondary)]">
                        {t.chartLoading}
                      </div>
                    ) : chartData ? (
                      <MarketChart
                        data={chartData}
                        language={language}
                        theme={theme}
                        kind="price"
                        ariaLabel={t.priceVolume}
                        supportLabel={t.support}
                        resistanceLabel={t.resistance}
                      />
                    ) : (
                      <Notice>{t.noChartData}</Notice>
                    )}
                  </div>
                ) : null}
              </>
            ) : (
              <p className="mt-5 text-sm text-[var(--text-secondary)]">{t.noMarketSignal}</p>
            )}
          </article>

          <section className="surface-card p-5 sm:p-6">
            <button
              type="button"
              aria-expanded={holdingSectionOpen}
              onClick={() => setHoldingSectionOpen((open) => !open)}
              className="flex min-h-11 w-full items-center justify-between gap-3 text-start font-bold text-[var(--text-primary)]"
            >
              {t.alreadyHolding}
              <ChevronDown
                size={18}
                className={`shrink-0 transition-transform ${holdingSectionOpen ? "rotate-180" : ""}`}
              />
            </button>
            <p className="mt-2 text-sm text-[var(--text-secondary)]">
              {t.holdingInputDescription}
            </p>
            {holdingSectionOpen ? (
              <form onSubmit={getAdvice} className="mt-5 space-y-4">
                <StockSearchInput
                  stocks={stocks}
                  value={ticker}
                  language={language}
                  label={t.company}
                  disabled={loadingStocks}
                  onChange={(selectedTicker) => {
                    setTicker(selectedTicker);
                    setEntryPrice("");
                    setAdvice(null);
                    setChartOpen(false);
                    setSaved(false);
                  }}
                />
                <div className="grid gap-4 sm:grid-cols-2 sm:gap-5">
                  <label className="block">
                    <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">
                      {t.entryPrice} ({t.egp})
                    </span>
                    <input
                      className="field-control"
                      type="number"
                      min="0.01"
                      step="0.01"
                      required
                      value={entryPrice}
                      onChange={(event) => setEntryPrice(event.target.value)}
                    />
                  </label>
                  <label className="block">
                    <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">
                      {t.quantity}
                    </span>
                    <input
                      className="field-control"
                      type="number"
                      min="0.01"
                      step="any"
                      required
                      value={quantity}
                      onChange={(event) => setQuantity(event.target.value)}
                    />
                  </label>
                </div>
                <button
                  type="submit"
                  disabled={loadingAdvice || loadingStocks}
                  className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#059669] px-4 font-semibold text-white transition hover:bg-[#047857] disabled:cursor-wait disabled:opacity-60"
                >
                  {loadingAdvice ? (
                    <LoaderCircle className="animate-spin" size={18} />
                  ) : (
                    <Sparkles size={18} />
                  )}
                  {t.getAdvice}
                </button>
              </form>
            ) : null}

            {advice ? (
              <article className="mt-5 rounded-xl border border-[var(--border)] p-5 sm:p-6">
                <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                  <div className="min-w-0">
                    <p className="truncate text-sm text-[var(--text-secondary)]">
                      {selectedStock ? nameFor(selectedStock) : advice.ticker}
                    </p>
                    <h3 className="mt-1 text-lg font-bold text-[var(--text-primary)]">
                      {advice.ticker}
                    </h3>
                    <p className="mt-3 inline-flex items-center gap-2 rounded-full bg-emerald-500/10 px-3 py-1.5 text-sm font-bold text-emerald-700 dark:text-emerald-300">
                      <Sparkles size={15} />
                      {recommendationLabel(advice.action_code, language)}
                    </p>
                  </div>
                  <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface-muted)] px-4 py-3">
                    <p className="text-xs font-semibold text-[var(--text-secondary)]">
                      {t.netPnl}
                    </p>
                    <p
                      className={`mt-1 flex items-center gap-1 text-2xl font-bold ${
                        advice.net_pnl_pct >= 0
                          ? "text-emerald-600 dark:text-emerald-400"
                          : "text-rose-600 dark:text-rose-400"
                      }`}
                    >
                      {advice.net_pnl_pct >= 0 ? (
                        <ArrowUpRight size={19} />
                      ) : (
                        <ArrowDownRight size={19} />
                      )}
                      {formatPercent(advice.net_pnl_pct, language)}
                    </p>
                  </div>
                </div>
                {advice.warning_banners.length > 0 ? (
                  <div className="mt-5 flex items-start gap-3 rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-sm text-rose-700 dark:text-rose-300">
                    <ShieldAlert className="mt-0.5 shrink-0" size={18} />
                    <span>{t.highRisk}</span>
                  </div>
                ) : null}
                <div className="mt-5 grid gap-4 sm:grid-cols-2 sm:gap-5">
                  <Metric
                    label={t.trailingStop}
                    value={
                      advice.suggested_trailing_stop == null
                        ? t.noData
                        : `${formatMoney(advice.suggested_trailing_stop, language)} ${t.egp}`
                    }
                  />
                  <Metric
                    label={t.nextTarget}
                    value={
                      advice.next_resistance_target == null
                        ? t.noData
                        : `${formatMoney(advice.next_resistance_target, language)} ${t.egp}`
                    }
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void savePosition()}
                  disabled={saving}
                  className="mt-5 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#059669] px-4 font-semibold text-white transition hover:bg-[#047857] disabled:cursor-wait disabled:opacity-60"
                >
                  {saving ? (
                    <LoaderCircle size={18} className="animate-spin" />
                  ) : (
                    <Sparkles size={18} />
                  )}
                  {t.savePortfolio}
                </button>
                {saved ? <div className="mt-4"><Notice tone="success">{t.positionSaved}</Notice></div> : null}
              </article>
            ) : null}
            </section>
          </>
          )}
        </div>
      </section>
    </div>
  );
}
