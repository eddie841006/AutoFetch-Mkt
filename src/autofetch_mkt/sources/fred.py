"""FRED 總經時間序列來源（需免費註冊 FRED_API_KEY，120 次/分鐘）。"""

from __future__ import annotations

import os
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class FredSource(BaseSource):
    name = "fred"
    default_endpoint = "https://api.stlouisfed.org/fred/series/observations"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        api_key = os.getenv("FRED_API_KEY", "").strip()
        if not api_key:
            raise ValueError("缺少環境變數 FRED_API_KEY，請至 FRED 申請免費 Key 後設定於 .env")

        base_url = str(
            self.params.get("base_url", "https://api.stlouisfed.org/fred/series/observations")
        )
        series_ids = list(self.params.get("series_ids", ["FEDFUNDS", "DGS10", "CPIAUCSL", "UNRATE"]))
        limit = int(self.params.get("limit_per_series", 12))
        min_interval = float(self.params.get("min_interval_sec", 0.6))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        series_data: dict[str, list[dict[str, Any]]] = {}
        total_records = 0
        last_status: int | None = None

        for sid in series_ids:
            try:
                resp = client.get_json(
                    base_url,
                    params={
                        "series_id": sid,
                        "api_key": api_key,
                        "file_type": "json",
                        "sort_order": "desc",
                        "limit": limit,
                    },
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(f"{base_url}?series_id={sid}&limit={limit}")
                last_status = resp.status_code
                obs = resp.data.get("observations", []) if isinstance(resp.data, dict) else []
                parsed = [
                    {"date": o.get("date"), "value": safe_float(o.get("value"))}
                    for o in obs
                    if isinstance(o, dict)
                ]
                series_data[sid] = parsed
                total_records += len(parsed)
            except HttpFetchError as exc:
                if not series_data and sid == series_ids[-1]:
                    raise
                warnings.append(f"series({sid}) 失敗：{exc}")

        return SourceResult(
            endpoint=base_url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_records,
            warnings=warnings,
            data={"series": series_data},
        )
