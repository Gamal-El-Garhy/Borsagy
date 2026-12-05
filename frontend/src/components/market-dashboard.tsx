"use client";

import { ArrowDownRight, ArrowUpRight, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { COPY, signalName } from "@/lib/i18n";
import type { IndexCode, Language, ScanRow } from "@/lib/types";
import {
  ErrorNotice,
  SectionHeading,
  formatMoney,
  formatPercent,
} from "./shared";

const indexes: { value: IndexCode; label: keyof typeof COPY.en }[] = [
  { value: "STARTER8", label: "starter8" },
  { value: "EGX30", label: "egx30" },
  { value: "EGX33", label: "egx33" },
  { value: "EGX100", label: "egx100" },
];

export default function MarketDashboard({
  language,
  refreshKey,
}: {
  language: Language;
  refreshKey: number;
}) {
  const copy = COPY[language];
  const [index, setIndex] = useState<IndexCode>("STARTER8");
  const [shariahOnly, setShariahOnly] = useState(false);
  const [rows, setRows] = useState<ScanRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  async function loadMarket(activeIndex: IndexCode, onlyShariah: boolean) {
    setLoading(true);
    setError(false);
    const query = new URLSearchParams({
      index: activeIndex,
      shariah_only: String(onlyShariah),
    });
    try {
      setRows(await apiFetch<ScanRow[]>(`/scan?${query}`));
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({
      index,
      shariah_only: String(shariahOnly),
    });
    void apiFetch<ScanRow[]>(`/scan?${query}`)
      .then((data) => {
        if (active) {
          setRows(data);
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
  }, [index, refreshKey, shariahOnly]);

  return (
    <section>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <SectionHeading
          eyebrow={copy.investorMode}
          title={copy.marketTitle}
          description={copy.marketDescription}
        />
        <button
          type="button"
          onClick={() => void loadMarket(index, shariahOnly)}
          disabled={loading}
          className="no-print mb-5 inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[#303747] px-4 text-sm font-semibold text-slate-100 transition hover:border-slate-500 hover:bg-[#191f2a] disabled:cursor-wait disabled:opacity-60"
        >
          <RefreshCw
            aria-hidden="true"
            className={loading ? "animate-spin" : ""}
            size={16}
          />
          {copy.refreshMarket}
        </button>
      </div>

      <div className="no-print mb-5 flex flex-col gap-4 rounded-2xl border border-[#232836] bg-[#141821] p-4 sm:flex-row sm:items-end sm:justify-between">
        <label className="block w-full sm:max-w-xs">
          <span className="mb-2 block text-sm font-medium text-slate-200">
            {copy.index}
          </span>
          <select
            className="field-control"
            value={index}
            onChange={(event) => {
              setIndex(event.target.value as IndexCode);
              setLoading(true);
            }}
          >
            {indexes.map((item) => (
              <option key={item.value} value={item.value}>
                {copy[item.label]}
              </option>
            ))}
          </select>
        </label>

        <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-[#303747] px-4 text-sm font-medium text-slate-200 transition hover:bg-[#191f2a]">
          <input
            type="checkbox"
            checked={shariahOnly}
            onChange={(event) => {
              setShariahOnly(event.target.checked);
              setLoading(true);
            }}
            className="size-4 accent-emerald-400"
          />
          <span>{copy.shariahOnly}</span>
        </label>
      </div>

      {error ? <ErrorNotice>{copy.requestError}</ErrorNotice> : null}
      {loading ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }, (_, indexNumber) => (
            <div
              key={indexNumber}
              className="h-36 animate-pulse rounded-2xl border border-[#232836] bg-[#141821]"
            />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <div className="surface-card px-5 py-12 text-center text-sm text-slate-400">
          {copy.noMarketData}
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((row) => {
            const positive = (row.daily_change_pct ?? 0) >= 0;
            const name =
              language === "ar" ? row.name_ar || row.ticker : row.name_en || row.ticker;
            return (
              <article
                key={row.ticker}
                className="surface-card min-w-0 p-4 transition duration-200 hover:-translate-y-0.5 hover:border-[#39465b] hover:bg-[#191f2a] sm:p-5"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="truncate text-base font-semibold text-slate-50">
                      {name}
                    </h3>
                    <p className="mt-1 text-xs font-medium tracking-wide text-slate-400">
                      {row.ticker}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-3 py-1 text-xs font-semibold ${
                      row.direction === "BUY"
                        ? "border-emerald-300/25 bg-emerald-300/10 text-emerald-200"
                        : row.direction === "SELL"
                          ? "border-rose-300/25 bg-rose-300/10 text-rose-200"
                          : "border-slate-500/30 bg-slate-500/10 text-slate-300"
                    }`}
                  >
                    {signalName(row.direction, language)}
                  </span>
                </div>

                <div className="mt-6 flex items-end justify-between gap-3">
                  <div>
                    <p className="text-xs text-slate-400">{copy.currentPrice}</p>
                    <p className="mt-1 text-xl font-bold tracking-tight text-white">
                      {row.last_close == null
                        ? "—"
                        : `${formatMoney(row.last_close, language)} ${copy.egp}`}
                    </p>
                  </div>
                  {row.daily_change_pct != null ? (
                    <p
                      className={`inline-flex items-center gap-1 text-sm font-semibold ${
                        positive ? "text-emerald-300" : "text-rose-300"
                      }`}
                    >
                      {positive ? (
                        <ArrowUpRight aria-hidden="true" size={16} />
                      ) : (
                        <ArrowDownRight aria-hidden="true" size={16} />
                      )}
                      {formatPercent(row.daily_change_pct, language)}
                    </p>
                  ) : null}
                </div>

                {shariahOnly ? (
                  <p className="mt-4 inline-flex rounded-full border border-emerald-300/20 bg-emerald-300/10 px-2.5 py-1 text-[11px] font-medium text-emerald-200">
                    {copy.egx33}
                  </p>
                ) : null}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
