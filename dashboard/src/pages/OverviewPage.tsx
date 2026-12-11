import React, { useMemo, useState } from "react";
import {
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ExternalLink,
  Newspaper,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import type {
  DailyDashboardBundle,
  DomainTab,
  HistoryPoint,
  MacroEvent,
} from "../types/dashboard";
import {
  formatEtfFlowM,
  formatNumber,
  formatPrice,
  formatShortTaipeiTime,
  formatSignedPct,
  trendTextClass,
} from "../utils/format";
import { BriefReader } from "../components/BriefReader";
import { EChartBox } from "../components/EChartBox";
import { ImpactBadge, RiskBadge } from "../components/RiskBadge";
import type * as echarts from "echarts";

interface OverviewPageProps {
  bundle: DailyDashboardBundle;
  history: HistoryPoint[];
  darkMode: boolean;
  onNavigateTab: (tab: DomainTab) => void;
}

const NEWS_CATEGORIES: Array<{ key: string; label: string }> = [
  { key: "all", label: "全部" },
  { key: "macro", label: "總經央行" },
  { key: "us_stocks", label: "美股科技" },
  { key: "tw_stocks", label: "台灣股市" },
  { key: "crypto", label: "加密監管" },
];

export const OverviewPage: React.FC<OverviewPageProps> = ({
  bundle,
  history,
  darkMode,
  onNavigateTab,
}) => {
  const [newsFilter, setNewsFilter] = useState<string>("all");

  const { summary, briefs, domains } = bundle;
  const km = summary.key_metrics;
  const overviewFm = briefs.all?.frontmatter ?? {};
  const takeaways = overviewFm.takeaways ?? [];

  // 彙整所有不重複頭條（優先使用總覽簡報，再補各領域簡報）
  const allNews = useMemo(() => {
    const seen = new Set<string>();
    const list = [
      ...(overviewFm.top_news ?? []),
      ...(briefs.macro_us_fx?.frontmatter?.top_news ?? []),
      ...(briefs.equities_tw?.frontmatter?.top_news ?? []),
      ...(briefs.crypto_onchain?.frontmatter?.top_news ?? []),
    ];
    return list.filter((item) => {
      const k = item.title.trim();
      if (!k || seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }, [overviewFm.top_news, briefs]);

  const filteredNews =
    newsFilter === "all"
      ? allNews
      : allNews.filter((n) => n.category === newsFilter);

  const upcomingEvents = useMemo(() => {
    const merged: MacroEvent[] = [
      ...(domains.macro_us_fx?.upcoming_global_macro_48h ?? []),
      ...(domains.crypto_onchain?.module_d_events_catalysts?.upcoming_us_macro_48h ?? []),
    ];
    const seen = new Set<string>();
    return merged.filter((ev) => {
      const k = `${ev.time_taipei}_${ev.name}`;
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }, [domains]);

  const multiDayChartOption = useMemo<echarts.EChartsOption | null>(() => {
    if (history.length < 2) return null;
    const axisColor = darkMode ? "#94a3b8" : "#475569";
    const gridLine = darkMode ? "#1e293b" : "#e2e8f0";
    return {
      tooltip: { trigger: "axis" },
      legend: {
        top: 0,
        textStyle: { color: axisColor, fontSize: 11 },
      },
      grid: { left: 52, right: 52, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: history.map((h) => h.date.slice(5)),
        axisLabel: { color: axisColor, fontSize: 11 },
        axisLine: { lineStyle: { color: gridLine } },
      },
      yAxis: [
        {
          type: "value",
          name: "BTC ($)",
          nameTextStyle: { color: axisColor, fontSize: 10 },
          axisLabel: { color: axisColor, fontSize: 10 },
          splitLine: { lineStyle: { color: gridLine } },
        },
        {
          type: "value",
          name: "恐懼貪婪",
          min: 0,
          max: 100,
          nameTextStyle: { color: axisColor, fontSize: 10 },
          axisLabel: { color: axisColor, fontSize: 10 },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "BTC 現貨",
          type: "line",
          smooth: true,
          data: history.map((h) => h.btc_price_usd ?? null),
          lineStyle: { color: "#38bdf8", width: 2.5 },
          itemStyle: { color: "#38bdf8" },
        },
        {
          name: "恐懼貪婪",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          data: history.map((h) => h.fear_greed_index ?? null),
          lineStyle: { color: "#f59e0b", width: 2, type: "dashed" },
          itemStyle: { color: "#f59e0b" },
        },
      ],
    };
  }, [history, darkMode]);

  const kpiCards = [
    {
      label: "S&P 500 (_SPX)",
      value: formatNumber(km.spx_price, 2),
      sub: `IV30 ${formatNumber(km.spx_iv30, 2)} ｜ P/C ${formatNumber(km.spx_put_call_oi_ratio, 2)}`,
      accentClass: "text-slate-900 dark:text-slate-100",
      tab: "macro_us_fx" as DomainTab,
    },
    {
      label: "美債 10Y / USD・JPY",
      value: km.usd_jpy != null ? formatNumber(km.usd_jpy, 2) : "—",
      sub:
        km.us10y_yield_pct != null
          ? `US10Y ${km.us10y_yield_pct}% ｜ DXY ${formatNumber(km.dxy_index, 2)}`
          : `USD/CNY ${formatNumber(km.usd_cny, 3)}`,
      accentClass: "text-slate-900 dark:text-slate-100",
      tab: "macro_us_fx" as DomainTab,
    },
    {
      label: "台積電 (2330)",
      value: km.tsmc_2330_close != null ? `${formatNumber(km.tsmc_2330_close, 1)} TWD` : "—",
      sub:
        km.taiex_close != null
          ? `加權 ${formatNumber(km.taiex_close, 1)} (${formatSignedPct(km.taiex_change_pct)})`
          : `漲跌 ${km.tsmc_2330_change ?? "—"}`,
      accentClass: trendTextClass(km.tsmc_2330_change),
      tab: "equities_tw" as DomainTab,
    },
    {
      label: "BTC 現貨 (24h)",
      value: formatPrice(km.btc_price_usd),
      sub: `24h ${formatSignedPct(km.btc_change_24h_pct)} ｜ ETH ${formatPrice(km.eth_price_usd)}`,
      accentClass: trendTextClass(km.btc_change_24h_pct),
      tab: "crypto_onchain" as DomainTab,
    },
    {
      label: "美國 BTC 現貨 ETF",
      value: formatEtfFlowM(km.btc_etf_latest_m),
      sub: `ETH ETF ${formatEtfFlowM(km.eth_etf_latest_m)}`,
      accentClass: trendTextClass(km.btc_etf_latest_m),
      tab: "crypto_onchain" as DomainTab,
    },
    {
      label: "加密恐懼貪婪指數",
      value: km.fear_greed_index != null ? `${km.fear_greed_index} / 100` : "—",
      sub: km.fear_greed_label ?? "Alternative.me",
      accentClass:
        (km.fear_greed_index ?? 50) <= 25
          ? "text-rose-600 dark:text-rose-400"
          : (km.fear_greed_index ?? 50) >= 75
          ? "text-emerald-600 dark:text-emerald-400"
          : "text-amber-600 dark:text-amber-400",
      tab: "crypto_onchain" as DomainTab,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Global Risk Banner */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-gradient-to-br from-white via-white to-slate-50 dark:from-[#101726] dark:via-[#101726] dark:to-[#0c1322] p-5 sm:p-6 shadow-xs">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <RiskBadge level={summary.risk_level} size="md" />
              <span className="font-num text-xs text-slate-500 dark:text-slate-400">
                基準日 {summary.date} ｜ 資料快照 {formatShortTaipeiTime(summary.muse_data_timestamp)}
              </span>
            </div>
            <h2 className="text-lg sm:text-xl font-bold text-slate-900 dark:text-slate-50 leading-snug">
              {summary.risk_label}
            </h2>
          </div>

          {/* 3 Domain Quick Jump Cards */}
          <div className="flex flex-wrap gap-2">
            {(
              [
                { key: "crypto_onchain", label: "區塊鏈" },
                { key: "macro_us_fx", label: "美股總經" },
                { key: "equities_tw", label: "台股籌碼" },
              ] as const
            ).map((d) => (
              <button
                key={d.key}
                type="button"
                onClick={() => onNavigateTab(d.key)}
                className="group inline-flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700/80 bg-white/80 dark:bg-slate-900/70 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:border-sky-500/60 transition-all cursor-pointer"
              >
                <span>{d.label}</span>
                <RiskBadge level={summary.domain_risks[d.key]} />
                <ArrowRight className="h-3.5 w-3.5 text-slate-400 group-hover:translate-x-0.5 transition-transform" />
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* 6 Core Cross-Asset KPI Cards */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
        {kpiCards.map((card) => (
          <button
            key={card.label}
            type="button"
            onClick={() => onNavigateTab(card.tab)}
            className="text-left rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4 hover:border-sky-500/50 transition-all cursor-pointer group"
          >
            <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
              <span className="font-medium">{card.label}</span>
              <ArrowRight className="h-3.5 w-3.5 opacity-0 group-hover:opacity-100 text-sky-500 transition-opacity" />
            </div>
            <div className={`mt-1.5 font-num text-2xl font-bold tracking-tight ${card.accentClass}`}>
              {card.value}
            </div>
            <div className="mt-1 font-num text-xs text-slate-500 dark:text-slate-400 truncate">
              {card.sub}
            </div>
          </button>
        ))}
      </section>

      {/* Takeaways + 48h Macro Calendar */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* 3 Key Takeaways */}
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <div className="flex items-center gap-2 mb-3.5">
            <CheckCircle2 className="h-4 w-4 text-sky-500" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              今日跨市場核心研判與風控重點
            </h3>
          </div>
          {takeaways.length > 0 ? (
            <ol className="space-y-3">
              {takeaways.map((item, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/60 dark:border-slate-800/80 p-3.5 text-sm leading-relaxed text-slate-700 dark:text-slate-200"
                >
                  <span className="font-num flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-sky-500/15 text-xs font-bold text-sky-600 dark:text-sky-400">
                    0{idx + 1}
                  </span>
                  <span>{item}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-xs text-slate-500">尚未載入本日 AI 重點摘要。</p>
          )}
        </div>

        {/* Upcoming 48h Events */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <div className="flex items-center gap-2 mb-3.5">
            <CalendarClock className="h-4 w-4 text-amber-500" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              未來 48 小時關鍵總經事件
            </h3>
          </div>
          {upcomingEvents.length > 0 ? (
            <div className="space-y-3">
              {upcomingEvents.map((ev, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-num text-xs font-semibold text-sky-600 dark:text-sky-400">
                      {ev.time_taipei} TST
                    </span>
                    <span
                      className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${
                        ev.impact === "High"
                          ? "bg-rose-500/15 text-rose-600 dark:text-rose-300"
                          : "bg-amber-500/15 text-amber-600 dark:text-amber-300"
                      }`}
                    >
                      {ev.currency} · {ev.impact}
                    </span>
                  </div>
                  <div className="mt-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {ev.name}
                  </div>
                  {(ev.forecast || ev.previous) && (
                    <div className="mt-1.5 font-num text-xs text-slate-500 dark:text-slate-400">
                      預測 {ev.forecast ?? "—"} ｜ 前值 {ev.previous ?? "—"}
                    </div>
                  )}
                  {ev.url && (
                    <a
                      href={ev.url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-2 inline-flex items-center gap-1 text-[11px] text-sky-600 dark:text-sky-400 hover:underline"
                    >
                      事件來源 <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500">未來 48 小時暫無高影響總經排程。</p>
          )}
        </div>
      </section>

      {/* Multi-day trend chart (auto-enabled once >= 2 days synced) */}
      {multiDayChartOption && (
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              {(km.btc_change_24h_pct ?? 0) >= 0 ? (
                <TrendingUp className="h-4 w-4 text-emerald-500" />
              ) : (
                <TrendingDown className="h-4 w-4 text-rose-500" />
              )}
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                跨日追蹤趨勢（已累積 {history.length} 天）
              </h3>
            </div>
          </div>
          <EChartBox option={multiDayChartOption} height={240} />
        </section>
      )}

      {/* Top News Feed */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2">
            <Newspaper className="h-4 w-4 text-sky-500" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              近 24–72 小時全球重要頭條精選（{filteredNews.length}）
            </h3>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {NEWS_CATEGORIES.map((cat) => (
              <button
                key={cat.key}
                type="button"
                onClick={() => setNewsFilter(cat.key)}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                  newsFilter === cat.key
                    ? "bg-sky-500 text-white"
                    : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
                }`}
              >
                {cat.label}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {filteredNews.map((item, idx) => (
            <article
              key={idx}
              className="rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3.5 flex flex-col justify-between gap-2.5"
            >
              <div className="flex items-start justify-between gap-2.5">
                <p className="text-sm font-medium text-slate-800 dark:text-slate-100 leading-snug">
                  {item.title}
                </p>
                <ImpactBadge impact={item.impact} />
              </div>
              <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                <span className="uppercase tracking-wide font-semibold text-sky-600 dark:text-sky-400">
                  {NEWS_CATEGORIES.find((c) => c.key === item.category)?.label ?? item.category}
                </span>
                <span>{item.source}</span>
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* Full Overview Brief */}
      <BriefReader title="跨市場每日情報總覽簡報" slot={briefs.all} defaultExpanded={false} />
    </div>
  );
};
