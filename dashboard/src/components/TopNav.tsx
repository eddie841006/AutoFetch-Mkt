import React from "react";
import {
  Activity,
  BarChart3,
  Bitcoin,
  Calendar,
  Globe2,
  Landmark,
  Lightbulb,
  Moon,
  Sun,
} from "lucide-react";
import type { DaySummary, NavTab } from "../types/dashboard";
import { RiskBadge, riskDotClass } from "./RiskBadge";

interface TopNavProps {
  activeTab: NavTab;
  onTabChange: (tab: NavTab) => void;
  dates: DaySummary[];
  selectedDate: string;
  onDateChange: (date: string) => void;
  currentSummary: DaySummary | undefined;
  ideasCount?: number;
  onOpenHealth: () => void;
  darkMode: boolean;
  onToggleTheme: () => void;
}

const TABS: Array<{ id: NavTab; label: string; shortLabel: string; icon: React.ReactNode }> = [
  { id: "all", label: "跨市場總覽", shortLabel: "總覽", icon: <Globe2 className="h-4 w-4" /> },
  {
    id: "crypto_onchain",
    label: "區塊鏈與衍生品",
    shortLabel: "區塊鏈",
    icon: <Bitcoin className="h-4 w-4" />,
  },
  {
    id: "macro_us_fx",
    label: "美股・總經・匯率",
    shortLabel: "美股總經",
    icon: <BarChart3 className="h-4 w-4" />,
  },
  {
    id: "equities_tw",
    label: "台股與三大法人",
    shortLabel: "台股",
    icon: <Landmark className="h-4 w-4" />,
  },
  {
    id: "ideas",
    label: "商機點子庫",
    shortLabel: "商機點子",
    icon: <Lightbulb className="h-4 w-4" />,
  },
];

export const TopNav: React.FC<TopNavProps> = ({
  activeTab,
  onTabChange,
  dates,
  selectedDate,
  onDateChange,
  currentSummary,
  ideasCount,
  onOpenHealth,
  darkMode,
  onToggleTheme,
}) => {
  const health = currentSummary?.source_health_summary;
  const hasIssue = (health?.failed ?? 0) > 0;

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 dark:border-slate-800/90 bg-white/85 dark:bg-[#080c14]/90 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          {/* Brand + Risk */}
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 text-white font-bold shadow-sm">
              AF
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm sm:text-base font-bold tracking-tight text-slate-900 dark:text-slate-100">
                  AutoFetch-Mkt 情報戰情室
                </h1>
                {currentSummary && <RiskBadge level={currentSummary.risk_level} />}
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                每日跨市場排程數據 × AI 盤後簡報（全站綠漲紅跌）
              </p>
            </div>
          </div>

          {/* Controls */}
          <div className="flex items-center gap-2">
            {/* Date Picker */}
            <div className="relative flex items-center">
              <Calendar className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-slate-400" />
              <select
                aria-label="選擇歷史日期"
                value={selectedDate}
                onChange={(e) => onDateChange(e.target.value)}
                className="font-num appearance-none rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#111827] pl-8 pr-7 py-1.5 text-xs font-semibold text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-500/40 cursor-pointer"
              >
                {dates.map((d) => (
                  <option key={d.date} value={d.date}>
                    {d.date} {d.risk_level === "red" ? "🔴" : d.risk_level === "yellow" ? "🟡" : d.risk_level === "green" ? "🟢" : "⚪"}
                  </option>
                ))}
              </select>
            </div>

            {/* Source Health Pill */}
            <button
              type="button"
              onClick={onOpenHealth}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                hasIssue
                  ? "border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300"
                  : "border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#111827] text-slate-700 dark:text-slate-200 hover:border-sky-500/50"
              }`}
              title="檢視 25 個資料來源健康度"
            >
              <Activity className="h-3.5 w-3.5 text-emerald-500" />
              <span className="font-num hidden sm:inline">
                {health ? `${health.success}/${health.total} 來源` : "來源狀態"}
              </span>
            </button>

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={onToggleTheme}
              className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#111827] p-1.5 text-slate-600 dark:text-slate-300 hover:text-sky-500 transition-colors cursor-pointer"
              title={darkMode ? "切換淺色模式" : "切換深色模式"}
              aria-label="切換深淺主題"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {/* Tabs */}
        <nav className="flex items-center gap-1 overflow-x-auto pb-0.5 -mb-px no-scrollbar">
          {TABS.map((tab) => {
            const isActive = activeTab === tab.id;
            const domainRisk =
              tab.id === "ideas"
                ? undefined
                : tab.id === "all"
                ? currentSummary?.risk_level
                : currentSummary?.domain_risks[tab.id];
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`relative inline-flex items-center gap-2 px-3.5 py-2.5 text-xs sm:text-sm font-semibold whitespace-nowrap border-b-2 transition-colors cursor-pointer ${
                  isActive
                    ? "border-sky-500 text-sky-600 dark:text-sky-400"
                    : "border-transparent text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200"
                }`}
              >
                {tab.icon}
                <span className="hidden sm:inline">{tab.label}</span>
                <span className="sm:hidden">{tab.shortLabel}</span>
                {domainRisk && (
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${riskDotClass(domainRisk)}`}
                  />
                )}
                {tab.id === "ideas" && typeof ideasCount === "number" && ideasCount > 0 && (
                  <span className="font-num rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-300 px-1.5 py-0.5 text-[10px] font-bold">
                    {ideasCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
};
