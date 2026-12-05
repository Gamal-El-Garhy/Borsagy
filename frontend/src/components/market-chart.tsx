"use client";

import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineStyle,
  createChart,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { Copy } from "@/lib/i18n";
import type { ChartData, Language } from "@/lib/types";

export default function MarketChart({
  data,
  copy,
  language,
}: {
  data: ChartData;
  copy: Copy;
  language: Language;
}) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || data.candles.length === 0) return;

    const chart = createChart(container, {
      width: container.clientWidth,
      height: 330,
      layout: {
        background: { type: ColorType.Solid, color: "#141821" },
        textColor: "#a7b0c0",
        fontFamily:
          language === "ar"
            ? "var(--font-cairo), sans-serif"
            : "var(--font-jakarta), sans-serif",
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: "#232836" },
        horzLines: { color: "#232836" },
      },
      rightPriceScale: {
        borderColor: "#303747",
      },
      timeScale: {
        borderColor: "#303747",
        timeVisible: true,
        secondsVisible: false,
      },
      localization: {
        locale: language === "ar" ? "ar-EG" : "en-EG",
      },
      crosshair: {
        vertLine: { color: "#64748b", labelBackgroundColor: "#283141" },
        horzLine: { color: "#64748b", labelBackgroundColor: "#283141" },
      },
    });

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
        time: candle.timestamp.slice(0, 10),
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
      })),
    );
    volumeSeries.setData(
      data.candles.map((candle) => ({
        time: candle.timestamp.slice(0, 10),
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
        title: `${copy.supportLine} ${index + 1}`,
      });
    });
    data.nearest_resistances.slice(0, 2).forEach((level, index) => {
      candleSeries.createPriceLine({
        price: level.price,
        color: "#f43f5e",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: `${copy.resistanceLine} ${index + 1}`,
      });
    });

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
  }, [copy.resistanceLine, copy.supportLine, data, language]);

  if (!data.candles.length) {
    return (
      <div className="flex h-[330px] items-center justify-center rounded-xl border border-[#232836] bg-[#141821] px-4 text-center text-sm text-slate-400">
        {copy.noData}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={language === "ar" ? "رسم الشموع وحجم التداول" : "Candlestick price and trading volume chart"}
      className="min-h-[330px] w-full overflow-hidden rounded-xl border border-[#232836] bg-[#141821]"
    />
  );
}
