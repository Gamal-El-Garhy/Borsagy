import { AlertCircle } from "lucide-react";
import type { ReactNode } from "react";
import type { Language } from "@/lib/types";

export function PageTitle({
  title,
  description,
  eyebrow,
}: {
  title: string;
  description: string;
  eyebrow?: string;
}) {
  return (
    <div className="mb-6">
      {eyebrow ? (
        <p className="mb-1.5 text-xs font-bold uppercase tracking-[0.15em] text-emerald-600 dark:text-emerald-400">
          {eyebrow}
        </p>
      ) : null}
      <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)] sm:text-3xl">
        {title}
      </h1>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-[var(--text-secondary)]">
        {description}
      </p>
    </div>
  );
}

export function Notice({
  children,
  tone = "error",
}: {
  children: ReactNode;
  tone?: "error" | "success" | "warning";
}) {
  const style =
    tone === "success"
      ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
      : tone === "warning"
        ? "border-rose-500/25 bg-rose-500/10 text-rose-700 dark:text-rose-300"
        : "border-rose-500/25 bg-rose-500/10 text-rose-700 dark:text-rose-300";
  return (
    <div role={tone === "success" ? "status" : "alert"} className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm leading-6 ${style}`}>
      <AlertCircle aria-hidden="true" size={17} className="mt-1 shrink-0" />
      <span>{children}</span>
    </div>
  );
}

export function Metric({
  label,
  value,
  tone = "neutral",
}: {
  label: string;
  value: string;
  tone?: "neutral" | "positive" | "negative";
}) {
  return (
    <div className="surface-card min-w-0 p-5 sm:p-6">
      <p className="text-sm text-[var(--text-secondary)]">{label}</p>
      <p
        className={`mt-3 break-words text-xl font-bold tracking-tight sm:text-2xl ${
          tone === "positive"
            ? "text-emerald-600 dark:text-emerald-400"
            : tone === "negative"
              ? "text-rose-600 dark:text-rose-400"
              : "text-[var(--text-primary)]"
        }`}
      >
        {value}
      </p>
    </div>
  );
}

export function formatNumber(value: number, language: Language): string {
  return new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-EG", {
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatMoney(value: number, language: Language): string {
  return formatNumber(value, language);
}

export function formatPercent(value: number, language: Language): string {
  const suffix = language === "ar" ? "٪" : "%";
  return `${value > 0 ? "+" : ""}${formatNumber(value, language)}${suffix}`;
}

export function formatDate(value: string, language: Language): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(language === "ar" ? "ar-EG" : "en-EG", {
    dateStyle: "medium",
  }).format(date);
}

export function dateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
