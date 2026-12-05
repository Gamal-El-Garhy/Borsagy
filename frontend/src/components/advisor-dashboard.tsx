"use client";

import {
  ArrowDownRight,
  ArrowUpRight,
  Check,
  ChevronDown,
  LoaderCircle,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import MarketChart from "@/components/market-chart";
import { apiFetch } from "@/lib/api";
import {
  COPY,
  adviceName,
  guidanceText,
} from "@/lib/i18n";
import type {
  Advice,
  ChartData,
  Language,
  PaperTrade,
  Stock,
} from "@/lib/types";
import { ErrorNotice, SectionHeading, formatMoney, formatPercent } from "./shared";

export default function AdvisorDashboard({
  language,
  refreshKey,
}: {
  language: Language;
  refreshKey: number;
}) {
  const copy = COPY[language];
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [ticker, setTicker] = useState("TMGH.CA");
  const [entryPrice, setEntryPrice] = useState("100");
  const [quantity, setQuantity] = useState("1");
  const [advice, setAdvice] = useState<Advice | null>(null);
  const [chartData, setChartData] = useState<ChartData | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [loadingStocks, setLoadingStocks] = useState(true);
  const [loadingAdvice, setLoadingAdvice] = useState(false);
  const [loadingChart, setLoadingChart] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState(false);
  const lastRefresh = useRef(0);

  useEffect(() => {
    let active = true;
    void apiFetch<Stock[]>("/stocks")
      .then((data) => {
        if (active) setStocks(data);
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

  useEffect(() => {
    if (lastRefresh.current === refreshKey) return;
    lastRefresh.current = refreshKey;
    if (!advice) return;
    const price = Number(entryPrice);
    if (!Number.isFinite(price) || price <= 0) return;
    void apiFetch<Advice>("/advise", {
      method: "POST",
      body: JSON.stringify({ ticker: advice.ticker, entry_price: price }),
    })
      .then((result) => {
        setAdvice(result);
        setChartData(null);
        setError(false);
      })
      .catch(() => setError(true))
  }, [advice, entryPrice, refreshKey]);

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
      setChartData(null);
    } catch {
      setError(true);
    } finally {
      setLoadingAdvice(false);
    }
  }

  async function showDetails() {
    const opening = !detailsOpen;
    setDetailsOpen(opening);
    if (!opening || chartData) return;
    setLoadingChart(true);
    try {
      const query = new URLSearchParams({ ticker, levels: "nearest" });
      setChartData(await apiFetch<ChartData>(`/chart-data?${query}`));
    } catch {
      setError(true);
    } finally {
      setLoadingChart(false);
    }
  }

  async function savePosition() {
    const positionQuantity = Number(quantity);
    const price = Number(entryPrice);
    if (
      !advice ||
      !Number.isFinite(positionQuantity) ||
      positionQuantity <= 0 ||
      !Number.isFinite(price) ||
      price <= 0
    ) {
      return;
    }
    setSaving(true);
    setError(false);
    try {
      await apiFetch<PaperTrade>("/portfolio", {
        method: "POST",
        body: JSON.stringify({
          ticker: advice.ticker,
          quantity: positionQuantity,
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

  const selectedStock = stocks.find((stock) => stock.ticker === ticker);
  const positive = advice ? advice.net_pnl_pct >= 0 : false;

  return (
    <section>
      <SectionHeading
        eyebrow={copy.investorMode}
        title={copy.advisorTitle}
        description={copy.advisorDescription}
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(280px,0.82fr)_minmax(0,1.5fr)]">
        <form
          onSubmit={getAdvice}
          className="surface-card h-fit space-y-5 p-5 sm:p-6"
        >
          <label className="block">
            <span className="mb-2 block text-sm font-medium text-slate-200">
              {copy.company}
            </span>
            <select
              className="field-control"
              value={ticker}
              onChange={(event) => {
                setTicker(event.target.value);
                setAdvice(null);
                setChartData(null);
                setSaved(false);
              }}
              disabled={loadingStocks}
            >
              {stocks.map((stock) => (
                <option key={stock.ticker} value={stock.ticker}>
                  {language === "ar" ? stock.name_ar : stock.name_en} · {stock.ticker}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="mb-2 block text-sm font-medium text-slate-200">
              {copy.entryPrice} ({copy.egp})
            </span>
            <input
              className="field-control"
              type="number"
              min="0.01"
              step="0.01"
              value={entryPrice}
              onChange={(event) => setEntryPrice(event.target.value)}
              required
            />
          </label>

          <label className="block">
            <span className="mb-2 block text-sm font-medium text-slate-200">
              {copy.quantity}
            </span>
            <input
              className="field-control"
              type="number"
              min="0.01"
              step="any"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              required
            />
          </label>

          <button
            type="submit"
            disabled={loadingStocks || loadingAdvice || stocks.length === 0}
            className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-blue-500 px-5 font-semibold text-white transition hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loadingAdvice ? (
              <LoaderCircle aria-hidden="true" className="animate-spin" size={18} />
            ) : (
              <Sparkles aria-hidden="true" size={18} />
            )}
            {loadingAdvice ? copy.loading : copy.getAdvice}
          </button>
        </form>

        <div className="min-w-0">
          {error ? <ErrorNotice>{copy.requestError}</ErrorNotice> : null}
          {advice ? (
            <div className="surface-card p-5 sm:p-7">
              <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <p className="text-sm text-slate-400">
                    {selectedStock
                      ? language === "ar"
                        ? selectedStock.name_ar
                        : selectedStock.name_en
                      : advice.ticker}
                  </p>
                  <h3 className="mt-1 text-lg font-bold text-white">
                    {advice.ticker}
                  </h3>
                  <p className="mt-3 inline-flex items-center gap-2 rounded-full border border-blue-300/20 bg-blue-400/10 px-3 py-1.5 text-sm font-semibold text-blue-200">
                    <Sparkles aria-hidden="true" size={15} />
                    {adviceName(advice.action_code, language)}
                  </p>
                </div>
                <div
                  className={`rounded-2xl border px-4 py-3 ${
                    positive
                      ? "border-emerald-300/20 bg-emerald-400/10"
                      : "border-rose-300/20 bg-rose-400/10"
                  }`}
                >
                  <p className="text-xs font-medium text-slate-300">{copy.netPnl}</p>
                  <p
                    className={`mt-1 flex items-center gap-1 text-2xl font-bold ${
                      positive ? "text-emerald-300" : "text-rose-300"
                    }`}
                  >
                    {positive ? (
                      <ArrowUpRight aria-hidden="true" size={20} />
                    ) : (
                      <ArrowDownRight aria-hidden="true" size={20} />
                    )}
                    {formatPercent(advice.net_pnl_pct, language)}
                  </p>
                </div>
              </div>

              {advice.warning_banners.length > 0 ? (
                <div className="mt-5 flex items-start gap-3 rounded-xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm leading-6 text-rose-100">
                  <ShieldAlert
                    aria-hidden="true"
                    className="mt-0.5 shrink-0 text-rose-300"
                    size={18}
                  />
                  <span>{copy.riskBanner}</span>
                </div>
              ) : null}

              <div className="mt-6 grid grid-cols-2 gap-3">
                <div className="rounded-xl border border-[#232836] bg-[#10141c] p-4">
                  <p className="text-xs text-slate-400">{copy.trailingStop}</p>
                  <p className="mt-2 text-lg font-semibold text-slate-100">
                    {advice.suggested_trailing_stop == null
                      ? "—"
                      : `${formatMoney(advice.suggested_trailing_stop, language)} ${copy.egp}`}
                  </p>
                </div>
                <div className="rounded-xl border border-[#232836] bg-[#10141c] p-4">
                  <p className="text-xs text-slate-400">{copy.nextTarget}</p>
                  <p className="mt-2 text-lg font-semibold text-slate-100">
                    {advice.next_resistance_target == null
                      ? "—"
                      : `${formatMoney(advice.next_resistance_target, language)} ${copy.egp}`}
                  </p>
                </div>
              </div>

              <div className="mt-5 rounded-xl bg-[#10141c] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  {copy.guidance}
                </p>
                <p className="mt-2 text-sm leading-6 text-slate-200">
                  {guidanceText(advice.action_code, language)}
                </p>
              </div>

              <button
                type="button"
                aria-expanded={detailsOpen}
                onClick={() => void showDetails()}
                className="mt-5 inline-flex min-h-11 w-full items-center justify-between gap-3 rounded-xl border border-[#303747] px-4 text-sm font-semibold text-slate-100 transition hover:border-slate-500 hover:bg-[#191f2a]"
              >
                {detailsOpen ? copy.hideDetails : copy.showDetails}
                <ChevronDown
                  aria-hidden="true"
                  size={17}
                  className={`transition-transform ${detailsOpen ? "rotate-180" : ""}`}
                />
              </button>
              {detailsOpen ? (
                <div className="mt-4">
                  {loadingChart ? (
                    <div className="flex h-[330px] items-center justify-center rounded-xl border border-[#232836] bg-[#141821] text-sm text-slate-400">
                      {copy.loading}
                    </div>
                  ) : chartData ? (
                    <MarketChart
                      data={chartData}
                      copy={copy}
                      language={language}
                    />
                  ) : (
                    <div className="rounded-xl border border-[#232836] bg-[#141821] p-4 text-sm text-slate-400">
                      {copy.chartUnavailable}
                    </div>
                  )}
                  <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-400">
                    <span>
                      {copy.support}:{" "}
                      {advice.nearest_support == null
                        ? "—"
                        : `${formatMoney(advice.nearest_support, language)} ${copy.egp}`}
                    </span>
                    <span>
                      {copy.resistance}:{" "}
                      {advice.nearest_resistance == null
                        ? "—"
                        : `${formatMoney(advice.nearest_resistance, language)} ${copy.egp}`}
                    </span>
                  </div>
                </div>
              ) : null}

              <div className="mt-5 flex flex-col gap-3 sm:flex-row">
                <button
                  type="button"
                  onClick={() => void savePosition()}
                  disabled={saving}
                  className="inline-flex min-h-12 flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-500 px-5 font-semibold text-[#04130e] transition hover:bg-emerald-400 disabled:cursor-wait disabled:opacity-60"
                >
                  {saving ? (
                    <LoaderCircle aria-hidden="true" className="animate-spin" size={18} />
                  ) : (
                    <Check aria-hidden="true" size={18} />
                  )}
                  {saving ? copy.saving : copy.savePortfolio}
                </button>
              </div>
              {saved ? (
                <p role="status" className="mt-3 text-sm text-emerald-300">
                  {copy.saved}
                </p>
              ) : null}
            </div>
          ) : (
            <div className="surface-card flex min-h-64 flex-col items-center justify-center px-6 py-10 text-center">
              <div className="flex size-14 items-center justify-center rounded-2xl bg-blue-500/10 text-blue-300">
                <Sparkles aria-hidden="true" size={24} />
              </div>
              <p className="mt-4 max-w-md text-sm leading-6 text-slate-400">
                {loadingAdvice ? copy.loading : copy.advisorDescription}
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
