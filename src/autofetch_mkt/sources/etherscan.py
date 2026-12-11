"""Etherscan V2 來源（需免費 ETHERSCAN_API_KEY；僅查 Ethereum 主網 chainid=1，不含付費鏈）。"""

from __future__ import annotations

import os
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class EtherscanV2Source(BaseSource):
    name = "etherscan"
    default_endpoint = "https://api.etherscan.io/v2/api"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        api_key = os.getenv("ETHERSCAN_API_KEY", "").strip()
        if not api_key:
            raise ValueError("缺少環境變數 ETHERSCAN_API_KEY，請申請 Etherscan 免費 Key 後設定於 .env")

        base_url = str(self.params.get("base_url", "https://api.etherscan.io/v2/api"))
        # 依指南 §4：BNB、Base、OP、Avalanche 已改付費，免費版預設僅查 Ethereum 主網 (chainid=1)
        chain_id = int(self.params.get("chain_id", 1))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        eth_price: Any = None
        gas_oracle: Any = None
        last_status: int | None = None

        # 1. ETH 最新價格
        p_resp = client.get_json(
            base_url,
            params={"chainid": chain_id, "module": "stats", "action": "ethprice", "apikey": api_key},
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )
        endpoints_called.append(f"{base_url}?chainid={chain_id}&module=stats&action=ethprice")
        last_status = p_resp.status_code
        if isinstance(p_resp.data, dict):
            eth_price = p_resp.data.get("result")

        # 2. Gas Oracle
        try:
            g_resp = client.get_json(
                base_url,
                params={"chainid": chain_id, "module": "gastracker", "action": "gasoracle", "apikey": api_key},
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(f"{base_url}?chainid={chain_id}&module=gastracker&action=gasoracle")
            if isinstance(g_resp.data, dict):
                gas_oracle = g_resp.data.get("result")
        except HttpFetchError as exc:
            warnings.append(f"gasoracle 失敗：{exc}")

        return SourceResult(
            endpoint=base_url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(endpoints_called),
            warnings=warnings,
            data={"chain_id": chain_id, "eth_price": eth_price, "gas_oracle": gas_oracle},
        )
