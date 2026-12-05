"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Languages, Moon, Sun } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { apiFetch, getAuthToken, setAuthToken } from "@/lib/api";
import { TEXT } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import { BorsagyLogo } from "@/components/BorsagyLogo";
import type { AuthUser, LoginResponse } from "@/lib/types";
import { Notice } from "./ui";

export default function LoginPage() {
  const router = useRouter();
  const { language, setLanguage, theme, toggleTheme } = useAppSettings();
  const t = TEXT[language];
  const [registering, setRegistering] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    if (!getAuthToken()) return;
    void apiFetch<AuthUser>("/auth/me")
      .then(() => {
        if (active) router.replace("/watchlist");
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(false);
    try {
      if (registering) {
        await apiFetch<AuthUser>("/auth/register", {
          method: "POST",
          body: JSON.stringify({ email, password, full_name: fullName }),
        });
      }
      const response = await apiFetch<LoginResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setAuthToken(response.access_token);
      router.replace("/watchlist");
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="fixed inset-x-0 top-0 flex justify-end gap-2 p-4">
        <button
          type="button"
          onClick={() => setLanguage(language === "ar" ? "en" : "ar")}
          className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-3 text-sm font-semibold text-[var(--text-primary)]"
        >
          <Languages size={16} aria-hidden="true" />
          {t.language}
        </button>
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={theme === "dark" ? t.theme : t.darkMode}
          className="flex size-10 items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--surface)] text-[var(--text-primary)]"
        >
          {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
        </button>
      </div>

      <section className="surface-card w-full max-w-md p-6 shadow-2xl shadow-black/5 sm:p-8">
        <div className="mb-7 flex items-center gap-3">
          <BorsagyLogo />
          <div>
            <p className="text-sm text-[var(--text-secondary)]">{t.appTagline}</p>
          </div>
        </div>

        <h1 className="text-2xl font-bold text-[var(--text-primary)]">
          {registering ? t.registerTitle : t.signInTitle}
        </h1>
        <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
          {registering ? t.registerDescription : t.signInDescription}
        </p>

        <form onSubmit={submit} className="mt-6 space-y-4">
          {registering ? (
            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">
                {t.fullName}
              </span>
              <input
                className="field-control"
                autoComplete="name"
                required
                minLength={1}
                maxLength={128}
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
              />
            </label>
          ) : null}
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">
              {t.email}
            </span>
            <input
              className="field-control"
              type="email"
              autoComplete="email"
              required
              maxLength={254}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">
              {t.password}
            </span>
            <input
              className="field-control"
              type="password"
              autoComplete={registering ? "new-password" : "current-password"}
              required
              minLength={registering ? 8 : 1}
              maxLength={128}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error ? <Notice>{t.authError}</Notice> : null}
          <button
            type="submit"
            disabled={loading}
            className="inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-emerald-500 px-5 font-bold text-white transition hover:bg-emerald-600 disabled:cursor-wait disabled:opacity-60"
          >
            {loading ? t.loggingIn : registering ? t.register : t.signIn}
          </button>
        </form>

        <button
          type="button"
          onClick={() => {
            setRegistering((current) => !current);
            setError(false);
          }}
          className="mt-5 min-h-11 w-full text-center text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
        >
          {registering ? t.switchToLogin : t.switchToRegister}
        </button>
        <Link href="/" className="sr-only">
          {t.appName}
        </Link>
      </section>
    </main>
  );
}
