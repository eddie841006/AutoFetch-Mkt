import React, { useMemo, useState } from "react";
import { Building2, ExternalLink, FileSpreadsheet, Globe } from "lucide-react";
import type * as echarts from "echarts";
import type { DailyDashboardBundle } from "../types/dashboard";
import { formatCompactUsd, formatNumber, trendTextClass } from "../utils/format";
import { BriefReader } from "../components/BriefReader";
import { EChartBox } from "../components/EChartBox";
import { RiskBadge } from "../components/RiskBadge";

interface MacroPageProps {
  bundle: DailyDashboardBundle;
  darkMode: boolean;
}

export const MacroPage: React.FC<MacroPageProps> = ({ bundle, darkMode }) => {
  const [secTicker, setSecTicker] = useState<string>("ALL");
  const data = bundle.domains.macro_us_fx;
  const macroFm = bundle.briefs.macro_us_fx?.frontmatter;
  const km = bundle.summary.key_metrics;

  const spx = data?.cboe_options_sentiment?._SPX;
  const spxStats = spx?.full_chain_stats;
  const fxEcb = data?.ecb_fx_rates;
  const dukas = data?.dukascopy_fx_latest_hour ?? {};
  const cotMap = data?.cftc_cot_latest ?? {};
  const secFilings = data?.sec_recent_filings ?? [];
  const wb = data?.worldbank_latest ?? {};

  const axisColor = darkMode ? "#94a3b8" : "#475569";
  const gridLine = darkMode ? "#1e293b" : "#e2e8f0";

  // Flatten top CFTC COT contracts (latest report per contract)
  const cotRows = useMemo(() => {
    const rows: Array<{
      group: string;
      shortName: string;
      reportDate: string;
      oi: number;
      noncommNet: number;
      noncommLong: number;
      noncommShort: number;
      oiChange: number;
    }> = [];
    for (const [group, list] of Object.entries(cotMap)) {
      if (!Array.isArray(list)) continue;
      // 去重同名合約，保留最新日期
      const seen = new Set<string>();
      for (const item of list) {
        if (seen.has(item.market_name)) continue;
        seen.add(item.market_name);
        const shortName = item.market_name
          .replace(" - CHICAGO MERCANTILE EXCHANGE", "")
          .replace(" - COMMODITY EXCHANGE INC.", "")
          .replace(" - ICE FUTURES EUROPE", "");
        rows.push({
          group,
          shortName,
          reportDate: item.report_date,
          oi: item.open_interest_all,
          noncommNet: item.noncomm_net,
          noncommLong: item.noncomm_long,
          noncommShort: item.noncomm_short,
          oiChange: item.change_in_oi_all,
        });
      }
    }
    return rows;
  }, [cotMap]);

  const cotChartOption = useMemo<echarts.EChartsOption>(() => {
    const rev = [...cotRows].reverse();
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
      },
      grid: { left: 165, right: 24, top: 16, bottom: 26 },
      xAxis: {
        type: "value",
        axisLabel: { color: axisColor, fontSize: 10 },
        splitLine: { lineStyle: { color: gridLine } },
      },
      yAxis: {
        type: "category",
        data: rev.map((r) =>
          r.shortName.length > 22 ? `${r.shortName.slice(0, 22)}…` : r.shortName
        ),
        axisLabel: { color: axisColor, fontSize: 10 },
        axisLine: { lineStyle: { color: gridLine } },
      },
      series: [
        {
          name: "投機商淨部位 (Non-Comm Net)",
          type: "bar",
          barMaxWidth: 18,
          data: rev.map((r) => ({
            value: r.noncommNet,
            itemStyle: {
              color: r.noncommNet >= 0 ? "#10b981" : "#f43f5e",
              borderRadius: r.noncommNet >= 0 ? [0, 5, 5, 0] : [5, 0, 0, 5],
            },
          })),
        },
      ],
    };
  }, [cotRows, axisColor, gridLine]);

  const flatSecFilings = useMemo(() => {
    const rows: Array<{
      ticker: string;
      cik: string;
      title: string;
      form: string;
      filingDate: string;
      reportDate: string;
      accession: string;
      doc: string;
    }> = [];
    for (const company of secFilings) {
      if (secTicker !== "ALL" && company.ticker !== secTicker) continue;
      for (const f of company.recent_filings ?? []) {
        rows.push({
          ticker: company.ticker,
          cik: company.cik,
          title: company.title,
          form: f.form,
          filingDate: f.filing_date,
          reportDate: f.report_date,
          accession: f.accession_number,
          doc: f.primary_document,
        });
      }
    }
    return rows.sort((a, b) => b.filingDate.localeCompare(a.filingDate)).slice(0, 20);
  }, [secFilings, secTicker]);

  if (!data) {
    return (
      <div className="space-y-5">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-8 text-center text-sm text-slate-500">
          本日尚未同步美股總經與匯率結構化 JSON 數據。
        </div>
        <BriefReader title="美股衍生品、總經與匯率簡報" slot={bundle.briefs.macro_us_fx} />
      </div>
    );
  }

  const totalOi = (spxStats?.total_call_oi ?? 0) + (spxStats?.total_put_oi ?? 0);
  const putOiShare = totalOi > 0 ? ((spxStats?.total_put_oi ?? 0) / totalOi) * 100 : 50;

  return (
    <div className="space-y-6">
      {/* CBOE _SPX Sentiment + Macro Rates */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                  CBOE S&P 500 (`_SPX`) 選擇權情緒結構
                </h3>
                <RiskBadge level={macroFm?.risk_level ?? bundle.summary.domain_risks.macro_us_fx} />
              </div>
              <p className="font-num text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                報價時間：{spx?.quote_timestamp ?? "—"}
              </p>
            </div>
            <div className="text-right">
              <div className="font-num text-2xl font-bold text-slate-900 dark:text-slate-50">
                {formatNumber(spx?.current_price, 2)}
              </div>
              <div className="font-num text-xs text-amber-600 dark:text-amber-400 font-semibold">
                IV30：{formatNumber(spx?.iv30, 2)}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3">
              <div className="text-slate-500">Put / Call OI 比</div>
              <div className="mt-1 font-num text-lg font-bold text-rose-500">
                {formatNumber(spxStats?.put_call_oi_ratio, 4)}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3">
              <div className="text-slate-500">全鏈 Call OI</div>
              <div className="mt-1 font-num text-base font-bold text-emerald-600 dark:text-emerald-400">
                {spxStats?.total_call_oi?.toLocaleString() ?? "—"}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3">
              <div className="text-slate-500">全鏈 Put OI</div>
              <div className="mt-1 font-num text-base font-bold text-rose-600 dark:text-rose-400">
                {spxStats?.total_put_oi?.toLocaleString() ?? "—"}
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800 p-3">
              <div className="text-slate-500">US10Y / DXY</div>
              <div className="mt-1 font-num text-base font-bold text-slate-900 dark:text-slate-100">
                {km.us10y_yield_pct != null ? `${km.us10y_yield_pct}%` : "—"} /{" "}
                {formatNumber(km.dxy_index, 2)}
              </div>
            </div>
          </div>

          <div className="mt-4">
            <div className="flex justify-between font-num text-[11px] mb-1">
              <span className="text-emerald-600 dark:text-emerald-400">
                Call OI {(100 - putOiShare).toFixed(1)}%
              </span>
              <span className="text-rose-600 dark:text-rose-400">
                Put OI {putOiShare.toFixed(1)}%
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-emerald-500/70 overflow-hidden flex justify-end">
              <div className="h-full bg-rose-500" style={{ width: `${putOiShare}%` }} />
            </div>
          </div>
        </div>

        {/* FX Panel */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Globe className="h-4 w-4 text-sky-500" />
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                主要匯率看板
              </h3>
            </div>
            <span className="font-num text-[11px] text-slate-500">
              ECB {fxEcb?.date ?? "—"}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2.5 text-xs">
            {Object.entries(fxEcb?.cross_rates ?? {}).map(([pair, rate]) => (
              <div
                key={pair}
                className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-2.5"
              >
                <div className="text-slate-500 font-semibold">{pair.replace("_", "/")}</div>
                <div className="mt-0.5 font-num text-base font-bold text-slate-900 dark:text-slate-100">
                  {formatNumber(rate, 4)}
                </div>
              </div>
            ))}
            {fxEcb?.rates?.USD && (
              <div className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-2.5">
                <div className="text-slate-500 font-semibold">EUR/USD</div>
                <div className="mt-0.5 font-num text-base font-bold text-slate-900 dark:text-slate-100">
                  {formatNumber(fxEcb.rates.USD, 4)}
                </div>
              </div>
            )}
          </div>

          {/* Dukascopy Latest Hour */}
          {Object.keys(dukas).length > 0 && (
            <div className="pt-3 border-t border-slate-200/80 dark:border-slate-800 space-y-2">
              <div className="text-[11px] font-semibold text-slate-500">
                Dukascopy 最新小時 Tick 彙總
              </div>
              {Object.entries(dukas).map(([pair, info]) => (
                <div
                  key={pair}
                  className="flex items-center justify-between text-xs font-num rounded-lg bg-slate-50 dark:bg-slate-900/50 px-3 py-2"
                >
                  <span className="font-bold text-slate-800 dark:text-slate-200">{pair}</span>
                  <span>
                    收 {formatNumber(info.close_mid, pair === "USDJPY" ? 3 : 5)} ·{" "}
                    {info.tick_count?.toLocaleString()} ticks
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* CFTC COT + World Bank */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              CFTC COT 投機商淨持倉（Non-Commercial Net Contracts）
            </h3>
            <span className="font-num text-xs text-slate-500">
              最新週報 {cotRows[0]?.reportDate ?? "—"}
            </span>
          </div>
          <EChartBox option={cotChartOption} height={270} />
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-xs font-num">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 text-left font-sans">合約名稱</th>
                  <th className="py-2 text-right">總 OI</th>
                  <th className="py-2 text-right">投機淨倉</th>
                  <th className="py-2 text-right">OI 週變動</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {cotRows.map((r) => (
                  <tr key={r.shortName}>
                    <td className="py-2 pr-2 font-sans font-medium text-slate-800 dark:text-slate-200">
                      {r.shortName}
                    </td>
                    <td className="py-2 text-right text-slate-600 dark:text-slate-300">
                      {r.oi.toLocaleString()}
                    </td>
                    <td className={`py-2 text-right font-bold ${trendTextClass(r.noncommNet)}`}>
                      {r.noncommNet > 0 ? `+${r.noncommNet.toLocaleString()}` : r.noncommNet.toLocaleString()}
                    </td>
                    <td className={`py-2 text-right ${trendTextClass(r.oiChange)}`}>
                      {r.oiChange > 0 ? `+${r.oiChange.toLocaleString()}` : r.oiChange.toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* World Bank Macro Baseline */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <div className="flex items-center gap-2 mb-3">
            <Building2 className="h-4 w-4 text-sky-500" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              主要經濟體年頻基準（World Bank）
            </h3>
          </div>
          <div className="space-y-3">
            {Object.entries(wb).map(([country, indicators]) => {
              const gdp = indicators["NY.GDP.MKTP.CD"]?.latest;
              const cpi = indicators["FP.CPI.TOTL.ZG"]?.latest;
              const uem = indicators["SL.UEM.TOTL.ZS"]?.latest;
              return (
                <div
                  key={country}
                  className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3.5 text-xs"
                >
                  <div className="font-bold text-sm text-slate-900 dark:text-slate-100 mb-2">
                    {country}
                  </div>
                  <div className="grid grid-cols-3 gap-2 font-num">
                    <div>
                      <div className="text-[10px] text-slate-500">GDP ({gdp?.year ?? ""})</div>
                      <div className="font-semibold text-slate-800 dark:text-slate-200">
                        {formatCompactUsd(gdp?.value)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">CPI ({cpi?.year ?? ""})</div>
                      <div className="font-semibold text-slate-800 dark:text-slate-200">
                        {cpi?.value != null ? `${cpi.value.toFixed(2)}%` : "—"}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">失業率 ({uem?.year ?? ""})</div>
                      <div className="font-semibold text-slate-800 dark:text-slate-200">
                        {uem?.value != null ? `${uem.value.toFixed(2)}%` : "—"}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* SEC Recent Filings */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-sky-500" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              SEC EDGAR 重點科技股最新申報紀錄
            </h3>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {["ALL", ...secFilings.map((c) => c.ticker)].map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setSecTicker(t)}
                className={`font-num rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                  secTicker === t
                    ? "bg-sky-500 text-white"
                    : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                }`}
              >
                {t}
              </button>
            ))}
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-left text-slate-500">
                <th className="py-2 pr-3">代碼</th>
                <th className="py-2 px-3">表單</th>
                <th className="py-2 px-3">申報日</th>
                <th className="py-2 px-3">報告基準日</th>
                <th className="py-2 px-3">文件編號</th>
                <th className="py-2 pl-3 text-right">EDGAR</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 font-num">
              {flatSecFilings.map((f, idx) => {
                const cikNum = String(Number(f.cik));
                const accNoDash = f.accession.replace(/-/g, "");
                const url = `https://www.sec.gov/Archives/edgar/data/${cikNum}/${accNoDash}/${f.doc}`;
                return (
                  <tr key={`${f.accession}_${idx}`} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-2.5 pr-3 font-bold text-slate-900 dark:text-slate-100">
                      {f.ticker}
                    </td>
                    <td className="py-2.5 px-3">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[11px] font-bold ${
                          f.form === "8-K" || f.form === "6-K"
                            ? "bg-amber-500/15 text-amber-600 dark:text-amber-300"
                            : "bg-slate-200/70 dark:bg-slate-800 text-slate-700 dark:text-slate-300"
                        }`}
                      >
                        {f.form}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-700 dark:text-slate-300">{f.filingDate}</td>
                    <td className="py-2.5 px-3 text-slate-500">{f.reportDate || "—"}</td>
                    <td className="py-2.5 px-3 text-slate-500">{f.accession}</td>
                    <td className="py-2.5 pl-3 text-right">
                      <a
                        href={url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-sky-600 dark:text-sky-400 hover:underline font-sans"
                      >
                        開啟 <ExternalLink className="h-3 w-3" />
                      </a>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Full Macro Brief */}
      <BriefReader title="美股衍生品、總經與匯率每日簡報" slot={bundle.briefs.macro_us_fx} />
    </div>
  );
};
