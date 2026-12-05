"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  BriefcaseBusiness,
  FileSpreadsheet,
  Languages,
  LogOut,
  Moon,
  Pause,
  Play,
  RefreshCw,
  Sun,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { ApiError, apiFetch, clearAuthToken, getAuthToken } from "@/lib/api";
import { TEXT } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import { BorsagyLogo } from "@/components/BorsagyLogo";
import type { AuthUser, MarketFreshness } from "@/lib/types";

const routes = {
  investor: [
    { href: "/watchlist", key: "watchlist" as const, icon: Activity },
    { href: "/portfolio", key: "portfolio" as const, icon: BriefcaseBusiness },
  ],
  analyst: [
    { href: "/pro/charts", key: "charts" as const, icon: BarChart3 },
    { href: "/pro/backtest", key: "backtest" as const, icon: Activity },
    { href: "/pro/excel", key: "excel" as const, icon: FileSpreadsheet },
  ],
} as const;

function formatFreshness(value: string | null, language: "ar" | "en"): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(language === "ar" ? "ar-EG" : "en-EG", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const {
    language,
    setLanguage,
    theme,
    toggleTheme,
    setMode,
    refreshCount,
    refreshNow,
    autoRefresh,
    toggleAutoRefresh,
  } = useAppSettings();
  const t = TEXT[language];
  const activeMode = pathname.startsWith("/pro/") ? "analyst" : "investor";
  const [authorized, setAuthorized] = useState(false);
  const [authChecked, setAuthChecked] = useState(false);
  const [authError, setAuthError] = useState(false);
  const [freshness, setFreshness] = useState<string | null>(null);
  const [freshnessLoading, setFreshnessLoading] = useState(true);
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    let active = true;
    if (!getAuthToken()) {
      router.replace("/login");
      return () => {
        active = false;
      };
    }
    void apiFetch<AuthUser>("/auth/me")
      .then((currentUser) => {
        if (active) {
          setUser(currentUser);
          setAuthorized(true);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          if (error instanceof ApiError && error.status === 401) {
            router.replace("/login");
          } else {
            setAuthError(true);
          }
        }
      })
      .finally(() => {
        if (active) setAuthChecked(true);
      });
    return () => {
      active = false;
    };
  }, [router]);

  useEffect(() => {
    const redirectToLogin = () => router.replace("/login");
    window.addEventListener("borsagy:unauthorized", redirectToLogin);
    return () => window.removeEventListener("borsagy:unauthorized", redirectToLogin);
  }, [router]);

  useEffect(() => {
    let active = true;
    void apiFetch<MarketFreshness>("/market-freshness")
      .then((result) => {
        if (active) setFreshness(result.latest_candle_timestamp);
      })
      .catch(() => {
        if (active) setFreshness(null);
      })
      .finally(() => {
        if (active) setFreshnessLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshCount]);

  async function logout() {
    try {
      await apiFetch<{ status: string }>("/auth/logout", { method: "POST" });
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) {
        window.alert(t.error);
      }
    } finally {
      clearAuthToken();
      router.replace("/login");
    }
  }

  function chooseMode(nextMode: "investor" | "analyst") {
    setMode(nextMode);
    router.push(nextMode === "investor" ? "/watchlist" : "/pro/charts");
  }

  const navItems = routes[activeMode];

  if (!authChecked || !authorized) {
    return (
      <main className="flex min-h-screen items-center justify-center px-5">
        <div className="surface-card flex items-center gap-3 px-5 py-4 text-sm text-[var(--text-secondary)]">
          {authError ? (
            <span role="alert">{t.error}</span>
          ) : (
            <>
              <RefreshCw size={17} className="animate-spin text-emerald-500" />
              {t.loading}
            </>
          )}
        </div>
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-[var(--canvas)]">
      <header className="no-print sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--canvas)]/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
          <Link href="/watchlist" className="flex min-w-0 items-center gap-3">
            <BorsagyLogo size="sm" />
            <span className="min-w-0">
              <span className="hidden text-xs text-[var(--text-muted)] sm:block">
                {t.appTagline}
              </span>
            </span>
          </Link>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <div className="flex rounded-xl border border-[var(--border)] bg-[var(--surface)] p-1">
              <button
                type="button"
                aria-pressed={activeMode === "investor"}
                onClick={() => chooseMode("investor")}
                className={`min-h-9 rounded-lg px-3 text-xs font-semibold transition sm:text-sm ${
                  activeMode === "investor"
                    ? "bg-[#059669] text-white hover:bg-[#047857]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]"
                }`}
              >
                {t.modeInvestorLabel}
              </button>
              <button
                type="button"
                aria-pressed={activeMode === "analyst"}
                onClick={() => chooseMode("analyst")}
                className={`min-h-9 rounded-lg px-3 text-xs font-semibold transition sm:text-sm ${
                  activeMode === "analyst"
                    ? "bg-[#059669] text-white hover:bg-[#047857]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]"
                }`}
              >
                {t.modeAnalystLabel}
              </button>
            </div>
            <button
              type="button"
              onClick={() => setLanguage(language === "ar" ? "en" : "ar")}
              className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 text-sm font-semibold text-[var(--text-primary)] transition hover:border-emerald-500/50"
            >
              <Languages size={16} aria-hidden="true" />
              {t.language}
            </button>
            <button
              type="button"
              aria-label={theme === "dark" ? t.theme : t.darkMode}
              onClick={toggleTheme}
              className="inline-flex size-10 items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--surface)] text-[var(--text-primary)] transition hover:border-emerald-500/50"
            >
              {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
            </button>
            <button
              type="button"
              onClick={() => void logout()}
              className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 text-sm font-semibold text-[var(--text-primary)] transition hover:border-rose-500/50 hover:text-rose-500"
            >
              <LogOut size={16} aria-hidden="true" />
              <span className="hidden sm:inline">{t.logout}</span>
            </button>
          </div>
        </div>
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-2 px-4 pb-3 sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-2 rounded-full border border-emerald-500/20 bg-emerald-500/5 px-3 py-1.5">
            <span className="size-2 shrink-0 rounded-full bg-emerald-500" />
            <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
              {t.freeData}
            </span>
            <span className="hidden text-xs text-[var(--text-muted)] sm:inline">
              · {t.latestCandle}: {freshnessLoading ? t.refreshing : formatFreshness(freshness, language)}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-pressed={autoRefresh}
              onClick={toggleAutoRefresh}
              className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 text-xs font-semibold text-[var(--text-secondary)] transition hover:text-[var(--text-primary)]"
            >
              {autoRefresh ? <Pause size={14} /> : <Play size={14} />}
              <span className="hidden sm:inline">
                {autoRefresh ? t.pauseAuto : t.resumeAuto}
              </span>
            </button>
            <button
              type="button"
              onClick={refreshNow}
              className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-[#059669] px-3 text-xs font-semibold text-white transition hover:bg-[#047857]"
            >
              <RefreshCw size={14} />
              <span className="hidden sm:inline">{t.refresh}</span>
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-[1600px] md:grid-cols-[230px_minmax(0,1fr)]">
        <aside className="no-print sticky top-[122px] hidden h-[calc(100vh-122px)] border-e border-[var(--border)] px-4 py-6 md:block">
          <p className="mb-3 px-3 text-[11px] font-bold uppercase tracking-[0.16em] text-[var(--text-muted)]">
            {activeMode === "investor" ? t.investorMode : t.analystMode}
          </p>
          <nav className="space-y-1.5" aria-label={activeMode === "investor" ? t.investorMode : t.analystMode}>
            {navItems.map(({ href, key, icon: Icon }) => {
              const active = pathname === href;
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold transition ${
                    active
                      ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                      : "text-[var(--text-secondary)] hover:bg-[var(--surface-muted)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <Icon aria-hidden="true" size={18} />
                  {t[key]}
                </Link>
              );
            })}
          </nav>
          {user ? (
            <div className="absolute inset-x-4 bottom-5 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3">
              <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
                {user.full_name}
              </p>
              <p className="mt-1 truncate text-xs text-[var(--text-muted)]">{user.email}</p>
            </div>
          ) : null}
        </aside>

        <main className="min-w-0 px-4 pb-28 pt-6 sm:px-6 sm:pt-8 md:min-h-[calc(100vh-122px)] md:px-8 md:pb-10 lg:px-10">
          {children}
        </main>
      </div>

      <nav
        aria-label={activeMode === "investor" ? t.investorMode : t.analystMode}
        className="no-print fixed inset-x-0 bottom-0 z-40 grid border-t border-[var(--border)] bg-[var(--surface)]/95 px-2 pb-[max(env(safe-area-inset-bottom),0.5rem)] pt-2 backdrop-blur md:hidden"
        style={{ gridTemplateColumns: `repeat(${navItems.length}, minmax(0, 1fr))` }}
      >
        {navItems.map(({ href, key, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={`flex min-h-14 flex-col items-center justify-center gap-1 rounded-xl text-[10px] font-semibold ${
                active ? "text-emerald-600 dark:text-emerald-400" : "text-[var(--text-muted)]"
              }`}
            >
              <Icon size={19} aria-hidden="true" />
              <span className="max-w-full truncate">{t[key]}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
