import React, { useMemo, useState } from "react";
import { ArrowUpDown } from "lucide-react";
import type * as echarts from "echarts";
import type { DailyDashboardBundle, TwseWatchlistRow } from "../types/dashboard";
import {
  formatNumber,
  formatSignedNumber,
  formatSignedPct,
  formatTwdBillion,
  trendBgBadgeClass,
  trendTextClass,
} from "../utils/format";
import { BriefReader } from "../components/BriefReader";
import { EChartBox } from "../components/EChartBox";
import { RiskBadge } from "../components/RiskBadge";

interface TaiwanPageProps {
  bundle: DailyDashboardBundle;
  darkMode: boolean;
}

type SortKey = "code" | "close" | "changePct" | "trade_value" | "pe_ratio" | "dividend_yield";

export const TaiwanPage: React.FC<TaiwanPageProps> = ({ bundle, darkMode }) => {
  const [sortKey, setSortKey] = useState<SortKey>("trade_value");
  const [sortAsc, setSortAsc] = useState<boolean>(false);

  const data = bundle.domains.equities_tw;
  const twFm = bundle.briefs.equities_tw?.frontmatter;
  const km = bundle.summary.key_metrics;
  const fmMetrics = twFm?.key_metrics ?? {};

  const watchlist = data?.twse_watchlist ?? [];
  const institutional = data?.finmind_latest_institutional ?? {};

  const enrichedRows = useMemo(() => {
    const withPct = watchlist.map((row) => {
      const prev = row.close - row.change;
      const changePct = prev > 0 ? (row.change / prev) * 100 : 0;
      return { ...row, changePct };
    });
    return withPct.sort((a, b) => {
      let va: number | string = 0;
      let vb: number | string = 0;
      if (sortKey === "code") {
        va = a.code;
        vb = b.code;
        return sortAsc
          ? String(va).localeCompare(String(vb))
          : String(vb).localeCompare(String(va));
      }
      va = (a[sortKey] as number | null | undefined) ?? -Infinity;
      vb = (b[sortKey] as number | null | undefined) ?? -Infinity;
      return sortAsc ? Number(va) - Number(vb) : Number(vb) - Number(va);
    });
  }, [watchlist, sortKey, sortAsc]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortAsc((p) => !p);
    else {
      setSortKey(key);
      setSortAsc(key === "code");
    }
  };

  // FinMind Institutional Net Buy/Sell in Lots (張 = shares / 1000)
  const instSummary = useMemo(() => {
    const nameMap = new Map<string, string>(watchlist.map((w) => [w.code, w.name]));
    return Object.entries(institutional).map(([code, item]) => {
      const n = item.net_shares_by_investor ?? {};
      const foreign = ((n.Foreign_Investor ?? 0) + (n.Foreign_Dealer_Self ?? 0)) / 1000;
      const trust = (n.Investment_Trust ?? 0) / 1000;
      const dealer = ((n.Dealer_self ?? 0) + (n.Dealer_Hedging ?? 0)) / 1000;
      return {
        code,
        label: `${code} ${nameMap.get(code) ?? ""}`.trim(),
        date: item.date,
        foreign: Math.round(foreign),
        trust: Math.round(trust),
        dealer: Math.round(dealer),
        total: Math.round(foreign + trust + dealer),
      };
    });
  }, [institutional, watchlist]);

  const axisColor = darkMode ? "#94a3b8" : "#475569";
  const gridLine = darkMode ? "#1e293b" : "#e2e8f0";

  const instChartOption = useMemo<echarts.EChartsOption>(() => {
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        valueFormatter: (v) =>
          typeof v === "number" ? `${v > 0 ? "+" : ""}${v.toLocaleString()} 張` : "—",
      },
      legend: {
        top: 0,
        textStyle: { color: axisColor, fontSize: 11 },
      },
      grid: { left: 60, right: 20, top: 34, bottom: 28 },
      xAxis: {
        type: "category",
        data: instSummary.map((r) => r.label),
        axisLabel: { color: axisColor, fontSize: 11 },
        axisLine: { lineStyle: { color: gridLine } },
      },
      yAxis: {
        type: "value",
        name: "張數",
        nameTextStyle: { color: axisColor, fontSize: 10 },
        axisLabel: { color: axisColor, fontSize: 10 },
        splitLine: { lineStyle: { color: gridLine } },
      },
      series: [
        {
          name: "外資",
          type: "bar",
          data: instSummary.map((r) => r.foreign),
          itemStyle: { color: "#38bdf8", borderRadius: [4, 4, 0, 0] },
        },
        {
          name: "投信",
          type: "bar",
          data: instSummary.map((r) => r.trust),
          itemStyle: { color: "#10b981", borderRadius: [4, 4, 0, 0] },
        },
        {
          name: "自營商",
          type: "bar",
          data: instSummary.map((r) => r.dealer),
          itemStyle: { color: "#f59e0b", borderRadius: [4, 4, 0, 0] },
        },
      ],
    };
  }, [instSummary, axisColor, gridLine]);

  if (!data) {
    return (
      <div className="space-y-5">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-8 text-center text-sm text-slate-500">
          本日尚未同步台股結構化 JSON 數據。
        </div>
        <BriefReader title="台灣股市與三大法人每日盤後簡報" slot={bundle.briefs.equities_tw} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top KPI Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <span>加權指數 (TAIEX)</span>
            <RiskBadge level={twFm?.risk_level ?? bundle.summary.domain_risks.equities_tw} />
          </div>
          <div className="mt-1.5 font-num text-2xl font-bold text-slate-900 dark:text-slate-100">
            {formatNumber(km.taiex_close, 2)}
          </div>
          <div className={`mt-1 font-num text-xs font-semibold ${trendTextClass(km.taiex_change_pct)}`}>
            {formatSignedPct(km.taiex_change_pct)} ｜ 交易日 {data.twse_market_date ?? "—"}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">大盤成交金額</div>
          <div className="mt-1.5 font-num text-2xl font-bold text-slate-900 dark:text-slate-100">
            {typeof fmMetrics.taiex_volume_twd_bn === "number"
              ? `${formatNumber(fmMetrics.taiex_volume_twd_bn, 1)} 億`
              : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            基準來自盤後官方結算
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">外資現貨買賣超</div>
          <div className={`mt-1.5 font-num text-2xl font-bold ${trendTextClass(km.foreign_net_twd_bn)}`}>
            {km.foreign_net_twd_bn != null
              ? `${formatSignedNumber(km.foreign_net_twd_bn, 2)} 億`
              : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            全站統一綠買超／紅賣超
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">台積電 (2330) 收盤</div>
          <div className={`mt-1.5 font-num text-2xl font-bold ${trendTextClass(km.tsmc_2330_change)}`}>
            {km.tsmc_2330_close != null ? `${formatNumber(km.tsmc_2330_close, 1)} 元` : "—"}
          </div>
          <div className="mt-1 font-num text-xs text-slate-500 dark:text-slate-400">
            漲跌 {formatSignedNumber(km.tsmc_2330_change, 1)} 元
          </div>
        </div>
      </section>

      {/* TWSE Watchlist Sortable Table */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              TWSE 重點權值與高息 ETF 報價與估值表
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              盤後基準日：{data.twse_market_date ?? "—"}（點選欄位標題可排序）
            </p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 text-slate-500 dark:text-slate-400">
                <th className="py-3 pl-5 pr-3 text-left">
                  <button
                    type="button"
                    onClick={() => toggleSort("code")}
                    className="inline-flex items-center gap-1 font-semibold hover:text-sky-500 cursor-pointer"
                  >
                    標的 <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 px-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("close")}
                    className="inline-flex items-center gap-1 font-semibold hover:text-sky-500 cursor-pointer"
                  >
                    收盤價 <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 px-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("changePct")}
                    className="inline-flex items-center gap-1 font-semibold hover:text-sky-500 cursor-pointer"
                  >
                    漲跌 (%) <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 px-3 text-right font-semibold">開 / 高 / 低</th>
                <th className="py-3 px-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("trade_value")}
                    className="inline-flex items-center gap-1 font-semibold hover:text-sky-500 cursor-pointer"
                  >
                    成交金額 <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 px-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("pe_ratio")}
                    className="inline-flex items-center gap-1 font-semibold hover:text-sky-500 cursor-pointer"
                  >
                    本益比 PE <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="py-3 px-3 text-right font-semibold">PB</th>
                <th className="py-3 pl-3 pr-5 text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("dividend_yield")}
                    className="inline-flex items-center gap-1 font-semibold hover:text-sky-500 cursor-pointer"
                  >
                    殖利率 <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 font-num">
              {enrichedRows.map((row: TwseWatchlistRow & { changePct: number }) => (
                <tr
                  key={row.code}
                  className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                >
                  <td className="py-3.5 pl-5 pr-3 font-sans">
                    <span className="font-num font-bold text-sky-600 dark:text-sky-400 mr-2">
                      {row.code}
                    </span>
                    <span className="font-semibold text-slate-900 dark:text-slate-100">
                      {row.name}
                    </span>
                  </td>
                  <td className="py-3.5 px-3 text-right font-bold text-slate-900 dark:text-slate-100">
                    {formatNumber(row.close, 2)}
                  </td>
                  <td className="py-3.5 px-3 text-right">
                    <span
                      className={`inline-block rounded-md px-2 py-0.5 font-semibold ${trendBgBadgeClass(
                        row.change
                      )}`}
                    >
                      {formatSignedNumber(row.change, 2)} ({formatSignedPct(row.changePct)})
                    </span>
                  </td>
                  <td className="py-3.5 px-3 text-right text-slate-500 dark:text-slate-400">
                    {formatNumber(row.open, 1)} / {formatNumber(row.high, 1)} / {formatNumber(row.low, 1)}
                  </td>
                  <td className="py-3.5 px-3 text-right font-semibold text-slate-700 dark:text-slate-200">
                    {formatTwdBillion(row.trade_value)}
                  </td>
                  <td className="py-3.5 px-3 text-right text-slate-700 dark:text-slate-300">
                    {row.pe_ratio != null ? `${row.pe_ratio.toFixed(2)}x` : "—"}
                  </td>
                  <td className="py-3.5 px-3 text-right text-slate-700 dark:text-slate-300">
                    {row.pb_ratio != null ? `${row.pb_ratio.toFixed(2)}x` : "—"}
                  </td>
                  <td className="py-3.5 pl-3 pr-5 text-right text-emerald-600 dark:text-emerald-400 font-semibold">
                    {row.dividend_yield != null ? `${row.dividend_yield.toFixed(2)}%` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* FinMind Institutional Flows Chart + Table */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
        <div className="mb-3">
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
            重點個股三大法人買賣超（FinMind，單位：張）
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            自動將原始股數換算為台股張數（÷ 1,000 股）
          </p>
        </div>

        {instSummary.length > 0 ? (
          <>
            <EChartBox option={instChartOption} height={260} />
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-xs font-num">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 text-left font-sans">標的</th>
                    <th className="py-2 text-right">外資 (張)</th>
                    <th className="py-2 text-right">投信 (張)</th>
                    <th className="py-2 text-right">自營商 (張)</th>
                    <th className="py-2 text-right">三大法人合計 (張)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                  {instSummary.map((r) => (
                    <tr key={r.code}>
                      <td className="py-2.5 font-sans font-semibold text-slate-900 dark:text-slate-100">
                        {r.label}
                      </td>
                      <td className={`py-2.5 text-right font-semibold ${trendTextClass(r.foreign)}`}>
                        {r.foreign > 0 ? `+${r.foreign.toLocaleString()}` : r.foreign.toLocaleString()}
                      </td>
                      <td className={`py-2.5 text-right font-semibold ${trendTextClass(r.trust)}`}>
                        {r.trust > 0 ? `+${r.trust.toLocaleString()}` : r.trust.toLocaleString()}
                      </td>
                      <td className={`py-2.5 text-right font-semibold ${trendTextClass(r.dealer)}`}>
                        {r.dealer > 0 ? `+${r.dealer.toLocaleString()}` : r.dealer.toLocaleString()}
                      </td>
                      <td className={`py-2.5 text-right font-bold ${trendTextClass(r.total)}`}>
                        {r.total > 0 ? `+${r.total.toLocaleString()}` : r.total.toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="text-xs text-slate-500">本日無個股法人籌碼資料。</p>
        )}
      </section>

      {/* Full Taiwan Equities Brief */}
      <BriefReader title="台灣股市與三大法人每日盤後簡報" slot={bundle.briefs.equities_tw} />
    </div>
  );
};
