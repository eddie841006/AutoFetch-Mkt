import React, { useMemo, useState } from "react";
import { Cpu, Flame, ShieldAlert, ShieldCheck } from "lucide-react";
import type * as echarts from "echarts";
import type { DailyDashboardBundle } from "../types/dashboard";
import {
  formatCompactUsd,
  formatEtfFlowM,
  formatNumber,
  formatPrice,
  formatSignedNumber,
  formatSignedPct,
  trendBgBadgeClass,
  trendTextClass,
} from "../utils/format";
import { BriefReader } from "../components/BriefReader";
import { EChartBox } from "../components/EChartBox";
import { RiskBadge } from "../components/RiskBadge";

interface CryptoPageProps {
  bundle: DailyDashboardBundle;
  darkMode: boolean;
}

export const CryptoPage: React.FC<CryptoPageProps> = ({ bundle, darkMode }) => {
  const [etfAsset, setEtfAsset] = useState<"BTC" | "ETH">("BTC");
  const data = bundle.domains.crypto_onchain;

  const modA = data?.module_a_market_derivatives;
  const modB = data?.module_b_institutional_liquidity;
  const modC = data?.module_c_onchain_defi;

  const focusCoins = modA?.focus_coins ?? ["BTC", "ETH", "SOL", "ADA", "DOGE"];
  const coinsMap = modA?.coins ?? {};
  const totalLiq = modA?.tracked_5coins_liq_24h_usd;
  const globalMkt = modB?.global_market;
  const fng = modB?.fear_and_greed;
  const stablecoins = modB?.stablecoins;
  const etfFlows = modB?.us_spot_etf_flows;
  const activeEtf = etfFlows?.[etfAsset] ?? null;
  const activeEtfSessions = activeEtf?.recent_sessions ?? [];
  const etfSourceLabel =
    activeEtf?.data_provider ||
    (activeEtf?.source === "tftc_open_json"
      ? "TFTC / SoSoValue"
      : etfFlows?.source === "farside_etf"
      ? "Farside"
      : "ETF 公開來源");

  const axisColor = darkMode ? "#94a3b8" : "#475569";
  const gridLine = darkMode ? "#1e293b" : "#e2e8f0";

  // 1. US Spot ETF Flow Chart
  const etfChartOption = useMemo<echarts.EChartsOption>(() => {
    const sessions = activeEtf?.recent_sessions ?? [];
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        valueFormatter: (v) =>
          typeof v === "number" ? formatEtfFlowM(v) : "—",
      },
      grid: { left: 52, right: 16, top: 24, bottom: 28 },
      xAxis: {
        type: "category",
        data: sessions.map((s) => s.date.slice(5)),
        axisLabel: { color: axisColor, fontSize: 11 },
        axisLine: { lineStyle: { color: gridLine } },
      },
      yAxis: {
        type: "value",
        name: "USD M",
        nameTextStyle: { color: axisColor, fontSize: 10 },
        axisLabel: { color: axisColor, fontSize: 10 },
        splitLine: { lineStyle: { color: gridLine } },
      },
      series: [
        {
          name: `${etfAsset} ETF 淨流`,
          type: "bar",
          barMaxWidth: 34,
          data: sessions.map((s) => ({
            value: s.total_net_flow_m ?? 0,
            itemStyle: {
              color: (s.total_net_flow_m ?? 0) >= 0 ? "#10b981" : "#f43f5e",
              borderRadius:
                (s.total_net_flow_m ?? 0) >= 0 ? [5, 5, 0, 0] : [0, 0, 5, 5],
            },
          })),
        },
      ],
    };
  }, [activeEtf, etfAsset, axisColor, gridLine]);

  // 2. Fear & Greed 7D Line Chart
  const fngChartOption = useMemo<echarts.EChartsOption>(() => {
    const hist = [...(fng?.history_7d ?? [])].reverse();
    const labels = hist.map((item) => {
      const ts = Number(item.timestamp) * 1000;
      if (Number.isNaN(ts)) return "";
      const d = new Date(ts);
      return `${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    });
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 38, right: 18, top: 22, bottom: 28 },
      xAxis: {
        type: "category",
        data: labels,
        axisLabel: { color: axisColor, fontSize: 11 },
        axisLine: { lineStyle: { color: gridLine } },
      },
      yAxis: {
        type: "value",
        min: 0,
        max: 100,
        axisLabel: { color: axisColor, fontSize: 10 },
        splitLine: { lineStyle: { color: gridLine } },
      },
      series: [
        {
          name: "恐懼貪婪指數",
          type: "line",
          smooth: true,
          symbolSize: 7,
          data: hist.map((h) => h.value),
          lineStyle: { color: "#f43f5e", width: 2.5 },
          itemStyle: { color: "#f43f5e" },
          areaStyle: {
            color: "rgba(244, 63, 94, 0.14)",
          },
          markArea: {
            silent: true,
            itemStyle: { color: "rgba(244, 63, 94, 0.08)" },
            data: [[{ yAxis: 0 }, { yAxis: 25 }]],
          },
        },
      ],
    };
  }, [fng, axisColor, gridLine]);

  // 3. Top Protocol 24h Fees Horizontal Bar
  const feesChartOption = useMemo<echarts.EChartsOption>(() => {
    const top = [...(modC?.top_protocol_fees_24h ?? [])].slice(0, 8).reverse();
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        valueFormatter: (v) => (typeof v === "number" ? formatCompactUsd(v) : "—"),
      },
      grid: { left: 116, right: 20, top: 14, bottom: 26 },
      xAxis: {
        type: "value",
        axisLabel: {
          color: axisColor,
          fontSize: 10,
          formatter: (val: number) => `$${(val / 1e6).toFixed(0)}M`,
        },
        splitLine: { lineStyle: { color: gridLine } },
      },
      yAxis: {
        type: "category",
        data: top.map((p) => p.name),
        axisLabel: { color: axisColor, fontSize: 11 },
        axisLine: { lineStyle: { color: gridLine } },
      },
      series: [
        {
          name: "24h 協議費用",
          type: "bar",
          barMaxWidth: 18,
          data: top.map((p) => p.fees_24h_usd),
          itemStyle: { color: "#38bdf8", borderRadius: [0, 5, 5, 0] },
        },
      ],
    };
  }, [modC, axisColor, gridLine]);

  if (!data) {
    return (
      <div className="space-y-5">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-8 text-center text-sm text-slate-500">
          本日尚未同步區塊鏈結構化 JSON 數據。
        </div>
        <BriefReader title="區塊鏈每日情報簡報" slot={bundle.briefs.crypto_onchain} />
      </div>
    );
  }

  const longLiqPct =
    totalLiq?.total_usd && totalLiq.long_usd
      ? (totalLiq.long_usd / totalLiq.total_usd) * 100
      : 50;

  return (
    <div className="space-y-6">
      {/* Top KPI Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <span>全網加密總市值</span>
            <RiskBadge level={data.risk_level} />
          </div>
          <div className="mt-1.5 font-num text-2xl font-bold text-slate-900 dark:text-slate-100">
            {formatCompactUsd(globalMkt?.total_market_cap_usd)}
          </div>
          <div className={`mt-1 font-num text-xs font-semibold ${trendTextClass(globalMkt?.market_cap_change_pct_24h_usd)}`}>
            24h {formatSignedPct(globalMkt?.market_cap_change_pct_24h_usd)} ｜ 量 {formatCompactUsd(globalMkt?.total_volume_24h_usd)}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">市佔率結構（Dominance）</div>
          <div className="mt-2 flex items-baseline gap-3 font-num">
            <div>
              <div className="text-[11px] text-slate-400">BTC.D</div>
              <div className="text-lg font-bold text-amber-500">
                {formatNumber(globalMkt?.btc_dominance_pct, 2)}%
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">ETH.D</div>
              <div className="text-lg font-bold text-indigo-400">
                {formatNumber(globalMkt?.eth_dominance_pct, 2)}%
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">USDT.D</div>
              <div className="text-lg font-bold text-emerald-500">
                {formatNumber(globalMkt?.usdt_dominance_pct, 2)}%
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <span className="inline-flex items-center gap-1">
              <Flame className="h-3.5 w-3.5 text-rose-500" />
              五大幣 24h 總爆倉
            </span>
            <span className="font-num text-rose-500 font-semibold">
              多單 {longLiqPct.toFixed(1)}%
            </span>
          </div>
          <div className="mt-1.5 font-num text-2xl font-bold text-slate-900 dark:text-slate-100">
            {formatCompactUsd(totalLiq?.total_usd)}
          </div>
          <div className="mt-2 h-1.5 w-full rounded-full bg-emerald-500/40 overflow-hidden">
            <div
              className="h-full bg-rose-500"
              style={{ width: `${Math.min(100, Math.max(0, longLiqPct))}%` }}
            />
          </div>
          <div className="mt-1 flex justify-between font-num text-[11px] text-slate-500 dark:text-slate-400">
            <span>多單 {formatCompactUsd(totalLiq?.long_usd)}</span>
            <span>空單 {formatCompactUsd(totalLiq?.short_usd)}</span>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-4">
          <div className="text-xs text-slate-500 dark:text-slate-400">全網 DeFi TVL / 穩定幣總量</div>
          <div className="mt-1.5 font-num text-2xl font-bold text-slate-900 dark:text-slate-100">
            {formatCompactUsd(modC?.total_defi_tvl_usd)}
          </div>
          <div className="mt-1 font-num text-xs text-slate-500 dark:text-slate-400">
            穩定幣 {formatCompactUsd(stablecoins?.total_mcap_usd)} ｜ 24h 費 {formatCompactUsd(modC?.total_protocol_fees_24h_usd)}
          </div>
        </div>
      </section>

      {/* 5-Coin Derivatives Structure Table */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              五大監控幣種多空結構矩陣（Module A）
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              整合 Binance 現貨、CoinBoss 全網 OI/爆倉、OKX 多空比與 Hyperliquid 跨所資費
            </p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 text-slate-500 dark:text-slate-400">
                <th className="py-3 pl-5 pr-3 text-left font-semibold">幣種</th>
                <th className="py-3 px-3 text-right font-semibold">現貨價</th>
                <th className="py-3 px-3 text-right font-semibold">24h 漲跌</th>
                <th className="py-3 px-3 text-right font-semibold">8h 資費 (年化)</th>
                <th className="py-3 px-3 text-right font-semibold">永續基差</th>
                <th className="py-3 px-3 text-right font-semibold">全網 OI (24h)</th>
                <th className="py-3 px-3 text-right font-semibold">24h 爆倉 (多單%)</th>
                <th className="py-3 px-3 text-right font-semibold">OKX 多空比</th>
                <th className="py-3 pl-3 pr-5 text-left font-semibold">價量 OI 象限定性</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {focusCoins.map((symbol) => {
                const c = coinsMap[symbol];
                if (!c) return null;
                return (
                  <tr
                    key={symbol}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="py-3.5 pl-5 pr-3 font-bold text-slate-900 dark:text-slate-100">
                      {symbol}
                    </td>
                    <td className="py-3.5 px-3 text-right font-num font-semibold text-slate-900 dark:text-slate-100">
                      {formatPrice(c.spot_price_usd)}
                    </td>
                    <td className="py-3.5 px-3 text-right font-num">
                      <span
                        className={`inline-block rounded-md px-2 py-0.5 font-semibold ${trendBgBadgeClass(
                          c.change_24h_pct
                        )}`}
                      >
                        {formatSignedPct(c.change_24h_pct)}
                      </span>
                    </td>
                    <td className="py-3.5 px-3 text-right font-num">
                      <div className={`font-semibold ${trendTextClass(c.funding_rate_8h_pct)}`}>
                        {formatSignedNumber(c.funding_rate_8h_pct, 4, "%")}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        APR {formatSignedPct(c.funding_apr_pct, 1)}
                      </div>
                    </td>
                    <td
                      className={`py-3.5 px-3 text-right font-num font-semibold ${trendTextClass(
                        c.perp_spot_basis_bps
                      )}`}
                    >
                      {formatSignedNumber(c.perp_spot_basis_bps, 2, " bps")}
                    </td>
                    <td className="py-3.5 px-3 text-right font-num">
                      <div className="font-semibold text-slate-800 dark:text-slate-200">
                        {formatCompactUsd(c.open_interest_usd)}
                      </div>
                      <div className={`text-[10px] font-semibold ${trendTextClass(c.oi_change_24h_pct)}`}>
                        {formatSignedPct(c.oi_change_24h_pct)}
                      </div>
                    </td>
                    <td className="py-3.5 px-3 text-right font-num">
                      <div className="font-semibold text-slate-800 dark:text-slate-200">
                        {formatCompactUsd(c.liquidations_24h?.total_usd)}
                      </div>
                      <div className="text-[10px] text-rose-500">
                        多 {formatNumber(c.liquidations_24h?.long_pct, 1)}%
                      </div>
                    </td>
                    <td className="py-3.5 px-3 text-right font-num">
                      <div className="font-semibold text-slate-800 dark:text-slate-200">
                        {formatNumber(c.okx_long_short_account_ratio?.latest, 2)}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        24h前 {formatNumber(c.okx_long_short_account_ratio?.ratio_24h_ago, 2)}
                      </div>
                    </td>
                    <td className="py-3.5 pl-3 pr-5 text-slate-600 dark:text-slate-300 max-w-xs">
                      {c.oi_price_quadrant ?? "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Charts Row 1: US Spot ETF Flows + Fear & Greed */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                美國現貨 ETF 每日資金流（{etfSourceLabel}）
              </h3>
              <p className="font-num text-xs text-slate-500 dark:text-slate-400">
                最新交易日{" "}
                <span className="font-semibold text-slate-700 dark:text-slate-200">
                  {activeEtf?.latest?.date ?? "—"}
                </span>{" "}
                ｜ 近 5 日累計{" "}
                <span className={`font-semibold ${trendTextClass(activeEtf?.sum_last_5_sessions_m)}`}>
                  {formatEtfFlowM(activeEtf?.sum_last_5_sessions_m)}
                </span>{" "}
                ｜ 歷史累計 {formatEtfFlowM(activeEtf?.cumulative_total_m)}
              </p>
            </div>
            <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 p-0.5 bg-slate-50 dark:bg-slate-900">
              {(["BTC", "ETH"] as const).map((sym) => {
                const hasData = (etfFlows?.[sym]?.recent_sessions?.length ?? 0) > 0;
                return (
                  <button
                    key={sym}
                    type="button"
                    onClick={() => setEtfAsset(sym)}
                    className={`rounded-md px-3 py-1 text-xs font-bold transition-colors cursor-pointer inline-flex items-center gap-1.5 ${
                      etfAsset === sym
                        ? "bg-sky-500 text-white"
                        : "text-slate-600 dark:text-slate-400"
                    }`}
                  >
                    <span>{sym} ETF</span>
                    {!hasData && (
                      <span
                        className={`text-[10px] font-normal ${
                          etfAsset === sym ? "text-sky-100" : "text-slate-400"
                        }`}
                      >
                        無
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {activeEtfSessions.length > 0 ? (
            <EChartBox option={etfChartOption} height={240} />
          ) : (
            <div className="h-[240px] flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-900/40 px-6 text-center">
              <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">
                本日尚無 {etfAsset} 現貨 ETF 資金流數據
              </p>
              <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 max-w-md leading-relaxed">
                {etfFlows?.status === "needs_web_search"
                  ? "當日排程來源（Farside）未能取得 ETF 表格資料，請切換至最新日期檢視或參考下方簡報。"
                  : etfAsset === "ETH" && (etfFlows?.BTC?.recent_sessions?.length ?? 0) > 0
                  ? "本日爬蟲使用 BTC 專用備援來源（SoSoValue / TFTC），未包含 ETH 現貨 ETF 數據。"
                  : "本日此幣種尚無可用之 ETF 交易日序列。"}
              </p>
            </div>
          )}

          {/* Latest Session Issuer Breakdown */}
          {activeEtf?.latest && (
            <div className="mt-3 pt-3 border-t border-slate-200/80 dark:border-slate-800">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs mb-2">
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  最新交易日 ({activeEtf.latest.date}) 各發行商明細
                </span>
                {(activeEtf.latest.pending_issuers?.length ?? 0) > 0 && (
                  <span className="text-amber-600 dark:text-amber-400">
                    待公布：{activeEtf.latest.pending_issuers?.join(", ")}
                  </span>
                )}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(activeEtf.latest.by_issuer_m).map(([issuer, val]) => (
                  <span
                    key={issuer}
                    className={`font-num rounded-md px-2 py-1 text-[11px] border ${
                      val === null
                        ? "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-300"
                        : val > 0
                        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                        : val < 0
                        ? "border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300"
                        : "border-slate-200 dark:border-slate-700 text-slate-500"
                    }`}
                  >
                    {issuer}: {val === null ? "待公布" : formatEtfFlowM(val)}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Fear & Greed 7D */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              恐懼與貪婪指數（7 日走勢）
            </h3>
            <div className="mt-2 flex items-baseline gap-2.5">
              <span className="font-num text-3xl font-bold text-rose-500">
                {fng?.latest?.value ?? "—"}
              </span>
              <span className="text-xs font-semibold text-rose-600 dark:text-rose-400">
                {fng?.latest?.classification ?? "—"}
              </span>
            </div>
          </div>
          <EChartBox option={fngChartOption} height={220} />
          <div className="text-[11px] text-slate-500 dark:text-slate-400">
            紅色底區代表 0–25 極度恐懼區間（Alternative.me）
          </div>
        </div>
      </section>

      {/* Chains TVL + Top Protocol Fees */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Focus Chains TVL */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5">
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">
            重點五大公鏈 TVL 變動（DefiLlama）
          </h3>
          <div className="space-y-3">
            {(modC?.focus_chains_tvl ?? []).map((ch) => (
              <div
                key={ch.name}
                className="flex items-center justify-between rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 px-3.5 py-2.5 text-xs"
              >
                <span className="font-bold text-slate-800 dark:text-slate-100">
                  {ch.name}
                </span>
                <div className="flex items-center gap-4 font-num">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {formatCompactUsd(ch.tvl_usd)}
                  </span>
                  <span className={`w-16 text-right font-semibold ${trendTextClass(ch.tvl_change_24h_pct)}`}>
                    24h {formatSignedPct(ch.tvl_change_24h_pct)}
                  </span>
                  <span className={`w-16 text-right font-semibold ${trendTextClass(ch.tvl_change_7d_pct)}`}>
                    7d {formatSignedPct(ch.tvl_change_7d_pct)}
                  </span>
                </div>
              </div>
            ))}
          </div>

          {/* Stablecoin Peg Health */}
          <div className="mt-5 pt-4 border-t border-slate-200/80 dark:border-slate-800">
            <div className="flex items-center justify-between mb-2.5">
              <span className="text-xs font-bold text-slate-800 dark:text-slate-200">
                四大穩定幣錨定監控
              </span>
              {stablecoins?.any_depeg_alert ? (
                <span className="inline-flex items-center gap-1 text-xs font-bold text-rose-500">
                  <ShieldAlert className="h-3.5 w-3.5" /> 脫錨警示
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-500">
                  <ShieldCheck className="h-3.5 w-3.5" /> 全數正常
                </span>
              )}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {(stablecoins?.focus_checks ?? []).map((sc) => (
                <div
                  key={sc.symbol}
                  className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-2.5 text-xs"
                >
                  <div className="font-bold text-slate-900 dark:text-slate-100">{sc.symbol}</div>
                  <div className="font-num text-slate-700 dark:text-slate-300 mt-0.5">
                    ${sc.price.toFixed(4)}
                  </div>
                  <div className="font-num text-[10px] text-slate-500 mt-0.5">
                    {formatSignedNumber(sc.depeg_bps, 2, " bps")} · {formatCompactUsd(sc.circulating_usd)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Protocol 24h Fees + BTC/ETH On-Chain Pulse */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101726] p-5 flex flex-col justify-between gap-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-2">
              Top 協議 24h 手續費收入
            </h3>
            <EChartBox option={feesChartOption} height={240} />
          </div>

          {/* BTC Mempool & ETH Gas */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-200/80 dark:border-slate-800 text-xs">
            <div className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3">
              <div className="flex items-center gap-1.5 font-bold text-amber-500">
                <Cpu className="h-3.5 w-3.5" /> BTC 鏈上脈搏 (Mempool)
              </div>
              <div className="mt-1.5 space-y-1 font-num text-slate-600 dark:text-slate-300">
                <div>區塊高度：{modC?.btc_onchain_mempool?.tip_height?.toLocaleString() ?? "—"}</div>
                <div>
                  手續費：最快 {modC?.btc_onchain_mempool?.recommended_fees?.fastestFee ?? "—"} / 經濟{" "}
                  {modC?.btc_onchain_mempool?.recommended_fees?.economyFee ?? "—"} sat/vB
                </div>
                <div>
                  下次難度預估：
                  <span
                    className={`font-semibold ${trendTextClass(
                      modC?.btc_onchain_mempool?.difficulty_adjustment?.difficultyChange
                    )}`}
                  >
                    {formatSignedPct(
                      modC?.btc_onchain_mempool?.difficulty_adjustment?.difficultyChange
                    )}
                  </span>{" "}
                  (剩 {modC?.btc_onchain_mempool?.difficulty_adjustment?.remainingBlocks ?? "—"} 塊)
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3">
              <div className="font-bold text-indigo-400">ETH 鏈上 & Deribit 選擇權</div>
              <div className="mt-1.5 space-y-1 font-num text-slate-600 dark:text-slate-300">
                <div>
                  ETH 日交易：{modC?.eth_onchain_blockscout?.transactions_today?.toLocaleString() ?? "—"} 筆
                </div>
                <div>
                  Gas (慢/均/快)：{modC?.eth_onchain_blockscout?.gas_prices?.slow ?? "—"} /{" "}
                  {modC?.eth_onchain_blockscout?.gas_prices?.average ?? "—"} /{" "}
                  {modC?.eth_onchain_blockscout?.gas_prices?.fast ?? "—"} Gwei
                </div>
                <div>
                  Deribit P/C OI：BTC {formatNumber(coinsMap.BTC?.deribit_options?.put_call_oi_ratio, 3)} ｜ ETH{" "}
                  {formatNumber(coinsMap.ETH?.deribit_options?.put_call_oi_ratio, 3)}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Full Crypto Brief */}
      <BriefReader title="區塊鏈每日情報與多空結構簡報" slot={bundle.briefs.crypto_onchain} />
    </div>
  );
};
