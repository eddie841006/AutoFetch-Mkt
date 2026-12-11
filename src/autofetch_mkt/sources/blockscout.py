"""Blockscout 多鏈 EVM 鏈上統計來源（免 Key：Ethereum、Base、Arbitrum 等 /api/v2/stats）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float, safe_int


class BlockscoutSource(BaseSource):
    name = "blockscout"
    default_endpoint = "https://eth.blockscout.com/api/v2/stats"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        chains: dict[str, str] = dict(
            self.params.get(
                "chains",
                {
                    "ethereum": "https://eth.blockscout.com/api/v2/stats",
                    "base": "https://base.blockscout.com/api/v2/stats",
                    "arbitrum": "https://arbitrum.blockscout.com/api/v2/stats",
                },
            )
        )
        min_interval = float(self.params.get("min_interval_sec", 0.4))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        stats_by_chain: dict[str, Any] = {}
        last_status: int | None = None

        chain_items = list(chains.items())
        for idx, (chain_name, url) in enumerate(chain_items):
            try:
                resp = client.get_json(url, min_interval_sec=min_interval, throttle_key=self.name)
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                d = resp.data if isinstance(resp.data, dict) else {}
                stats_by_chain[chain_name] = {
                    "coin_price_usd": safe_float(d.get("coin_price")),
                    "coin_price_change_pct": safe_float(d.get("coin_price_change_percentage")),
                    "market_cap_usd": safe_float(d.get("market_cap")),
                    "total_blocks": safe_int(d.get("total_blocks")),
                    "total_transactions": safe_int(d.get("total_transactions")),
                    "transactions_today": safe_int(d.get("transactions_today")),
                    "average_block_time_ms": safe_float(d.get("average_block_time")),
                    "gas_prices": d.get("gas_prices"),
                    "network_utilization_pct": safe_float(d.get("network_utilization_percentage")),
                }
            except HttpFetchError as exc:
                if not stats_by_chain and idx == len(chain_items) - 1:
                    raise
                warnings.append(f"blockscout({chain_name}) 失敗：{exc}")

        first_url = chain_items[0][1] if chain_items else self.default_endpoint
        return SourceResult(
            endpoint=first_url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(stats_by_chain),
            warnings=warnings,
            data={"chains": stats_by_chain},
        )
