"""DexScreener DEX 熱門幣對與流動性快照來源。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class DexScreenerSource(BaseSource):
    name = "dexscreener"
    default_endpoint = "https://api.dexscreener.com/latest/dex/search"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.dexscreener.com")).rstrip("/")
        queries = list(self.params.get("queries", ["SOL", "ETH"]))
        top_n = int(self.params.get("top_pairs_per_query", 10))
        min_liq = float(self.params.get("min_liquidity_usd", 100000))
        min_interval = float(self.params.get("min_interval_sec", 0.4))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        results_by_query: dict[str, list[dict[str, Any]]] = {}
        last_status: int | None = None

        for query in queries:
            url = f"{base_url}/latest/dex/search"
            try:
                resp = client.get_json(
                    url,
                    params={"q": query},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code

                raw_pairs = resp.data.get("pairs", []) if isinstance(resp.data, dict) else []
                filtered: list[dict[str, Any]] = []
                for p in raw_pairs:
                    if not isinstance(p, dict):
                        continue
                    liq_usd = safe_float((p.get("liquidity") or {}).get("usd")) or 0.0
                    if liq_usd < min_liq:
                        continue
                    vol_24h = safe_float((p.get("volume") or {}).get("h24")) or 0.0
                    filtered.append(
                        {
                            "chain_id": p.get("chainId"),
                            "dex_id": p.get("dexId"),
                            "pair_address": p.get("pairAddress"),
                            "base_symbol": (p.get("baseToken") or {}).get("symbol"),
                            "quote_symbol": (p.get("quoteToken") or {}).get("symbol"),
                            "price_usd": safe_float(p.get("priceUsd")),
                            "price_change_h1": safe_float((p.get("priceChange") or {}).get("h1")),
                            "price_change_h24": safe_float((p.get("priceChange") or {}).get("h24")),
                            "volume_h24_usd": vol_24h,
                            "liquidity_usd": liq_usd,
                            "fdv": safe_float(p.get("fdv")),
                            "market_cap": safe_float(p.get("marketCap")),
                        }
                    )

                filtered.sort(key=lambda x: x["volume_h24_usd"], reverse=True)
                results_by_query[query] = filtered[:top_n]
            except HttpFetchError as exc:
                if not results_by_query and query == queries[-1]:
                    raise
                warnings.append(f"search({query}) 失敗：{exc}")

        total_pairs = sum(len(v) for v in results_by_query.values())
        return SourceResult(
            endpoint=f"{base_url}/latest/dex/search",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_pairs,
            warnings=warnings,
            data={
                "min_liquidity_usd": min_liq,
                "pairs_by_query": results_by_query,
            },
        )
