"use client";

import { useAppSettings } from "@/components/providers";

export function BorsagyLogo({
  size = "md",
}: {
  size?: "sm" | "md";
}) {
  const { language } = useAppSettings();
  const small = size === "sm";

  return (
    <span className="inline-flex min-w-0 items-center gap-3">
      <svg
        aria-hidden="true"
        className={`shrink-0 ${small ? "size-10" : "size-12"}`}
        viewBox="0 0 48 48"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <rect x="1" y="1" width="46" height="46" rx="15" fill="#10B981" />
        <path
          d="M14 31V21M14 21H20V31H14ZM24 27V16M24 16H30V27H24Z"
          stroke="white"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path
          d="M10 35H18L22 29L27 32L32 20L38 23"
          stroke="white"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M34 19L38.5 22.5L37 16.8"
          stroke="white"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="truncate text-lg font-bold tracking-tight text-[var(--text-primary)]">
        {language === "ar" ? "بورصجي" : "Borsagy"}
      </span>
    </span>
  );
}
