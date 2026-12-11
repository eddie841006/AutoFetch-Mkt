import React from "react";
import type { RiskLevel } from "../types/dashboard";

const RISK_META: Record<
  string,
  { dot: string; badge: string; label: string }
> = {
  red: {
    dot: "bg-rose-500 shadow-[0_0_8px_rgba(244,63,94,0.65)]",
    badge:
      "bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/35",
    label: "紅燈警戒",
  },
  yellow: {
    dot: "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.6)]",
    badge:
      "bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/35",
    label: "黃燈震盪",
  },
  green: {
    dot: "bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.6)]",
    badge:
      "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/35",
    label: "綠燈平穩",
  },
};

export function riskDotClass(level: RiskLevel | undefined): string {
  return RISK_META[String(level ?? "")]?.dot ?? "bg-slate-400";
}

interface RiskBadgeProps {
  level: RiskLevel | undefined;
  text?: string;
  size?: "sm" | "md";
}

export const RiskBadge: React.FC<RiskBadgeProps> = ({
  level,
  text,
  size = "sm",
}) => {
  const key = String(level ?? "unknown").toLowerCase();
  const meta = RISK_META[key] ?? {
    dot: "bg-slate-400",
    badge:
      "bg-slate-500/15 text-slate-600 dark:text-slate-300 border border-slate-500/30",
    label: "尚無燈號",
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full font-semibold ${meta.badge} ${
        size === "md" ? "px-3 py-1 text-xs" : "px-2.5 py-0.5 text-[11px]"
      }`}
    >
      <span className={`h-2 w-2 rounded-full ${meta.dot}`} />
      <span>{text ?? meta.label}</span>
    </span>
  );
};

export const ImpactBadge: React.FC<{ impact: string }> = ({ impact }) => {
  const normalized = impact.trim();
  let cls =
    "bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30";
  if (normalized.includes("偏多") || normalized.includes("利多")) {
    cls =
      "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30";
  } else if (normalized.includes("偏空") || normalized.includes("利空")) {
    cls =
      "bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30";
  }
  return (
    <span
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ${cls}`}
    >
      {normalized}
    </span>
  );
};
