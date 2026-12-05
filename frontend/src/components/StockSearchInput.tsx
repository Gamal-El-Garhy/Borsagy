"use client";

import { Search } from "lucide-react";
import { useId, useMemo, useState, type KeyboardEvent } from "react";
import { TEXT } from "@/lib/i18n";
import type { Language, Stock } from "@/lib/types";

interface StockSearchInputProps {
  stocks: Stock[];
  value: string;
  onChange: (ticker: string) => void;
  language: Language;
  label: string;
  placeholder?: string;
  disabled?: boolean;
}

export function StockSearchInput({
  stocks,
  value,
  onChange,
  language,
  label,
  placeholder,
  disabled = false,
}: StockSearchInputProps) {
  const t = TEXT[language];
  const inputId = useId();
  const listId = useId();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const selectedStock = stocks.find((stock) => stock.ticker === value);
  const selectedName = selectedStock
    ? language === "ar"
      ? selectedStock.name_ar
      : selectedStock.name_en
    : value;
  const filteredStocks = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return stocks
      .filter((stock) => {
        if (!needle) return true;
        return [stock.ticker, stock.name_ar, stock.name_en].some((text) =>
          text.toLocaleLowerCase().includes(needle),
        );
      })
      .slice(0, 20);
  }, [query, stocks]);

  function chooseStock(stock: Stock) {
    onChange(stock.ticker);
    setQuery("");
    setOpen(false);
    setActiveIndex(0);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      setOpen(false);
    } else if (event.key === "ArrowDown" && filteredStocks.length) {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((current) => Math.min(current + 1, filteredStocks.length - 1));
    } else if (event.key === "ArrowUp" && filteredStocks.length) {
      event.preventDefault();
      setActiveIndex((current) => Math.max(current - 1, 0));
    } else if (event.key === "Enter" && open && filteredStocks[activeIndex]) {
      event.preventDefault();
      chooseStock(filteredStocks[activeIndex]);
    }
  }

  return (
    <div
      className="relative min-w-0"
      onBlur={(event) => {
        const nextTarget = event.relatedTarget;
        if (!(nextTarget instanceof Node) || !event.currentTarget.contains(nextTarget)) {
          setOpen(false);
        }
      }}
    >
      <label
        htmlFor={inputId}
        className="mb-2 block text-sm font-semibold text-[var(--text-secondary)]"
      >
        {label}
      </label>
      <div className="relative">
        <Search
          aria-hidden="true"
          className="pointer-events-none absolute start-3.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)]"
          size={18}
        />
        <input
          id={inputId}
          className="field-control ps-11 pe-4 py-2.5"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open && !disabled}
          aria-controls={listId}
          aria-activedescendant={
            open && filteredStocks[activeIndex]
              ? `${listId}-${activeIndex}`
              : undefined
          }
          aria-label={label}
          autoComplete="off"
          disabled={disabled}
          placeholder={placeholder ?? t.searchStocks}
          value={open ? query : selectedName}
          onFocus={() => {
            setQuery("");
            setOpen(true);
          }}
          onChange={(event) => {
            setQuery(event.target.value);
            setActiveIndex(0);
            setOpen(true);
          }}
          onKeyDown={handleKeyDown}
        />
        {open && !disabled ? (
          <div
            id={listId}
            role="listbox"
            className="absolute inset-x-0 top-full z-50 mt-2 max-h-72 overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--surface)] p-1.5 shadow-xl"
          >
            {filteredStocks.length ? (
              filteredStocks.map((stock, index) => {
                const name = language === "ar" ? stock.name_ar : stock.name_en;
                return (
                  <button
                    type="button"
                    role="option"
                    aria-selected={stock.ticker === value}
                    id={`${listId}-${index}`}
                    key={stock.ticker}
                    onMouseDown={(event) => event.preventDefault()}
                    onMouseEnter={() => setActiveIndex(index)}
                    onClick={() => chooseStock(stock)}
                    className={`flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-start text-sm transition ${
                      index === activeIndex
                        ? "bg-[var(--surface-muted)] text-[var(--text-primary)]"
                        : "text-[var(--text-secondary)] hover:bg-[var(--surface-muted)]"
                    }`}
                  >
                    <span className="min-w-0 truncate font-semibold">{name}</span>
                    <span className="shrink-0 text-xs text-[var(--text-muted)]">{stock.ticker}</span>
                  </button>
                );
              })
            ) : (
              <p className="px-3 py-4 text-sm text-[var(--text-muted)]">{t.noSearchResults}</p>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}
