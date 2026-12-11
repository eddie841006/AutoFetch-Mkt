"""Twelve Data 時間序列來源（需免費註冊 TWELVEDATA_API_KEY，800 次/天）。"""

from __future__ import annotations

import os
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class TwelveDataSource(BaseSource):
    name = "twelvedata"
    default_endpoint = "https://api.twelvedata.com/time_series"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        api_key = os.getenv("TWELVEDATA_API_KEY", "").strip()
        if not api_key:
            raise ValueError("缺少環境變數 TWELVEDATA_API_KEY，請申請 Twelve Data 免費 Key 後設定於 .env")

        base_url = str(self.params.get("base_url", "https://api.twelvedata.com/time_series"))
        symbols = list(self.params.get("symbols", ["SPY", "QQQ", "USD/TWD"]))
        interval = str(self.params.get("interval", "1day"))
        outputsize = int(self.params.get("outputsize", 10))
        # 免費版每分鐘上限 8 credits，設定安全最小間隔 8 秒
        min_interval = max(float(self.params.get("min_interval_sec", 8.0)), 8.0)

        endpoints_called: list[str] = []
        warnings: list[str] = []
        series: dict[str, list[dict[str, Any]]] = {}
        total_records = 0
        last_status: int | None = None

        for sym in symbols:
            try:
                resp = client.get_json(
                    base_url,
                    params={
                        "symbol": sym,
                        "interval": interval,
                        "outputsize": outputsize,
                        "apikey": api_key,
                    },
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(f"{base_url}?symbol={sym}&interval={interval}&outputsize={outputsize}")
                last_status = resp.status_code
                if isinstance(resp.data, dict) and resp.data.get("status") == "error":
                    warnings.append(f"time_series({sym}) API 錯誤：{resp.data.get('message')}")
                    continue
                vals = resp.data.get("values", []) if isinstance(resp.data, dict) else []
                parsed = [
                    {
                        "datetime": v.get("datetime"),
                        "open": safe_float(v.get("open")),
                        "high": safe_float(v.get("high")),
                        "low": safe_float(v.get("low")),
                        "close": safe_float(v.get("close")),
                        "volume": safe_float(v.get("volume")),
                    }
                    for v in vals
                    if isinstance(v, dict)
                ]
                series[sym] = parsed
                total_records += len(parsed)
            except HttpFetchError as exc:
                if not series and sym == symbols[-1]:
                    raise
                warnings.append(f"time_series({sym}) 失敗：{exc}")

        return SourceResult(
            endpoint=base_url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_records,
            warnings=warnings,
            data={"interval": interval, "series": series},
        )
