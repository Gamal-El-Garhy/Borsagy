"use client";

import {
  Download,
  FileSpreadsheet,
  FileUp,
  LoaderCircle,
  Printer,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { apiFetch, downloadFile } from "@/lib/api";
import { TEXT, sectorLabel, warningLabel } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import type { PaperTrade, Portfolio } from "@/lib/types";
import { Notice, PageTitle, formatMoney, formatNumber } from "./ui";

interface Allocation {
  name: string;
  value: number;
  percent: number;
}

function allocations(
  totals: Map<string, number>,
  totalValue: number,
  label: (key: string) => string,
): Allocation[] {
  return [...totals.entries()]
    .map(([key, value]) => ({
      name: label(key),
      value,
      percent: totalValue > 0 ? (value / totalValue) * 100 : 0,
    }))
    .sort((a, b) => b.value - a.value);
}

function AllocationChart({
  items,
  emptyLabel,
  language,
  currency,
}: {
  items: Allocation[];
  emptyLabel: string;
  language: "ar" | "en";
  currency: string;
}) {
  if (!items.length) {
    return <p className="py-5 text-sm text-[var(--text-muted)]">{emptyLabel}</p>;
  }
  return (
    <div className="space-y-4">
      {items.map((item, index) => (
        <div key={item.name}>
          <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="font-semibold text-[var(--text-primary)]">{item.name}</span>
            <span className="text-[var(--text-secondary)]">
              {formatMoney(item.value, language)} {currency} · {formatNumber(item.percent, language)}
              {language === "ar" ? "٪" : "%"}
            </span>
          </div>
          <div
            className="h-2 overflow-hidden rounded-full bg-[var(--surface-muted)]"
            role="img"
            aria-label={`${item.name}: ${formatNumber(item.percent, language)}${language === "ar" ? "٪" : "%"}`}
          >
            <div
              className={`h-full rounded-full ${
                index === 0 ? "bg-emerald-500" : "bg-emerald-500/55"
              }`}
              style={{ width: `${Math.min(100, Math.max(0, item.percent))}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

export default function ExcelPage() {
  const { language, refreshCount } = useAppSettings();
  const t = TEXT[language];
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [loading, setLoading] = useState(true);
  const [importing, setImporting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState(false);
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    let active = true;
    void apiFetch<Portfolio>("/portfolio")
      .then((result) => {
        if (active) setPortfolio(result);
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

  const sectorAllocation = useMemo(() => {
    const map = new Map<string, number>();
    portfolio?.holdings.forEach((holding) => {
      map.set(holding.sector, (map.get(holding.sector) ?? 0) + holding.market_value);
    });
    return allocations(map, portfolio?.total_market_value ?? 0, (key) =>
      sectorLabel(key, language),
    );
  }, [language, portfolio]);

  const shariahAllocation = useMemo(() => {
    const map = new Map<string, number>();
    portfolio?.holdings.forEach((holding) => {
      map.set(
        holding.shariah_status,
        (map.get(holding.shariah_status) ?? 0) + holding.market_value,
      );
    });
    return allocations(map, portfolio?.total_market_value ?? 0, (key) => {
      if (key === "EGX33_VERIFIED") return t.verifiedShariah;
      if (key === "NON_COMPLIANT") return t.nonCompliantShariah;
      return t.notVerifiedShariah;
    });
  }, [portfolio, t]);

  async function importWorkbook(file: File | undefined) {
    if (!file) return;
    setImporting(true);
    setError(false);
    setSuccess(false);
    const formData = new FormData();
    formData.append("file", file);
    try {
      await apiFetch<PaperTrade[]>("/portfolio/import", {
        method: "POST",
        body: formData,
      });
      setPortfolio(await apiFetch<Portfolio>("/portfolio"));
      setSuccess(true);
    } catch {
      setError(true);
    } finally {
      setImporting(false);
    }
  }

  async function exportFile(format: "xlsx" | "csv") {
    setExporting(true);
    setError(false);
    try {
      await downloadFile(
        `/portfolio/export?format=${format}`,
        format === "xlsx" ? "borsagy-portfolio.xlsx" : "borsagy-portfolio.csv",
      );
    } catch {
      setError(true);
    } finally {
      setExporting(false);
    }
  }

  const total = portfolio?.total_market_value ?? 0;
  const holdingsCount = portfolio?.holdings.length ?? 0;

  return (
    <div className="print-surface">
      <PageTitle
        title={t.excelTitle}
        description={t.excelDescription}
        eyebrow={t.analystMode}
      />
      {error ? <div className="no-print mb-4"><Notice>{t.error}</Notice></div> : null}
      {success ? <div className="no-print mb-4"><Notice tone="success">{t.fileImported}</Notice></div> : null}

      <section className="no-print surface-card mb-6 flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
        <label className="flex min-h-12 cursor-pointer items-center justify-center gap-3 rounded-xl border border-[var(--border)] px-4 text-sm font-bold text-[var(--text-primary)] transition hover:border-emerald-500/50 sm:justify-start">
          {importing ? (
            <LoaderCircle size={18} className="animate-spin text-emerald-500" />
          ) : (
            <FileUp size={18} className="text-emerald-600 dark:text-emerald-400" />
          )}
          {importing ? t.importing : t.importFile}
          <input
            type="file"
            accept=".xlsx,.csv"
            className="sr-only"
            disabled={importing}
            aria-label={t.importFile}
            onChange={(event) => {
              void importWorkbook(event.currentTarget.files?.[0]);
              event.currentTarget.value = "";
            }}
          />
        </label>
        <a
          href="/sample-portfolio.xlsx"
          download
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-[var(--border)] px-4 text-sm font-semibold text-[var(--text-primary)] transition hover:border-emerald-500/50"
        >
          <FileSpreadsheet size={17} className="text-emerald-600 dark:text-emerald-400" />
          {t.sampleExcel}
          <Download size={15} />
        </a>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={exporting}
            onClick={() => void exportFile("xlsx")}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-emerald-500 px-4 text-sm font-bold text-white transition hover:bg-emerald-600 disabled:opacity-60"
          >
            {exporting ? <LoaderCircle size={16} className="animate-spin" /> : <Download size={16} />}
            {t.exportXlsx}
          </button>
          <button
            type="button"
            disabled={exporting}
            onClick={() => void exportFile("csv")}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-[var(--border)] px-4 text-sm font-bold text-[var(--text-primary)] transition hover:border-emerald-500/50 disabled:opacity-60"
          >
            {t.exportCsv}
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-[var(--border)] px-4 text-sm font-bold text-[var(--text-primary)] transition hover:border-emerald-500/50"
          >
            <Printer size={16} />
            {t.printReport}
          </button>
        </div>
      </section>

      {portfolio ? (
        <div className="mb-5 grid gap-4 sm:grid-cols-3 sm:gap-5">
          <div className="surface-card p-5 sm:p-6">
            <p className="text-sm text-[var(--text-secondary)]">{t.balance}</p>
            <p className="mt-2 text-xl font-bold text-[var(--text-primary)]">
              {formatMoney(total, language)} {t.egp}
            </p>
          </div>
          <div className="surface-card p-5 sm:p-6">
            <p className="text-sm text-[var(--text-secondary)]">{t.openPositions}</p>
            <p className="mt-2 text-xl font-bold text-[var(--text-primary)]">
              {formatNumber(holdingsCount, language)}
            </p>
          </div>
          <div className="surface-card p-5 sm:p-6">
            <p className="text-sm text-[var(--text-secondary)]">{t.netPnl}</p>
            <p className={`mt-2 text-xl font-bold ${(portfolio.net_pnl_egp >= 0) ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
              {formatMoney(portfolio.net_pnl_egp, language)} {t.egp}
            </p>
          </div>
        </div>
      ) : null}

      {portfolio?.concentration_warnings.length ? (
        <section className="mb-5 rounded-2xl border border-rose-500/25 bg-rose-500/5 p-5 sm:p-6">
          <h2 className="text-base font-bold text-rose-700 dark:text-rose-300">
            {t.concentrationWarnings}
          </h2>
          <ul className="mt-3 space-y-2">
            {portfolio.concentration_warnings.map((warning, index) => (
              <li key={`${warning}-${index}`} className="text-sm leading-6 text-rose-700 dark:text-rose-300">
                {warningLabel(warning, language)}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="grid gap-4 sm:gap-5 lg:grid-cols-2">
        <article className="surface-card print-surface p-5 sm:p-6">
          <h2 className="mb-5 text-lg font-bold text-[var(--text-primary)]">{t.sectorAllocation}</h2>
          {loading ? (
            <div className="flex h-32 items-center justify-center text-sm text-[var(--text-secondary)]">
              <LoaderCircle className="animate-spin text-emerald-500" size={19} />
            </div>
          ) : (
            <AllocationChart
              items={sectorAllocation}
              emptyLabel={t.noAllocation}
              language={language}
              currency={t.egp}
            />
          )}
        </article>
        <article className="surface-card print-surface p-5 sm:p-6">
          <h2 className="mb-5 text-lg font-bold text-[var(--text-primary)]">{t.shariahAllocation}</h2>
          {loading ? (
            <div className="flex h-32 items-center justify-center text-sm text-[var(--text-secondary)]">
              <LoaderCircle className="animate-spin text-emerald-500" size={19} />
            </div>
          ) : (
            <AllocationChart
              items={shariahAllocation}
              emptyLabel={t.noAllocation}
              language={language}
              currency={t.egp}
            />
          )}
        </article>
      </section>
    </div>
  );
}
