"use client";

import { LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { TEXT, categoryLabel } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import type { ChartData, FlowValue, IndexSummary, Stock } from "@/lib/types";
import { MarketChart } from "./market-charts";
import { StockSearchInput } from "./StockSearchInput";
import { Notice, PageTitle, formatMoney, formatNumber } from "./ui";

const indexLabels: Record<string, { en: string; ar: string }> = {
  EGX30: { en: "EGX 30", ar: "إي جي إكس ٣٠" },
  EGX70: { en: "EGX 70", ar: "إي جي إكس ٧٠" },
  EGX33: { en: "EGX 33", ar: "إي جي إكس ٣٣" },
  EGX100: { en: "EGX 100", ar: "إي جي إكس ١٠٠" },
};

function FlowGroup({
  values,
  language,
}: {
  values: Record<string, FlowValue> | undefined;
  language: "ar" | "en";
}) {
  if (!values || Object.keys(values).length === 0) return null;
  const t = TEXT[language];
  return (
    <div className="space-y-2">
      {Object.entries(values).map(([key, value]) => (
        <div
          key={key}
          className="rounded-xl bg-[var(--surface-muted)] px-3 py-3"
        >
          <p className="text-sm font-semibold text-[var(--text-primary)]">
            {categoryLabel(key, language)}
          </p>
          <div className="mt-3 grid grid-cols-3 gap-3 sm:gap-4">
            <div className="min-w-0">
              <p className="text-[11px] text-[var(--text-muted)]">{t.purchaseAmount}</p>
              <p className="mt-1 break-words text-xs font-semibold text-[var(--text-primary)]">
                {formatMoney(value.buy, language)} {t.egp}
              </p>
            </div>
            <div className="min-w-0">
              <p className="text-[11px] text-[var(--text-muted)]">{t.saleAmount}</p>
              <p className="mt-1 break-words text-xs font-semibold text-[var(--text-primary)]">
                {formatMoney(value.sell, language)} {t.egp}
              </p>
            </div>
            <div className="min-w-0">
              <p className="text-[11px] text-[var(--text-muted)]">{t.netFlow}</p>
              <p className={`mt-1 break-words text-xs font-bold ${
                value.net >= 0
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-rose-600 dark:text-rose-400"
              }`}>
                {formatMoney(value.net, language)} {t.egp}
              </p>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export default function ProChartsPage() {
  const { language, theme, refreshCount } = useAppSettings();
  const t = TEXT[language];
  const [summary, setSummary] = useState<IndexSummary | null>(null);
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [ticker, setTicker] = useState("TMGH.CA");
  const [chartData, setChartData] = useState<ChartData | null>(null);
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [loadingStocks, setLoadingStocks] = useState(true);
  const [loadingChart, setLoadingChart] = useState(true);
  const [summaryError, setSummaryError] = useState(false);
  const [stocksError, setStocksError] = useState(false);
  const [chartError, setChartError] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    let active = true;
    const refresh = refreshCount ? "?refresh=true" : "";
    void apiFetch<IndexSummary>(`/indices/summary${refresh}`)
      .then((indexData) => {
        if (!active) return;
        setSummary(indexData);
        setSummaryError(false);
      })
      .catch(() => {
        if (active) setSummaryError(true);
      })
      .finally(() => {
        if (active) setLoadingSummary(false);
      });
    return () => {
      active = false;
    };
  }, [refreshCount, retryCount]);

  useEffect(() => {
    let active = true;
    const refresh = refreshCount ? "&refresh=true" : "";
    void apiFetch<Stock[]>(`/stocks?index=EGX100${refresh}`)
      .then((stockData) => {
        if (!active) return;
        setStocks(stockData);
        setStocksError(false);
        if (stockData.length) {
          setTicker((current) =>
            stockData.some((stock) => stock.ticker === current) ? current : stockData[0].ticker,
          );
        }
      })
      .catch(() => {
        if (active) {
          setStocksError(true);
        }
      })
      .finally(() => {
        if (active) setLoadingStocks(false);
      });
    return () => {
      active = false;
    };
  }, [refreshCount, retryCount]);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({ ticker, levels: "nearest" });
    if (refreshCount) params.set("refresh", "true");
    void apiFetch<ChartData>(`/chart-data?${params}`)
      .then((data) => {
        if (active) {
          setChartData(data);
          setChartError(false);
        }
      })
      .catch(() => {
        if (active) setChartError(true);
      })
      .finally(() => {
        if (active) setLoadingChart(false);
      });
    return () => {
      active = false;
    };
  }, [refreshCount, retryCount, ticker]);

  const flows = summary?.flows;
  const investorTypes = flows?.investor_types;
  const nationalities = flows?.nationality;
  const hasFlowRows =
    Object.keys(investorTypes ?? {}).length + Object.keys(nationalities ?? {}).length > 0;
  const hasLoadError = summaryError || stocksError || chartError;

  function retryFailedLoads() {
    setSummaryError(false);
    setStocksError(false);
    setChartError(false);
    setLoadingSummary(summary === null);
    setLoadingStocks(stocks.length === 0);
    setLoadingChart(chartData === null);
    setRetryCount((count) => count + 1);
  }

  return (
    <div>
      <PageTitle
        title={t.chartTitle}
        description={t.chartDescription}
        eyebrow={t.analystMode}
      />
      {hasLoadError ? (
        <div
          role="alert"
          className="surface-card mb-5 flex flex-wrap items-center justify-between gap-3 border-rose-500/30 bg-rose-500/5 p-4"
        >
          <p className="text-sm text-rose-700 dark:text-rose-300">{t.error}</p>
          <button
            type="button"
            onClick={retryFailedLoads}
            className="inline-flex min-h-10 items-center gap-2 rounded-xl bg-[#059669] px-4 text-sm font-semibold text-white transition hover:bg-[#047857]"
          >
            {t.retry}
          </button>
        </div>
      ) : null}

      <section className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-lg font-bold text-[var(--text-primary)]">{t.priceVolume}</h2>
        <div className="w-full min-w-56 sm:w-80">
          <StockSearchInput
            stocks={stocks}
            value={ticker}
            onChange={setTicker}
            language={language}
            label={t.chooseTicker}
            disabled={loadingStocks || !stocks.length}
          />
        </div>
      </section>
      <section className="mb-6">
        <h2 className="mb-4 text-lg font-bold text-[var(--text-primary)]">{t.marketBreadth}</h2>
        {loadingSummary ? (
          <div className="surface-card flex min-h-28 items-center justify-center">
            <LoaderCircle className="animate-spin text-emerald-500" size={20} />
          </div>
        ) : summary?.indices.length ? (
          <div className="grid gap-4 sm:grid-cols-2 sm:gap-5 xl:grid-cols-4">
            {summary.indices.map((item) => {
              const total = Math.max(item.total, 1);
              return (
                <article key={item.index} className="surface-card p-5 sm:p-6">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-bold text-[var(--text-primary)]">
                      {indexLabels[item.index]?.[language] ?? item.index}
                    </h3>
                    <span className="text-xs text-[var(--text-muted)]">
                      {formatNumber(item.total, language)}
                    </span>
                  </div>
                  <div className="mt-4 flex h-2 overflow-hidden rounded-full bg-[var(--surface-muted)]">
                    <span className="bg-emerald-500" style={{ width: `${(item.advancers / total) * 100}%` }} />
                    <span className="bg-rose-500" style={{ width: `${(item.decliners / total) * 100}%` }} />
                    <span className="bg-zinc-400" style={{ width: `${(item.unchanged / total) * 100}%` }} />
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-xs sm:gap-3">
                    <span className="text-emerald-700 dark:text-emerald-400">
                      {t.advancers}: {formatNumber(item.advancers, language)}
                    </span>
                    <span className="text-rose-700 dark:text-rose-400">
                      {t.decliners}: {formatNumber(item.decliners, language)}
                    </span>
                    <span className="text-[var(--text-muted)]">
                      {t.unchanged}: {formatNumber(item.unchanged, language)}
                    </span>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <Notice>{t.apiUnavailable}</Notice>
        )}
      </section>

      <section className="surface-card mb-7 p-5 sm:p-6">
        <h2 className="mb-4 text-lg font-bold text-[var(--text-primary)]">{t.marketFlows}</h2>
        {flows?.available === false || !hasFlowRows ? (
          <div className="rounded-xl border border-rose-500/20 bg-rose-500/5 px-4 py-4 text-sm text-rose-700 dark:text-rose-300">
            {t.unavailableFlows}
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <p className="text-xs font-bold uppercase tracking-wide text-[var(--text-muted)]">
                {t.institutions} · {t.individuals}
              </p>
              <FlowGroup values={investorTypes} language={language} />
            </div>
            <div className="space-y-2">
              <p className="text-xs font-bold uppercase tracking-wide text-[var(--text-muted)]">
                {t.egyptians} · {t.arabs} · {t.foreigners}
              </p>
              <FlowGroup values={nationalities} language={language} />
            </div>
          </div>
        )}
      </section>

      {loadingChart && !chartData ? (
        <div className="surface-card flex h-80 items-center justify-center text-sm text-[var(--text-secondary)]">
          {t.chartLoading}
        </div>
      ) : chartData ? (
        <div className="grid gap-4">
          <article className="surface-card min-w-0 p-5 sm:p-6">
            <h3 className="mb-3 text-sm font-bold text-[var(--text-primary)]">{t.priceVolume}</h3>
            <MarketChart
              data={chartData}
              language={language}
              theme={theme}
              kind="price"
              ariaLabel={t.priceVolume}
              supportLabel={t.support}
              resistanceLabel={t.resistance}
            />
          </article>
          <div className="grid gap-4 lg:grid-cols-2">
            <article className="surface-card min-w-0 p-5 sm:p-6">
              <h3 className="mb-3 text-sm font-bold text-[var(--text-primary)]">{t.rsiChart}</h3>
              <MarketChart
                data={chartData}
                language={language}
                theme={theme}
                kind="rsi"
                ariaLabel={t.rsiChart}
                supportLabel=""
                resistanceLabel=""
              />
            </article>
            <article className="surface-card min-w-0 p-5 sm:p-6">
              <h3 className="mb-3 text-sm font-bold text-[var(--text-primary)]">{t.relativeChart}</h3>
              <MarketChart
                data={chartData}
                language={language}
                theme={theme}
                kind="relative"
                ariaLabel={t.relativeChart}
                supportLabel=""
                resistanceLabel=""
              />
            </article>
          </div>
        </div>
      ) : (
        <div className="surface-card px-5 py-10 text-center text-sm text-[var(--text-secondary)]">
          {t.noChartData}
        </div>
      )}
    </div>
  );
}
