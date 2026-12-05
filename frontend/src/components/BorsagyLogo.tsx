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
        <rect x="1" y="1" width="46" height="46" rx="14" fill="#059669" />
        <rect x="10" y="27" width="6" height="10" rx="3" fill="white" />
        <rect x="21" y="20" width="6" height="17" rx="3" fill="white" />
        <rect x="32" y="12" width="6" height="25" rx="3" fill="white" />
      </svg>
      <span className="truncate text-lg font-bold tracking-tight text-[var(--text-primary)]">
        {language === "ar" ? "بورصجي" : "Borsagy"}
      </span>
    </span>
  );
}
