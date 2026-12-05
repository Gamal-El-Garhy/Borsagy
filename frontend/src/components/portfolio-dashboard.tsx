"use client";

import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Download,
  FileSpreadsheet,
  FileUp,
  LoaderCircle,
  Printer,
  Plus,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { API_BASE_URL, apiFetch } from "@/lib/api";
import { COPY, sectorName, warningText } from "@/lib/i18n";
import type { Language, PaperTrade, Portfolio, Stock } from "@/lib/types";
import {
  ErrorNotice,
  MetricCard,
  SectionHeading,
  formatMoney,
  formatPercent,
} from "./shared";

export default function PortfolioDashboard({
  language,
  refreshKey,
}: {
  language: Language;
  refreshKey: number;
}) {
  const copy = COPY[language];
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [ticker, setTicker] = useState("TMGH.CA");
  const [entryPrice, setEntryPrice] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [closingTrade, setClosingTrade] = useState<number | null>(null);
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState(false);

  const loadPortfolio = useCallback(async () => {
    setLoading(true);
    setError(false);
    try {
      setPortfolio(await apiFetch<Portfolio>("/portfolio"));
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    void apiFetch<Portfolio>("/portfolio")
      .then((data) => {
        if (active) {
          setPortfolio(data);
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
  }, [refreshKey]);

  useEffect(() => {
    let active = true;
    void apiFetch<Stock[]>("/stocks")
      .then((data) => {
        if (active) {
          setStocks(data);
          if (data.length > 0) setTicker(data[0].ticker);
        }
      })
      .catch(() => {
        if (active) setError(true);
      });
    return () => {
      active = false;
    };
  }, []);

  async function addPosition(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const price = Number(entryPrice);
    const amount = Number(quantity);
    if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(amount) || amount <= 0) {
      return;
    }
    setSubmitting(true);
    setError(false);
    try {
      await apiFetch<PaperTrade>("/portfolio", {
        method: "POST",
        body: JSON.stringify({
          ticker,
          quantity: amount,
          entry_price: price,
        }),
      });
      setEntryPrice("");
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
    try {
      await apiFetch<PaperTrade>(`/portfolio/${tradeId}/close`, {
        method: "PATCH",
        body: JSON.stringify({}),
      });
      await loadPortfolio();
    } catch {
      setError(true);
    } finally {
      setClosingTrade(null);
    }
  }

  async function importFile(file: File | undefined) {
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    setImporting(true);
    setError(false);
    try {
      await apiFetch<PaperTrade[]>("/portfolio/import", {
        method: "POST",
        body: formData,
      });
      await loadPortfolio();
    } catch {
      setError(true);
    } finally {
      setImporting(false);
    }
  }

  const pnlPositive = (portfolio?.net_pnl_egp ?? 0) >= 0;

  return (
    <section className="print-surface">
      <SectionHeading
        eyebrow={copy.investorMode}
        title={copy.portfolioTitle}
        description={copy.portfolioDescription}
      />

      {error ? <ErrorNotice>{copy.requestError}</ErrorNotice> : null}
      <div className="surface-card print-surface relative mb-5 overflow-hidden p-5 sm:p-7">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-14 -top-20 size-64 rounded-full bg-emerald-400/10 blur-3xl"
        />
        <div className="relative flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm font-medium text-slate-400">{copy.balance}</p>
            <p className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-4xl">
              {loading || !portfolio
                ? "—"
                : `${formatMoney(portfolio.total_market_value, language)} ${copy.egp}`}
            </p>
          </div>
          <div
            className={`rounded-2xl border px-4 py-3 ${
              pnlPositive
                ? "border-emerald-300/20 bg-emerald-300/10"
                : "border-rose-300/20 bg-rose-300/10"
            }`}
          >
            <p className="text-xs font-medium text-slate-300">{copy.totalNetPnl}</p>
            <p
              className={`mt-1 flex items-center gap-1 text-xl font-bold ${
                pnlPositive ? "text-emerald-300" : "text-rose-300"
              }`}
            >
              {pnlPositive ? (
                <ArrowUpRight aria-hidden="true" size={18} />
              ) : (
                <ArrowDownRight aria-hidden="true" size={18} />
              )}
              {loading || !portfolio
                ? "—"
                : `${formatMoney(portfolio.net_pnl_egp, language)} ${copy.egp} · ${formatPercent(portfolio.net_pnl_pct, language)}`}
            </p>
          </div>
        </div>
      </div>

      {portfolio ? (
        <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <MetricCard
            label={copy.marketValue}
            value={`${formatMoney(portfolio.total_market_value, language)} ${copy.egp}`}
          />
          <MetricCard
            label={copy.costBasis}
            value={`${formatMoney(portfolio.cost_basis, language)} ${copy.egp}`}
          />
        </div>
      ) : null}

      {portfolio && portfolio.concentration_warnings.length > 0 ? (
        <section className="mb-6 rounded-2xl border border-amber-300/25 bg-amber-300/10 p-4 sm:p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-amber-100">
            <AlertTriangle aria-hidden="true" size={17} />
            {copy.concentrationAlerts}
          </h3>
          <ul className="mt-3 space-y-2">
            {portfolio.concentration_warnings.map((warning, index) => (
              <li
                key={`${warning}-${index}`}
                className="text-sm leading-6 text-amber-100/90"
              >
                {warningText(warning, language)}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)]">
        <section className="min-w-0">
          <h3 className="mb-3 text-base font-semibold text-slate-100">
            {copy.openPositions}
          </h3>
          {loading && !portfolio ? (
            <div className="surface-card flex min-h-32 items-center justify-center text-sm text-slate-400">
              {copy.loading}
            </div>
          ) : portfolio?.holdings.length ? (
            <div className="space-y-3">
              {portfolio.holdings.map((holding) => {
                const positive = holding.net_pnl_egp >= 0;
                return (
                  <article
                    key={holding.trade_id ?? `${holding.ticker}-${holding.entry_price}`}
                    className="surface-card min-w-0 p-4 sm:p-5"
                  >
                    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0">
                        <h4 className="truncate font-semibold text-white">
                          {language === "ar" ? holding.name_ar : holding.name_en}
                        </h4>
                        <p className="mt-1 text-xs text-slate-400">{holding.ticker}</p>
                        <p className="mt-2 text-xs text-slate-400">
                          {copy.quantity}: {formatMoney(holding.quantity, language)} ·{" "}
                          {sectorName(holding.sector, language)}
                        </p>
                      </div>
                      <div className="sm:text-end">
                        <p className="text-xs text-slate-400">{copy.currentPrice}</p>
                        <p className="mt-1 font-semibold text-slate-100">
                          {formatMoney(holding.current_price, language)} {copy.egp}
                        </p>
                      </div>
                    </div>

                    <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-[#10141c] p-3 sm:grid-cols-3">
                      <div>
                        <p className="text-[11px] text-slate-400">{copy.marketValue}</p>
                        <p className="mt-1 text-sm font-semibold text-slate-100">
                          {formatMoney(holding.market_value, language)} {copy.egp}
                        </p>
                      </div>
                      <div>
                        <p className="text-[11px] text-slate-400">{copy.netPnl}</p>
                        <p
                          className={`mt-1 text-sm font-semibold ${
                            positive ? "text-emerald-300" : "text-rose-300"
                          }`}
                        >
                          {formatMoney(holding.net_pnl_egp, language)} {copy.egp}
                        </p>
                      </div>
                      <div className="col-span-2 sm:col-span-1">
                        <p className="text-[11px] text-slate-400">{copy.change}</p>
                        <p
                          className={`mt-1 text-sm font-semibold ${
                            positive ? "text-emerald-300" : "text-rose-300"
                          }`}
                        >
                          {formatPercent(holding.net_pnl_pct, language)}
                        </p>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => void closePosition(holding.trade_id)}
                      disabled={closingTrade === holding.trade_id || holding.trade_id == null}
                      className="no-print mt-4 inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border border-rose-300/25 bg-rose-300/5 px-4 text-sm font-semibold text-rose-200 transition hover:bg-rose-300/10 disabled:cursor-wait disabled:opacity-60 sm:w-auto"
                    >
                      {closingTrade === holding.trade_id ? (
                        <LoaderCircle aria-hidden="true" className="animate-spin" size={16} />
                      ) : (
                        <X aria-hidden="true" size={16} />
                      )}
                      {copy.close}
                    </button>
                  </article>
                );
              })}
            </div>
          ) : (
            <div className="surface-card px-5 py-10 text-center text-sm leading-6 text-slate-400">
              {copy.noHoldings}
            </div>
          )}
        </section>

        <aside className="no-print space-y-5">
          <form onSubmit={addPosition} className="surface-card space-y-4 p-5">
            <h3 className="text-base font-semibold text-white">{copy.addPosition}</h3>
            <label className="block">
              <span className="mb-2 block text-sm text-slate-300">{copy.company}</span>
              <select
                className="field-control"
                value={ticker}
                onChange={(event) => setTicker(event.target.value)}
                disabled={stocks.length === 0}
              >
                {stocks.map((stock) => (
                  <option key={stock.ticker} value={stock.ticker}>
                    {language === "ar" ? stock.name_ar : stock.name_en} · {stock.ticker}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="mb-2 block text-sm text-slate-300">
                {copy.entryPrice} ({copy.egp})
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
              <span className="mb-2 block text-sm text-slate-300">{copy.quantity}</span>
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
              disabled={submitting || stocks.length === 0}
              className="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-blue-500 px-4 text-sm font-semibold text-white transition hover:bg-blue-400 disabled:cursor-wait disabled:opacity-60"
            >
              {submitting ? (
                <LoaderCircle aria-hidden="true" className="animate-spin" size={17} />
              ) : (
                <Plus aria-hidden="true" size={17} />
              )}
              {copy.add}
            </button>
          </form>

          <div className="surface-card space-y-2 p-4">
            <a
              href="/sample-portfolio.xlsx"
              download
              className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium text-slate-200 transition hover:bg-[#191f2a]"
            >
              <FileSpreadsheet aria-hidden="true" className="text-emerald-300" size={17} />
              {copy.sampleExcel}
              <Download aria-hidden="true" className="ms-auto text-slate-400" size={15} />
            </a>
            <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl px-3 text-sm font-medium text-slate-200 transition hover:bg-[#191f2a]">
              {importing ? (
                <LoaderCircle aria-hidden="true" className="animate-spin text-blue-300" size={17} />
              ) : (
                <FileUp aria-hidden="true" className="text-blue-300" size={17} />
              )}
              {importing ? copy.importing : copy.importFile}
              <input
                type="file"
                accept=".xlsx,.csv"
                aria-label={copy.importFile}
                className="sr-only"
                disabled={importing}
                onChange={(event) => {
                  void importFile(event.currentTarget.files?.[0]);
                  event.currentTarget.value = "";
                }}
              />
            </label>
            <a
              href={`${API_BASE_URL}/portfolio/export?format=xlsx`}
              download="portfolio.xlsx"
              className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium text-slate-200 transition hover:bg-[#191f2a]"
            >
              <FileSpreadsheet aria-hidden="true" className="text-emerald-300" size={17} />
              {copy.exportExcel}
              <Download aria-hidden="true" className="ms-auto text-slate-400" size={15} />
            </a>
            <a
              href={`${API_BASE_URL}/portfolio/export?format=csv`}
              download="portfolio.csv"
              className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium text-slate-200 transition hover:bg-[#191f2a]"
            >
              <FileSpreadsheet aria-hidden="true" className="text-blue-300" size={17} />
              {copy.exportCsv}
              <Download aria-hidden="true" className="ms-auto text-slate-400" size={15} />
            </a>
            <button
              type="button"
              onClick={() => window.print()}
              className="flex min-h-11 w-full items-center gap-3 rounded-xl px-3 text-start text-sm font-medium text-slate-200 transition hover:bg-[#191f2a]"
            >
              <Printer aria-hidden="true" className="text-slate-300" size={17} />
              {copy.printReport}
            </button>
          </div>
        </aside>
      </div>
    </section>
  );
}
