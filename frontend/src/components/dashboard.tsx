"use client";

import {
  Activity,
  BarChart3,
  BriefcaseBusiness,
  Languages,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";
import AdvisorDashboard from "@/components/advisor-dashboard";
import AnalystDashboard from "@/components/analyst-dashboard";
import MarketDashboard from "@/components/market-dashboard";
import PortfolioDashboard from "@/components/portfolio-dashboard";
import { apiFetch } from "@/lib/api";
import { COPY } from "@/lib/i18n";
import type {
  DashboardMode,
  InvestorView,
  Language,
  MarketFreshness,
} from "@/lib/types";

function formatFreshness(value: string | null, language: Language): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(language === "ar" ? "ar-EG" : "en-EG", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function fetchFreshness() {
  return apiFetch<MarketFreshness>("/market-freshness");
}

export default function Dashboard() {
  const [language, setLanguage] = useState<Language>("en");
  const [mode, setMode] = useState<DashboardMode>("investor");
  const [view, setView] = useState<InvestorView>("advisor");
  const [freshness, setFreshness] = useState<string | null>(null);
  const [freshnessLoading, setFreshnessLoading] = useState(true);
  const [freshnessError, setFreshnessError] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const copy = COPY[language];

  function refreshFreshness() {
    setFreshnessLoading(true);
    setFreshnessError(false);
    void fetchFreshness()
      .then((data) => setFreshness(data.latest_candle_timestamp))
      .catch(() => setFreshnessError(true))
      .finally(() => setFreshnessLoading(false));
  }

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  }, [language]);

  useEffect(() => {
    let active = true;
    void fetchFreshness()
      .then((data) => {
        if (active) {
          setFreshness(data.latest_candle_timestamp);
          setFreshnessError(false);
        }
      })
      .catch(() => {
        if (active) setFreshnessError(true);
      })
      .finally(() => {
        if (active) setFreshnessLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <main className="min-h-screen px-4 pb-12 pt-4 sm:px-6 sm:pt-6 lg:px-10">
      <div className="mx-auto max-w-[1440px]">
        <header className="no-print mb-7 space-y-5">
          <div className="flex flex-col gap-5 xl:flex-row xl:items-center xl:justify-between">
            <div className="flex items-center gap-3">
              <div className="flex size-12 items-center justify-center rounded-2xl bg-blue-500/15 text-blue-300">
                <Activity aria-hidden="true" size={24} />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-tight text-slate-50 sm:text-2xl">
                  {copy.appTitle}
                </h1>
                <p className="mt-0.5 text-sm text-slate-400">{copy.appSubtitle}</p>
              </div>
            </div>

            <div className="flex flex-col gap-3 sm:flex-row sm:items-center xl:justify-end">
              <div className="flex rounded-xl border border-[#232836] bg-[#141821] p-1">
                <button
                  type="button"
                  aria-pressed={mode === "investor"}
                  onClick={() => setMode("investor")}
                  className={`min-h-10 flex-1 rounded-lg px-3 text-sm font-semibold transition-colors sm:flex-none ${
                    mode === "investor"
                      ? "bg-[#283141] text-white"
                      : "text-slate-400 hover:text-white"
                  }`}
                >
                  {copy.investorMode}
                </button>
                <button
                  type="button"
                  aria-pressed={mode === "analyst"}
                  onClick={() => setMode("analyst")}
                  className={`min-h-10 flex-1 rounded-lg px-3 text-sm font-semibold transition-colors sm:flex-none ${
                    mode === "analyst"
                      ? "bg-[#283141] text-white"
                      : "text-slate-400 hover:text-white"
                  }`}
                >
                  {copy.analystMode}
                </button>
              </div>
              <button
                type="button"
                aria-label={language === "en" ? "التبديل إلى العربية" : "Switch to English"}
                onClick={() => setLanguage(language === "en" ? "ar" : "en")}
                className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[#303747] bg-[#141821] px-4 text-sm font-semibold text-slate-100 transition hover:border-slate-500 hover:bg-[#191f2a]"
              >
                <Languages aria-hidden="true" size={17} />
                {language === "en" ? "العربية" : "English"}
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-3 rounded-2xl border border-[#232836] bg-[#141821]/90 p-3 sm:flex-row sm:items-center sm:justify-between sm:px-4">
            <div className="flex min-w-0 items-center gap-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-emerald-400/10 text-emerald-300">
                <ShieldCheck aria-hidden="true" size={18} />
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-100">{copy.freeData}</p>
                <p className="mt-0.5 truncate text-xs text-slate-400">
                  {copy.latestCandle}:{" "}
                  {freshnessLoading
                    ? copy.refreshing
                    : freshnessError
                      ? copy.noData
                      : formatFreshness(freshness, language)}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => {
                setRefreshKey((current) => current + 1);
                refreshFreshness();
              }}
              disabled={freshnessLoading}
              className="inline-flex min-h-10 shrink-0 items-center justify-center gap-2 rounded-xl bg-blue-500 px-4 text-sm font-semibold text-white transition hover:bg-blue-400 disabled:cursor-wait disabled:opacity-70"
            >
              <RefreshCw
                aria-hidden="true"
                size={16}
                className={freshnessLoading ? "animate-spin" : ""}
              />
              {freshnessLoading ? copy.refreshing : copy.refresh}
            </button>
          </div>
        </header>

        {mode === "investor" ? (
          <>
            <nav
              aria-label={copy.investorMode}
              className="no-print mb-5 grid grid-cols-3 gap-2 rounded-2xl border border-[#232836] bg-[#141821] p-1.5 sm:inline-flex sm:gap-1"
            >
              {(
                [
                  ["advisor", copy.advisorView, Sparkles],
                  ["portfolio", copy.portfolioView, BriefcaseBusiness],
                  ["market", copy.marketView, BarChart3],
                ] as const
              ).map(([key, label, Icon]) => (
                <button
                  key={key}
                  type="button"
                  aria-current={view === key ? "page" : undefined}
                  onClick={() => setView(key)}
                  className={`flex min-h-11 items-center justify-center gap-2 rounded-xl px-3 text-xs font-semibold transition-colors sm:px-4 sm:text-sm ${
                    view === key
                      ? "bg-[#283141] text-white shadow-sm"
                      : "text-slate-400 hover:bg-[#191f2a] hover:text-slate-100"
                  }`}
                >
                  <Icon aria-hidden="true" size={16} />
                  <span>{label}</span>
                </button>
              ))}
            </nav>
            {view === "advisor" ? (
              <AdvisorDashboard language={language} refreshKey={refreshKey} />
            ) : view === "portfolio" ? (
              <PortfolioDashboard language={language} refreshKey={refreshKey} />
            ) : (
              <MarketDashboard language={language} refreshKey={refreshKey} />
            )}
          </>
        ) : (
          <AnalystDashboard language={language} refreshKey={refreshKey} />
        )}
      </div>
    </main>
  );
}
