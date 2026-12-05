import { AlertCircle } from "lucide-react";
import type { Language } from "@/lib/types";
import type { ReactNode } from "react";

export function formatNumber(value: number, language: Language): string {
  return new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-EG", {
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatMoney(value: number, language: Language): string {
  return formatNumber(value, language);
}

export function formatPercent(value: number, language: Language): string {
  const formatted = formatNumber(value, language);
  return `${value > 0 ? "+" : ""}${formatted}%`;
}

export function ErrorNotice({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-xl border border-rose-400/30 bg-rose-400/10 px-4 py-3 text-sm text-rose-100"
    >
      <AlertCircle aria-hidden="true" className="mt-0.5 shrink-0 text-rose-300" size={18} />
      <span>{children}</span>
    </div>
  );
}

export function SectionHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
}) {
  return (
    <div className="mb-5">
      {eyebrow ? (
        <p className="mb-1.5 text-xs font-semibold uppercase tracking-[0.16em] text-blue-300">
          {eyebrow}
        </p>
      ) : null}
      <h2 className="text-xl font-bold tracking-tight text-slate-50 sm:text-2xl">
        {title}
      </h2>
      {description ? (
        <p className="mt-1.5 max-w-2xl text-sm leading-6 text-slate-400">
          {description}
        </p>
      ) : null}
    </div>
  );
}

export function MetricCard({
  label,
  value,
  icon,
  tone = "neutral",
}: {
  label: string;
  value: string;
  icon?: ReactNode;
  tone?: "neutral" | "positive" | "negative";
}) {
  const toneClass =
    tone === "positive"
      ? "text-emerald-300"
      : tone === "negative"
        ? "text-rose-300"
        : "text-slate-50";

  return (
    <div className="surface-card min-w-0 p-4 sm:p-5">
      <div className="flex items-center justify-between gap-3 text-sm text-slate-400">
        <span>{label}</span>
        {icon ? <span className="text-slate-500">{icon}</span> : null}
      </div>
      <p className={`mt-3 break-words text-xl font-bold tracking-tight sm:text-2xl ${toneClass}`}>
        {value}
      </p>
    </div>
  );
}
