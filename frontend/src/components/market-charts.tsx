"use client";

import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  type Time,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { ChartData, Language, Theme } from "@/lib/types";

type ChartKind = "price" | "rsi" | "relative";

function chartTime(timestamp: string): Time {
  return timestamp.slice(0, 10) as Time;
}

export function MarketChart({
  data,
  language,
  theme,
  kind,
  ariaLabel,
  supportLabel,
  resistanceLabel,
}: {
  data: ChartData;
  language: Language;
  theme: Theme;
  kind: ChartKind;
  ariaLabel: string;
  supportLabel: string;
  resistanceLabel: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const dark = theme === "dark";
    const canvas = dark ? "#111114" : "#ffffff";
    const grid = dark ? "#27272a" : "#e2e8f0";
    const foreground = dark ? "#a1a1aa" : "#64748b";
    const chart = createChart(container, {
      width: container.clientWidth,
      height: kind === "price" ? 350 : 230,
      layout: {
        background: { type: ColorType.Solid, color: canvas },
        textColor: foreground,
        fontFamily:
          language === "ar"
            ? "var(--font-cairo), sans-serif"
            : "var(--font-jakarta), sans-serif",
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: grid },
        horzLines: { color: grid },
      },
      rightPriceScale: { borderColor: grid },
      timeScale: { borderColor: grid, timeVisible: true, secondsVisible: false },
      localization: { locale: language === "ar" ? "ar-EG" : "en-EG" },
      crosshair: {
        vertLine: { color: dark ? "#71717a" : "#94a3b8", labelBackgroundColor: "#10b981" },
        horzLine: { color: dark ? "#71717a" : "#94a3b8", labelBackgroundColor: "#10b981" },
      },
    });

    if (kind === "price") {
      const candleSeries = chart.addSeries(CandlestickSeries, {
        upColor: "#10b981",
        downColor: "#f43f5e",
        borderVisible: false,
        wickUpColor: "#10b981",
        wickDownColor: "#f43f5e",
        priceLineVisible: false,
      });
      const volumeSeries = chart.addSeries(HistogramSeries, {
        priceFormat: { type: "volume" },
        priceScaleId: "volume",
        lastValueVisible: false,
        priceLineVisible: false,
      });
      chart.priceScale("volume").applyOptions({
        scaleMargins: { top: 0.82, bottom: 0 },
        borderVisible: false,
      });
      candleSeries.setData(
        data.candles.map((candle) => ({
          time: chartTime(candle.timestamp),
          open: candle.open,
          high: candle.high,
          low: candle.low,
          close: candle.close,
        })),
      );
      volumeSeries.setData(
        data.candles.map((candle) => ({
          time: chartTime(candle.timestamp),
          value: candle.volume,
          color: candle.close >= candle.open ? "#10b98180" : "#f43f5e80",
        })),
      );
      data.nearest_supports.slice(0, 2).forEach((level, index) => {
        candleSeries.createPriceLine({
          price: level.price,
          color: "#10b981",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: `${supportLabel} ${index + 1}`,
        });
      });
      data.nearest_resistances.slice(0, 2).forEach((level, index) => {
        candleSeries.createPriceLine({
          price: level.price,
          color: "#f43f5e",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: `${resistanceLabel} ${index + 1}`,
        });
      });
    } else {
      const series = chart.addSeries(LineSeries, {
        color: kind === "rsi" ? "#3b82f6" : "#10b981",
        lineWidth: 2,
        priceLineVisible: false,
        lastValueVisible: true,
      });
      const points =
        kind === "rsi"
          ? data.rsi_14
              .filter((point): point is { timestamp: string; value: number } =>
                point.value != null,
              )
              .map((point) => ({ time: chartTime(point.timestamp), value: point.value }))
          : data.egx30_relative
              .filter(
                (point): point is { timestamp: string; relative_pct: number } =>
                  point.relative_pct != null,
              )
              .map((point) => ({
                time: chartTime(point.timestamp),
                value: point.relative_pct,
              }));
      series.setData(points);
      if (kind === "rsi") {
        [30, 70].forEach((price) => {
          series.createPriceLine({
            price,
            color: dark ? "#52525b" : "#cbd5e1",
            lineWidth: 1,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: false,
            title: "",
          });
        });
      } else {
        series.createPriceLine({
          price: 0,
          color: dark ? "#52525b" : "#cbd5e1",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: false,
          title: "",
        });
      }
    }

    chart.timeScale().fitContent();
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width) chart.applyOptions({ width });
    });
    observer.observe(container);
    return () => {
      observer.disconnect();
      chart.remove();
    };
  }, [ariaLabel, data, kind, language, resistanceLabel, supportLabel, theme]);

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={ariaLabel}
      className="w-full overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)]"
    />
  );
}
