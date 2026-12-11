"""DefiLlama DeFi 指標來源（公鏈 TVL、穩定幣脫錨檢查、單一協議 TVL 與協議費用排行）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class DefiLlamaSource(BaseSource):
    name = "defillama"
    default_endpoint = "https://api.llama.fi/v2/chains"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        chains_url = str(self.params.get("chains_url", "https://api.llama.fi/v2/chains"))
        stablecoins_url = str(
            self.params.get(
                "stablecoins_url",
                "https://stablecoins.llama.fi/stablecoins?includePrices=true",
            )
        )
        fees_url = str(
            self.params.get(
                "fees_url",
                "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true",
            )
        )
        protocol_tvl_base = str(self.params.get("protocol_tvl_base_url", "https://api.llama.fi/tvl")).rstrip("/")
        hist_chain_tvl_base = str(
            self.params.get("historical_chain_tvl_base_url", "https://api.llama.fi/v2/historicalChainTvl")
        ).rstrip("/")
        include_chain_history = bool(self.params.get("include_chain_history", True))
        top_chains_limit = int(self.params.get("top_chains_limit", 30))
        focus_chains = list(
            self.params.get("focus_chains", ["Ethereum", "Solana", "Arbitrum", "Base", "Cardano"])
        )
        focus_chains_lower = {c.lower() for c in focus_chains}
        top_stables_limit = int(self.params.get("top_stablecoins_limit", 20))
        focus_stablecoins = {
            s.upper() for s in self.params.get("focus_stablecoins", ["USDT", "USDC", "DAI", "USDE"])
        }
        include_fees = bool(self.params.get("include_fees", True))
        top_fees_limit = int(self.params.get("top_fees_limit", 15))
        protocols = list(self.params.get("protocols", ["aave", "lido", "uniswap"]))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []

        # 1. 各公鏈 TVL（輕量端點）
        chains_resp = client.get_json(chains_url, min_interval_sec=min_interval, throttle_key=self.name)
        endpoints_called.append(chains_resp.url)
        raw_chains = chains_resp.data if isinstance(chains_resp.data, list) else []
        sorted_chains = sorted(
            (c for c in raw_chains if isinstance(c, dict)),
            key=lambda x: safe_float(x.get("tvl")) or 0.0,
            reverse=True,
        )
        total_chains_tvl = sum(safe_float(c.get("tvl")) or 0.0 for c in sorted_chains)
        top_chains = [
            {
                "name": c.get("name"),
                "token_symbol": c.get("tokenSymbol"),
                "gecko_id": c.get("gecko_id"),
                "tvl": safe_float(c.get("tvl")),
            }
            for c in sorted_chains[:top_chains_limit]
        ]
        # 確保規格書重點公鏈（含 Cardano）必然納入 focus_chains_tvl，並可首日即算 24h / 7d 變動率
        focus_chains_tvl: list[dict[str, Any]] = []
        for c in sorted_chains:
            cname = str(c.get("name", ""))
            if cname.lower() not in focus_chains_lower:
                continue
            cur_tvl = safe_float(c.get("tvl"))
            chg_1d: float | None = None
            chg_7d: float | None = None
            if include_chain_history:
                try:
                    h_resp = client.get_json(
                        f"{hist_chain_tvl_base}/{cname}",
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(h_resp.url)
                    hist_rows = h_resp.data if isinstance(h_resp.data, list) else []
                    if len(hist_rows) >= 2:
                        latest_hist = safe_float(hist_rows[-1].get("tvl"))
                        prev_1d = safe_float(hist_rows[-2].get("tvl"))
                        ref_now = cur_tvl or latest_hist
                        if ref_now is not None and prev_1d is not None and prev_1d > 0:
                            chg_1d = round((ref_now - prev_1d) / prev_1d * 100.0, 2)
                    if len(hist_rows) >= 8:
                        prev_7d = safe_float(hist_rows[-8].get("tvl"))
                        ref_now = cur_tvl or safe_float(hist_rows[-1].get("tvl"))
                        if ref_now is not None and prev_7d is not None and prev_7d > 0:
                            chg_7d = round((ref_now - prev_7d) / prev_7d * 100.0, 2)
                except HttpFetchError as exc:
                    warnings.append(f"historicalChainTvl({cname}) 失敗：{exc}")
            focus_chains_tvl.append(
                {
                    "name": cname,
                    "token_symbol": c.get("tokenSymbol"),
                    "tvl": cur_tvl,
                    "tvl_change_24h_pct": chg_1d,
                    "tvl_change_7d_pct": chg_7d,
                }
            )

        # 2. 穩定幣總市值與重點穩定幣脫錨檢查（USDT/USDC/DAI/USDe）
        top_stablecoins: list[dict[str, Any]] = []
        focus_stablecoin_checks: list[dict[str, Any]] = []
        total_stablecoins_mcap = 0.0
        try:
            st_resp = client.get_json(stablecoins_url, min_interval_sec=min_interval, throttle_key=self.name)
            endpoints_called.append(st_resp.url)
            pegged_assets = (
                st_resp.data.get("peggedAssets", []) if isinstance(st_resp.data, dict) else []
            )
            extracted: list[dict[str, Any]] = []
            for item in pegged_assets:
                if not isinstance(item, dict):
                    continue
                circ = item.get("circulating") or {}
                mcap = safe_float(circ.get("peggedUSD")) or 0.0
                total_stablecoins_mcap += mcap
                price = safe_float(item.get("price"))
                depeg_bps = round((price - 1.0) * 10000, 2) if price is not None else None
                row = {
                    "name": item.get("name"),
                    "symbol": item.get("symbol"),
                    "peg_type": item.get("pegType"),
                    "peg_mechanism": item.get("pegMechanism"),
                    "price": price,
                    "depeg_bps": depeg_bps,
                    "is_depegged": abs(depeg_bps) >= 30.0 if depeg_bps is not None else None,
                    "circulating_usd": round(mcap, 2),
                }
                extracted.append(row)
                if str(item.get("symbol", "")).upper() in focus_stablecoins:
                    focus_stablecoin_checks.append(row)
            extracted.sort(key=lambda x: x["circulating_usd"], reverse=True)
            # 同名穩定幣（如正版 USDe 與微小同名幣 USDE）按大寫 symbol 去重，僅保留市值最大者
            dedup_focus: dict[str, dict[str, Any]] = {}
            for row in extracted:
                sym_upper = str(row.get("symbol", "")).upper()
                if sym_upper in focus_stablecoins and sym_upper not in dedup_focus:
                    dedup_focus[sym_upper] = row
            focus_stablecoin_checks = sorted(
                dedup_focus.values(), key=lambda x: x["circulating_usd"], reverse=True
            )
            top_stablecoins = extracted[:top_stables_limit]
        except HttpFetchError as exc:
            warnings.append(f"stablecoins 失敗：{exc}")

        # 3. 追蹤單一協議輕量 TVL 端點（/tvl/{slug}）
        protocol_tvls: dict[str, float | None] = {}
        for slug in protocols:
            try:
                p_resp = client.get_json(
                    f"{protocol_tvl_base}/{slug}",
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(p_resp.url)
                protocol_tvls[slug] = safe_float(p_resp.data)
            except HttpFetchError as exc:
                warnings.append(f"protocol_tvl({slug}) 失敗：{exc}")

        # 4. 協議費用／收入排行（記憶體過濾瘦身，只留 Top N 協議精簡欄位）
        top_protocol_fees: list[dict[str, Any]] = []
        total_fees_24h: float | None = None
        if include_fees:
            try:
                f_resp = client.get_json(fees_url, min_interval_sec=min_interval, throttle_key=self.name)
                endpoints_called.append(f_resp.url)
                if isinstance(f_resp.data, dict):
                    total_fees_24h = safe_float(f_resp.data.get("total24h"))
                    raw_prots = f_resp.data.get("protocols", []) or []
                    valid_prots = [
                        p for p in raw_prots if isinstance(p, dict) and (safe_float(p.get("total24h")) or 0.0) > 0
                    ]
                    valid_prots.sort(key=lambda x: safe_float(x.get("total24h")) or 0.0, reverse=True)
                    top_protocol_fees = [
                        {
                            "name": p.get("name"),
                            "category": p.get("category"),
                            "chains": (p.get("chains") or [])[:5],
                            "fees_24h_usd": round(safe_float(p.get("total24h")) or 0.0, 2),
                            "fees_7d_usd": round(safe_float(p.get("total7d")) or 0.0, 2),
                            "change_1d_pct": safe_float(p.get("change_1d")),
                        }
                        for p in valid_prots[:top_fees_limit]
                    ]
            except HttpFetchError as exc:
                warnings.append(f"overview/fees 失敗：{exc}")

        return SourceResult(
            endpoint=chains_url,
            endpoints_called=endpoints_called,
            http_status=chains_resp.status_code,
            status="partial" if warnings else "success",
            records=len(top_chains) + len(top_stablecoins) + len(protocol_tvls) + len(top_protocol_fees),
            warnings=warnings,
            data={
                "total_chains_count": len(sorted_chains),
                "total_chains_tvl_usd": round(total_chains_tvl, 2),
                "focus_chains_tvl": focus_chains_tvl,
                "top_chains": top_chains,
                "total_stablecoins_mcap_usd": round(total_stablecoins_mcap, 2) if total_stablecoins_mcap else None,
                "focus_stablecoin_checks": focus_stablecoin_checks,
                "top_stablecoins": top_stablecoins,
                "protocol_tvls": protocol_tvls,
                "total_protocol_fees_24h_usd": round(total_fees_24h, 2) if total_fees_24h is not None else None,
                "top_protocol_fees": top_protocol_fees,
            },
        )
