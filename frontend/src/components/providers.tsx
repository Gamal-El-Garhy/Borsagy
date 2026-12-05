"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import type { DashboardMode, Language, Theme } from "@/lib/types";

interface AppContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  theme: Theme;
  toggleTheme: () => void;
  mode: DashboardMode;
  setMode: (mode: DashboardMode) => void;
  refreshCount: number;
  refreshNow: () => void;
  autoRefresh: boolean;
  toggleAutoRefresh: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

const LANGUAGES: readonly Language[] = ["en", "ar"];
const THEMES: readonly Theme[] = ["light", "dark"];
const MODES: readonly DashboardMode[] = ["investor", "analyst"];

function isAllowedValue<T extends string>(
  value: string | null,
  allowedValues: readonly T[],
): value is T {
  return value !== null && allowedValues.some((allowed) => allowed === value);
}

function useStoredValue<T extends string>(
  key: string,
  defaultValue: T,
  allowedValues: readonly T[],
): [T, (value: T) => void] {
  const subscribe = useCallback((onStoreChange: () => void) => {
    window.addEventListener("borsagy:settings-changed", onStoreChange);
    window.addEventListener("storage", onStoreChange);
    return () => {
      window.removeEventListener("borsagy:settings-changed", onStoreChange);
      window.removeEventListener("storage", onStoreChange);
    };
  }, []);
  const getSnapshot = useCallback(() => {
    const stored = window.localStorage.getItem(key);
    return isAllowedValue(stored, allowedValues) ? stored : defaultValue;
  }, [allowedValues, defaultValue, key]);
  const getServerSnapshot = useCallback(() => defaultValue, [defaultValue]);
  const value = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot) as T;
  const setValue = useCallback(
    (nextValue: T) => {
      window.localStorage.setItem(key, nextValue);
      window.dispatchEvent(new Event("borsagy:settings-changed"));
    },
    [key],
  );
  return [value, setValue];
}

export function AppProviders({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useStoredValue<Language>(
    "borsagy_language",
    "en",
    LANGUAGES,
  );
  const [theme, setTheme] = useStoredValue<Theme>(
    "borsagy_theme",
    "dark",
    THEMES,
  );
  const [mode, setMode] = useStoredValue<DashboardMode>(
    "borsagy_mode",
    "investor",
    MODES,
  );
  const [refreshCount, setRefreshCount] = useState(0);
  const [autoRefresh, setAutoRefresh] = useState(true);

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  }, [language]);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = window.setInterval(() => {
      setRefreshCount((count) => count + 1);
    }, 60_000);
    return () => window.clearInterval(timer);
  }, [autoRefresh]);

  const refreshNow = useCallback(() => {
    setRefreshCount((count) => count + 1);
  }, []);
  const toggleTheme = useCallback(
    () => setTheme(theme === "dark" ? "light" : "dark"),
    [setTheme, theme],
  );
  const toggleAutoRefresh = useCallback(() => {
    setAutoRefresh((current) => !current);
  }, []);

  const value = useMemo(
    () => ({
      language,
      setLanguage,
      theme,
      toggleTheme,
      mode,
      setMode,
      refreshCount,
      refreshNow,
      autoRefresh,
      toggleAutoRefresh,
    }),
    [
      autoRefresh,
      language,
      mode,
      refreshCount,
      refreshNow,
      setLanguage,
      setMode,
      theme,
      toggleAutoRefresh,
      toggleTheme,
    ],
  );
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useAppSettings(): AppContextValue {
  const context = useContext(AppContext);
  if (!context) throw new Error("useAppSettings must be used within AppProviders");
  return context;
}
