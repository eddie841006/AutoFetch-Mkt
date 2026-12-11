"""mempool.space 比特幣鏈上數據來源（免 Key：推薦手續費、區塊高度、Mempool 狀態與算力）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_int


class MempoolSpaceSource(BaseSource):
    name = "mempool"
    default_endpoint = "https://mempool.space/api/v1/fees/recommended"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://mempool.space/api")).rstrip("/")
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []

        # 1. 推薦手續費（sat/vB）
        fees_resp = client.get_json(
            f"{base_url}/v1/fees/recommended",
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )
        endpoints_called.append(fees_resp.url)

        # 2. 最新區塊高度（純文字）
        tip_height: int | None = None
        try:
            h_resp = client.get_text(
                f"{base_url}/blocks/tip/height",
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(h_resp.url)
            tip_height = safe_int(h_resp.data)
        except HttpFetchError as exc:
            warnings.append(f"tip_height 失敗：{exc}")

        # 3. Mempool 積壓概況
        mempool_stats: dict[str, Any] | None = None
        try:
            m_resp = client.get_json(
                f"{base_url}/mempool",
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(m_resp.url)
            if isinstance(m_resp.data, dict):
                mempool_stats = {
                    "count": m_resp.data.get("count"),
                    "vsize": m_resp.data.get("vsize"),
                    "total_fee": m_resp.data.get("total_fee"),
                }
        except HttpFetchError as exc:
            warnings.append(f"mempool 失敗：{exc}")

        # 4. 難度調整進度
        difficulty_adj: dict[str, Any] | None = None
        try:
            d_resp = client.get_json(
                f"{base_url}/v1/difficulty-adjustment",
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(d_resp.url)
            if isinstance(d_resp.data, dict):
                difficulty_adj = d_resp.data
        except HttpFetchError as exc:
            warnings.append(f"difficulty-adjustment 失敗：{exc}")

        return SourceResult(
            endpoint=f"{base_url}/v1/fees/recommended",
            endpoints_called=endpoints_called,
            http_status=fees_resp.status_code,
            status="partial" if warnings else "success",
            records=len(endpoints_called),
            warnings=warnings,
            data={
                "tip_height": tip_height,
                "recommended_fees": fees_resp.data,
                "mempool": mempool_stats,
                "difficulty_adjustment": difficulty_adj,
            },
        )
