"""GeckoTerminal 多鏈 DEX 熱門池子與 OHLCV 來源（嚴格遵守 30 req/min 節流）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class GeckoTerminalSource(BaseSource):
    name = "geckoterminal"
    default_endpoint = "https://api.geckoterminal.com/api/v2/networks"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.geckoterminal.com/api/v2")).rstrip("/")
        networks = list(self.params.get("networks", ["solana", "eth"]))
        top_pools_n = int(self.params.get("top_pools_per_network", 5))
        ohlcv_pools_n = int(self.params.get("ohlcv_pools_per_network", 1))
        ohlcv_tf = str(self.params.get("ohlcv_timeframe", "hour"))
        ohlcv_limit = int(self.params.get("ohlcv_limit", 24))
        # 免費上限 30 req/min -> 強制最小間隔 >= 2.1 秒
        min_interval = max(float(self.params.get("min_interval_sec", 2.2)), 2.1)

        endpoints_called: list[str] = []
        warnings: list[str] = []
        pools_by_network: dict[str, list[dict[str, Any]]] = {}
        ohlcv_by_pool: dict[str, list[dict[str, Any]]] = {}
        last_status: int | None = None

        for net in networks:
            trend_url = f"{base_url}/networks/{net}/trending_pools"
            try:
                resp = client.get_json(
                    trend_url,
                    headers={"Accept": "application/json;version=20230302"},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                raw_pools = resp.data.get("data", []) if isinstance(resp.data, dict) else []

                parsed_pools: list[dict[str, Any]] = []
                for item in raw_pools[:top_pools_n]:
                    if not isinstance(item, dict):
                        continue
                    attrs = item.get("attributes") or {}
                    price_chg = attrs.get("price_change_percentage") or {}
                    vol_usd = attrs.get("volume_usd") or {}
                    parsed_pools.append(
                        {
                            "id": item.get("id"),
                            "address": attrs.get("address"),
                            "name": attrs.get("name"),
                            "base_token_price_usd": safe_float(attrs.get("base_token_price_usd")),
                            "quote_token_price_usd": safe_float(attrs.get("quote_token_price_usd")),
                            "reserve_in_usd": safe_float(attrs.get("reserve_in_usd")),
                            "volume_h24_usd": safe_float(vol_usd.get("h24")),
                            "price_change_h1": safe_float(price_chg.get("h1")),
                            "price_change_h24": safe_float(price_chg.get("h24")),
                        }
                    )
                pools_by_network[net] = parsed_pools

                # 對每條鏈前 ohlcv_pools_n 個熱門池子補抓 OHLCV
                for pool in parsed_pools[:ohlcv_pools_n]:
                    addr = pool.get("address")
                    if not addr:
                        continue
                    ohlcv_url = f"{base_url}/networks/{net}/pools/{addr}/ohlcv/{ohlcv_tf}"
                    try:
                        o_resp = client.get_json(
                            ohlcv_url,
                            params={"limit": ohlcv_limit},
                            headers={"Accept": "application/json;version=20230302"},
                            min_interval_sec=min_interval,
                            throttle_key=self.name,
                        )
                        endpoints_called.append(o_resp.url)
                        ohlcv_list = (
                            (o_resp.data.get("data") or {})
                            .get("attributes", {})
                            .get("ohlcv_list", [])
                            if isinstance(o_resp.data, dict)
                            else []
                        )
                        ohlcv_by_pool[f"{net}:{addr}"] = [
                            {
                                "timestamp": row[0],
                                "open": safe_float(row[1]),
                                "high": safe_float(row[2]),
                                "low": safe_float(row[3]),
                                "close": safe_float(row[4]),
                                "volume_usd": safe_float(row[5]),
                            }
                            for row in ohlcv_list
                            if isinstance(row, list) and len(row) >= 6
                        ]
                    except HttpFetchError as exc:
                        warnings.append(f"ohlcv({net}:{addr}) 失敗：{exc}")
            except HttpFetchError as exc:
                if not pools_by_network and net == networks[-1]:
                    raise
                warnings.append(f"trending_pools({net}) 失敗：{exc}")

        total_pools = sum(len(v) for v in pools_by_network.values())
        total_bars = sum(len(v) for v in ohlcv_by_pool.values())
        return SourceResult(
            endpoint=f"{base_url}/networks/{{network}}/trending_pools",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_pools + total_bars,
            warnings=warnings,
            data={
                "ohlcv_timeframe": ohlcv_tf,
                "trending_pools": pools_by_network,
                "pool_ohlcv": ohlcv_by_pool,
            },
        )
