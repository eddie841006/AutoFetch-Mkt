"""FinMind 台股日線與籌碼資料來源（支援選填 FINMIND_TOKEN 環境變數）。"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class FinMindSource(BaseSource):
    name = "finmind"
    default_endpoint = "https://api.finmindtrade.com/api/v4/data"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.finmindtrade.com/api/v4/data"))
        watchlist = [str(code).strip() for code in self.params.get("watchlist", ["2330", "0050"])]
        datasets = list(
            self.params.get(
                "datasets",
                ["TaiwanStockPrice", "TaiwanStockInstitutionalInvestorsBuySell"],
            )
        )
        lookback_days = int(self.params.get("lookback_days", 7))
        min_interval = float(self.params.get("min_interval_sec", 0.5))

        token = os.getenv("FINMIND_TOKEN", "").strip()
        end_date = ctx.timestamp.taipei_dt.date()
        start_date = end_date - timedelta(days=lookback_days)

        endpoints_called: list[str] = []
        warnings: list[str] = []
        data_by_dataset: dict[str, dict[str, list[dict[str, Any]]]] = {ds: {} for ds in datasets}
        total_records = 0
        last_status: int | None = None

        for ds in datasets:
            for stock_id in watchlist:
                query_params: dict[str, Any] = {
                    "dataset": ds,
                    "data_id": stock_id,
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                }
                if token:
                    query_params["token"] = token

                try:
                    resp = client.get_json(
                        base_url,
                        params=query_params,
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    # 日誌不記錄 token，避免敏感資訊外洩
                    safe_url = (
                        f"{base_url}?dataset={ds}&data_id={stock_id}"
                        f"&start_date={start_date.isoformat()}&end_date={end_date.isoformat()}"
                    )
                    endpoints_called.append(safe_url)
                    last_status = resp.status_code

                    rows = resp.data.get("data", []) if isinstance(resp.data, dict) else []
                    api_status = resp.data.get("status") if isinstance(resp.data, dict) else None
                    if api_status not in (None, 200):
                        msg = resp.data.get("msg", "unknown") if isinstance(resp.data, dict) else "unknown"
                        warnings.append(f"{ds}({stock_id}) API 回傳非 200：{api_status} ({msg})")
                        continue

                    data_by_dataset[ds][stock_id] = rows
                    total_records += len(rows)
                except HttpFetchError as exc:
                    warnings.append(f"{ds}({stock_id}) 失敗：{exc}")

        if not endpoints_called:
            raise HttpFetchError("FinMind 所有查詢均失敗", status_code=last_status, url=base_url)

        return SourceResult(
            endpoint=base_url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_records,
            warnings=warnings,
            data={
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "used_token": bool(token),
                "datasets": data_by_dataset,
            },
        )
