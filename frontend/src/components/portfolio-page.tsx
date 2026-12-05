"use client";

import {
  ArrowDownRight,
  ArrowUpRight,
  LoaderCircle,
  Plus,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "@/lib/api";
import { TEXT, sectorLabel } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import type { IndexCode, PaperTrade, Portfolio, Stock } from "@/lib/types";
import { Metric, Notice, PageTitle, formatMoney, formatPercent } from "./ui";

const indexes: IndexCode[] = ["EGX30", "EGX70", "EGX33", "EGX100"];

export default function PortfolioPage() {
  const { language, refreshCount } = useAppSettings();
  const t = TEXT[language];
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [ticker, setTicker] = useState("TMGH.CA");
  const [entryPrice, setEntryPrice] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [closingTrade, setClosingTrade] = useState<number | null>(null);
  const [error, setError] = useState(false);
  const [success, setSuccess] = useState("");

  const loadPortfolio = useCallback(async () => {
    try {
      const result = await apiFetch<Portfolio>("/portfolio");
      setPortfolio(result);
      setError(false);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    void apiFetch<Portfolio>("/portfolio")
      .then((result) => {
        if (active) {
          setPortfolio(result);
          setError(false);
        }
      })
      .catch(() => {
        if (active) setError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshCount]);

  useEffect(() => {
    let active = true;
    void Promise.all(indexes.map((item) => apiFetch<Stock[]>(`/stocks?index=${item}`)))
      .then((pages) => {
        if (!active) return;
        const distinct = new Map<string, Stock>();
        pages.flat().forEach((stock) => distinct.set(stock.ticker, stock));
        const list = [...distinct.values()].sort((a, b) => a.ticker.localeCompare(b.ticker));
        setStocks(list);
        if (list.length) {
          setTicker((current) =>
            list.some((stock) => stock.ticker === current) ? current : list[0].ticker,
          );
        }
      })
      .catch(() => {
        if (active) setError(true);
      });
    return () => {
      active = false;
    };
  }, [refreshCount]);

  async function addPosition(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const price = Number(entryPrice);
    const amount = Number(quantity);
    if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(amount) || amount <= 0) return;
    setSubmitting(true);
    setError(false);
    setSuccess("");
    try {
      await apiFetch<PaperTrade>("/portfolio", {
        method: "POST",
        body: JSON.stringify({ ticker, quantity: amount, entry_price: price }),
      });
      setEntryPrice("");
      setSuccess(t.positionAdded);
      await loadPortfolio();
    } catch {
      setError(true);
    } finally {
      setSubmitting(false);
    }
  }

  async function closePosition(tradeId: number | null) {
    if (tradeId == null) return;
    setClosingTrade(tradeId);
    setError(false);
    setSuccess("");
    try {
      await apiFetch<PaperTrade>(`/portfolio/${tradeId}/close`, {
        method: "PATCH",
        body: JSON.stringify({}),
      });
      setSuccess(t.positionClosed);
      await loadPortfolio();
    } catch {
      setError(true);
    } finally {
      setClosingTrade(null);
    }
  }

  const positive = (portfolio?.net_pnl_egp ?? 0) >= 0;

  return (
    <div>
      <PageTitle
        title={t.portfolioTitle}
        description={t.portfolioDescription}
        eyebrow={t.investorMode}
      />
      {error ? <Notice>{t.error}</Notice> : null}
      {success ? <div className="mb-4"><Notice tone="success">{success}</Notice></div> : null}

      <section className="surface-card relative mb-5 overflow-hidden p-5 sm:p-7">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -end-10 -top-20 size-60 rounded-full bg-emerald-500/10 blur-3xl"
        />
        <div className="relative flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm font-semibold text-[var(--text-secondary)]">{t.balance}</p>
            <p className="mt-2 text-3xl font-bold tracking-tight text-[var(--text-primary)] sm:text-4xl">
              {loading || !portfolio
                ? t.noData
                : `${formatMoney(portfolio.total_market_value, language)} ${t.egp}`}
            </p>
          </div>
          <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface-muted)] px-4 py-3">
            <p className="text-xs font-semibold text-[var(--text-secondary)]">{t.totalNetPnl}</p>
            <p
              className={`mt-1 flex items-center gap-1 text-xl font-bold ${
                positive
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-rose-600 dark:text-rose-400"
              }`}
            >
              {positive ? <ArrowUpRight size={18} /> : <ArrowDownRight size={18} />}
              {loading || !portfolio
                ? t.noData
                : `${formatMoney(portfolio.net_pnl_egp, language)} ${t.egp} · ${formatPercent(portfolio.net_pnl_pct, language)}`}
            </p>
          </div>
        </div>
      </section>

      {portfolio ? (
        <div className="mb-7 grid gap-4 sm:grid-cols-2 sm:gap-5">
          <Metric
            label={t.balance}
            value={`${formatMoney(portfolio.total_market_value, language)} ${t.egp}`}
          />
          <Metric
            label={t.costBasis}
            value={`${formatMoney(portfolio.cost_basis, language)} ${t.egp}`}
          />
        </div>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.35fr)_minmax(290px,0.65fr)]">
        <section className="min-w-0">
          <h2 className="mb-4 text-lg font-bold text-[var(--text-primary)]">{t.openPositions}</h2>
          {loading && !portfolio ? (
            <div className="surface-card flex min-h-32 items-center justify-center text-sm text-[var(--text-secondary)]">
              {t.loading}
            </div>
          ) : portfolio?.holdings.length ? (
            <div className="space-y-3">
              {portfolio.holdings.map((holding) => {
                const isPositive = holding.net_pnl_egp >= 0;
                const stockName = language === "ar" ? holding.name_ar : holding.name_en;
                return (
                  <article key={holding.trade_id ?? holding.ticker} className="surface-card min-w-0 p-5 sm:p-6">
                    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                      <div className="min-w-0">
                        <h3 className="truncate font-bold text-[var(--text-primary)]">{stockName}</h3>
                        <p className="mt-1 text-xs text-[var(--text-muted)]">
                          {holding.ticker} · {formatMoney(holding.quantity, language)} {t.quantity}
                        </p>
                        <p className="mt-1 text-xs text-[var(--text-muted)]">
                          {sectorLabel(holding.sector, language)}
                        </p>
                      </div>
                      <div className="sm:text-end">
                        <p className="text-xs text-[var(--text-muted)]">{t.currentPrice}</p>
                        <p className="mt-1 font-bold text-[var(--text-primary)]">
                          {formatMoney(holding.current_price, language)} {t.egp}
                        </p>
                      </div>
                    </div>
                    <div className="mt-4 grid grid-cols-2 gap-4 rounded-xl bg-[var(--surface-muted)] p-4 sm:grid-cols-3 sm:p-5">
                      <div>
                        <p className="text-xs text-[var(--text-muted)]">{t.balance}</p>
                        <p className="mt-1 text-sm font-bold text-[var(--text-primary)]">
                          {formatMoney(holding.market_value, language)} {t.egp}
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-[var(--text-muted)]">{t.netPnl}</p>
                        <p className={`mt-1 text-sm font-bold ${isPositive ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {formatMoney(holding.net_pnl_egp, language)} {t.egp}
                        </p>
                      </div>
                      <div className="col-span-2 sm:col-span-1">
                        <p className="text-xs text-[var(--text-muted)]">{t.dailyChange}</p>
                        <p className={`mt-1 text-sm font-bold ${isPositive ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                          {formatPercent(holding.net_pnl_pct, language)}
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void closePosition(holding.trade_id)}
                      disabled={closingTrade === holding.trade_id || holding.trade_id == null}
                      className="mt-4 inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border border-rose-500/25 bg-rose-500/5 px-4 text-sm font-bold text-rose-600 transition hover:bg-rose-500/10 disabled:cursor-wait disabled:opacity-60 sm:w-auto dark:text-rose-400"
                    >
                      {closingTrade === holding.trade_id ? (
                        <LoaderCircle className="animate-spin" size={16} />
                      ) : (
                        <X size={16} />
                      )}
                      {t.close}
                    </button>
                  </article>
                );
              })}
            </div>
          ) : (
            <div className="surface-card px-5 py-10 text-center text-sm leading-6 text-[var(--text-secondary)]">
              {t.noPositions}
            </div>
          )}
        </section>

        <form onSubmit={addPosition} className="surface-card h-fit space-y-4 p-5">
          <h2 className="text-lg font-bold text-[var(--text-primary)]">{t.addPosition}</h2>
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">{t.company}</span>
            <select
              className="field-control"
              value={ticker}
              onChange={(event) => setTicker(event.target.value)}
              disabled={!stocks.length}
            >
              {stocks.map((stock) => (
                <option key={stock.ticker} value={stock.ticker}>
                  {language === "ar" ? stock.name_ar : stock.name_en} · {stock.ticker}
                </option>
              ))}
            </select>
          </label>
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
            <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">{t.quantity}</span>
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
          <button
            type="submit"
            disabled={submitting || !stocks.length}
            className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 font-bold text-white transition hover:bg-emerald-600 disabled:cursor-wait disabled:opacity-60"
          >
            {submitting ? <LoaderCircle className="animate-spin" size={17} /> : <Plus size={17} />}
            {t.add}
          </button>
        </form>
      </div>
    </div>
  );
}
