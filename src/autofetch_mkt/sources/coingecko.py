"""CoinGecko 市場快照與全網 Dominance（BTC.D / ETH.D）來源。"""

from __future__ import annotations

import os
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class CoinGeckoSource(BaseSource):
    name = "coingecko"
    default_endpoint = "https://api.coingecko.com/api/v3/coins/markets"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.coingecko.com/api/v3")).rstrip("/")
        coin_ids = list(self.params.get("coin_ids", ["bitcoin", "ethereum", "solana", "cardano", "dogecoin"]))
        vs_currency = str(self.params.get("vs_currency", "usd"))
        include_global = bool(self.params.get("include_global", True))
        min_interval = float(self.params.get("min_interval_sec", 13.0))

        headers: dict[str, str] = {}
        demo_key = os.getenv("COINGECKO_DEMO_API_KEY", "").strip()
        if demo_key:
            headers["x-cg-demo-api-key"] = demo_key
            min_interval = min(min_interval, 1.0)

        endpoints_called: list[str] = []
        warnings: list[str] = []

        url = f"{base_url}/coins/markets"
        resp = client.get_json(
            url,
            params={
                "vs_currency": vs_currency,
                "ids": ",".join(coin_ids),
                "order": "market_cap_desc",
                "per_page": max(len(coin_ids), 10),
                "page": 1,
                "sparkline": "false",
                "price_change_percentage": "1h,24h,7d",
            },
            headers=headers,
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )
        endpoints_called.append(resp.url)

        rows = resp.data if isinstance(resp.data, list) else []
        cleaned: list[dict[str, Any]] = [
            {
                "id": item.get("id"),
                "symbol": item.get("symbol"),
                "name": item.get("name"),
                "current_price": item.get("current_price"),
                "market_cap": item.get("market_cap"),
                "market_cap_rank": item.get("market_cap_rank"),
                "total_volume": item.get("total_volume"),
                "high_24h": item.get("high_24h"),
                "low_24h": item.get("low_24h"),
                "price_change_pct_1h": item.get("price_change_percentage_1h_in_currency"),
                "price_change_pct_24h": item.get("price_change_percentage_24h"),
                "price_change_pct_7d": item.get("price_change_percentage_7d_in_currency"),
                "circulating_supply": item.get("circulating_supply"),
                "last_updated": item.get("last_updated"),
            }
            for item in rows
            if isinstance(item, dict)
        ]

        global_summary: dict[str, Any] | None = None
        if include_global:
            try:
                g_resp = client.get_json(
                    f"{base_url}/global",
                    headers=headers,
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(g_resp.url)
                g_data = g_resp.data.get("data", {}) if isinstance(g_resp.data, dict) else {}
                dom = g_data.get("market_cap_percentage") or {}
                mcap = g_data.get("total_market_cap") or {}
                vol = g_data.get("total_volume") or {}
                global_summary = {
                    "total_market_cap_usd": mcap.get("usd"),
                    "total_volume_24h_usd": vol.get("usd"),
                    "market_cap_change_pct_24h_usd": g_data.get("market_cap_change_percentage_24h_usd"),
                    "btc_dominance_pct": round(float(dom["btc"]), 3) if "btc" in dom else None,
                    "eth_dominance_pct": round(float(dom["eth"]), 3) if "eth" in dom else None,
                    "usdt_dominance_pct": round(float(dom["usdt"]), 3) if "usdt" in dom else None,
                    "updated_at": g_data.get("updated_at"),
                }
            except HttpFetchError as exc:
                warnings.append(f"global 失敗：{exc}")

        return SourceResult(
            endpoint=url,
            endpoints_called=endpoints_called,
            http_status=resp.status_code,
            status="partial" if warnings else "success",
            records=len(cleaned) + (1 if global_summary else 0),
            warnings=warnings,
            data={
                "vs_currency": vs_currency,
                "used_demo_key": bool(demo_key),
                "global": global_summary,
                "markets": cleaned,
            },
        )
