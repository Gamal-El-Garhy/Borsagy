"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Languages, Moon, Sun } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import {
  ApiError,
  apiFetch,
  clearAuthToken,
  getAuthToken,
  setAuthToken,
} from "@/lib/api";
import { TEXT } from "@/lib/i18n";
import { useAppSettings } from "@/components/providers";
import { BorsagyLogo } from "@/components/BorsagyLogo";
import type { AuthUser, LoginResponse } from "@/lib/types";
import { Notice } from "./ui";

export default function LoginPage({
  initialResetToken,
}: {
  initialResetToken: string;
}) {
  const router = useRouter();
  const { language, setLanguage, theme, toggleTheme } = useAppSettings();
  const t = TEXT[language];
  const [registering, setRegistering] = useState(false);
  const [resetView, setResetView] = useState<"login" | "forgot" | "reset">(
    initialResetToken ? "reset" : "login",
  );
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [resetEmail, setResetEmail] = useState("");
  const [resetToken, setResetToken] = useState(initialResetToken);
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [resetLoading, setResetLoading] = useState(false);
  const [resetError, setResetError] = useState<
    "authError" | "authValidationError" | "invalidResetToken" | "serverUnavailable" | null
  >(null);
  const [resetMessage, setResetMessage] = useState<"resetInstructions" | null>(null);
  const [loginSuccess, setLoginSuccess] = useState(false);
  const [error, setError] = useState<
    | "authError"
    | "duplicateEmail"
    | "authValidationError"
    | "wrongCredentials"
    | "serverUnavailable"
    | "sessionInvalidated"
    | null
  >(null);

  useEffect(() => {
    const handleSessionInvalidated = () => setError("sessionInvalidated");
    window.addEventListener("borsagy:session-invalidated", handleSessionInvalidated);
    return () =>
      window.removeEventListener("borsagy:session-invalidated", handleSessionInvalidated);
  }, []);

  useEffect(() => {
    let active = true;
    if (
      !getAuthToken() ||
      initialResetToken
    ) {
      return;
    }
    void apiFetch<AuthUser>("/auth/me")
      .then(() => {
        if (active) router.replace("/watchlist");
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [initialResetToken, router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setLoginSuccess(false);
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
    } catch (requestError) {
      if (!(requestError instanceof ApiError)) {
        setError("serverUnavailable");
      } else if (requestError.status === 409) {
        setError("duplicateEmail");
      } else if (requestError.status === 422) {
        setError("authValidationError");
      } else if (requestError.status === 401) {
        setError("wrongCredentials");
      } else if (requestError.status === 503) {
        setError("serverUnavailable");
      } else {
        setError("authError");
      }
    } finally {
      setLoading(false);
    }
  }

  async function requestPasswordReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setResetLoading(true);
    setResetError(null);
    setResetMessage(null);
    try {
      await apiFetch<{ message: string }>("/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email: resetEmail }),
      });
      setResetMessage("resetInstructions");
      setResetView("reset");
    } catch (requestError) {
      if (!(requestError instanceof ApiError) || requestError.status === 503) {
        setResetError("serverUnavailable");
      } else if (requestError.status === 422) {
        setResetError("authValidationError");
      } else {
        setResetError("authError");
      }
    } finally {
      setResetLoading(false);
    }
  }

  async function resetPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setResetLoading(true);
    setResetError(null);
    setResetMessage(null);
    try {
      await apiFetch<{ message: string }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token: resetToken, new_password: newPassword }),
      });
      clearAuthToken();
      const currentUrl = new URL(window.location.href);
      currentUrl.searchParams.delete("reset_token");
      window.history.replaceState({}, "", currentUrl);
      setEmail(resetEmail || email);
      setPassword(newPassword);
      setRegistering(false);
      setResetView("login");
      setLoginSuccess(true);
      setResetToken("");
      setError(null);
    } catch (requestError) {
      if (!(requestError instanceof ApiError) || requestError.status === 503) {
        setResetError("serverUnavailable");
      } else if (requestError.status === 400) {
        setResetError("invalidResetToken");
      } else if (requestError.status === 422) {
        setResetError("authValidationError");
      } else {
        setResetError("authError");
      }
    } finally {
      setResetLoading(false);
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
          {resetView === "forgot"
            ? t.forgotPasswordTitle
            : resetView === "reset"
              ? t.resetPassword
              : registering
                ? t.registerTitle
                : t.signInTitle}
        </h1>
        <p className="mt-2 text-sm leading-6 text-[var(--text-secondary)]">
          {resetView === "forgot"
            ? t.forgotPasswordDescription
            : resetView === "reset"
              ? t.resetPasswordDescription
              : registering
                ? t.registerDescription
                : t.signInDescription}
        </p>

        {resetView === "login" ? (
          <>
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
              {error ? <Notice>{t[error]}</Notice> : null}
              {loginSuccess ? (
                <Notice tone="success">{t.passwordResetSuccess}</Notice>
              ) : null}
              <button
                type="submit"
                disabled={loading}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-[#059669] px-5 font-semibold text-white transition hover:bg-[#047857] disabled:cursor-wait disabled:opacity-60"
              >
                {loading ? t.loggingIn : registering ? t.register : t.signIn}
              </button>
            </form>

            {!registering ? (
              <button
                type="button"
                onClick={() => {
                  setResetEmail(email);
                  setResetView("forgot");
                  setError(null);
                  setLoginSuccess(false);
                }}
                className="mt-4 min-h-10 w-full text-center text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
              >
                {t.forgotPassword}
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => {
                setRegistering((current) => !current);
                setError(null);
                setLoginSuccess(false);
              }}
              className="mt-3 min-h-11 w-full text-center text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
            >
              {registering ? t.switchToLogin : t.switchToRegister}
            </button>
          </>
        ) : resetView === "forgot" ? (
          <>
            <form onSubmit={requestPasswordReset} className="mt-6 space-y-4">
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
                  value={resetEmail}
                  onChange={(event) => setResetEmail(event.target.value)}
                />
              </label>
              {resetError ? <Notice>{t[resetError]}</Notice> : null}
              <button
                type="submit"
                disabled={resetLoading}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-[#059669] px-5 font-semibold text-white transition hover:bg-[#047857] disabled:cursor-wait disabled:opacity-60"
              >
                {resetLoading ? t.loading : t.sendResetLink}
              </button>
            </form>
            <button
              type="button"
              onClick={() => {
                setResetView("login");
                setResetError(null);
              }}
              className="mt-4 min-h-11 w-full text-center text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
            >
              {t.backToSignIn}
            </button>
          </>
        ) : (
          <>
            <form onSubmit={resetPassword} className="mt-6 space-y-4">
              {resetMessage ? (
                <Notice tone="success">{t[resetMessage]}</Notice>
              ) : null}
              <label className="block">
                <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">
                  {t.resetToken}
                </span>
                <input
                  className="field-control"
                  type="text"
                  autoComplete="off"
                  required
                  value={resetToken}
                  onChange={(event) => setResetToken(event.target.value)}
                />
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]">
                  {t.newPassword}
                </span>
                <input
                  className="field-control"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  maxLength={72}
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                />
              </label>
              {resetError ? <Notice>{t[resetError]}</Notice> : null}
              <button
                type="submit"
                disabled={resetLoading}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-[#059669] px-5 font-semibold text-white transition hover:bg-[#047857] disabled:cursor-wait disabled:opacity-60"
              >
                {resetLoading ? t.loading : t.resetPassword}
              </button>
            </form>
            <button
              type="button"
              onClick={() => {
                setResetView("forgot");
                setResetError(null);
                setResetMessage(null);
              }}
              className="mt-3 min-h-10 w-full text-center text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
            >
              {t.requestAnotherReset}
            </button>
            <button
              type="button"
              onClick={() => {
                setResetView("login");
                setResetError(null);
                setResetMessage(null);
              }}
              className="mt-2 min-h-11 w-full text-center text-sm font-semibold text-emerald-700 hover:text-emerald-600 dark:text-emerald-400"
            >
              {t.backToSignIn}
            </button>
          </>
        )}
        <Link href="/" className="sr-only">
          {t.appName}
        </Link>
      </section>
    </main>
  );
}
