"""Finnhub 即時美股報價來源（需免費註冊 FINNHUB_API_KEY，60 次/分鐘；歷史 K 線為付費不呼叫）。"""

from __future__ import annotations

import os
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class FinnhubSource(BaseSource):
    name = "finnhub"
    default_endpoint = "https://finnhub.io/api/v1/quote"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        api_key = os.getenv("FINNHUB_API_KEY", "").strip()
        if not api_key:
            raise ValueError("缺少環境變數 FINNHUB_API_KEY，請申請 Finnhub 免費 Key 後設定於 .env")

        base_url = str(self.params.get("base_url", "https://finnhub.io/api/v1/quote"))
        symbols = [str(s).upper() for s in self.params.get("symbols", ["AAPL", "NVDA", "MSFT", "SPY", "QQQ"])]
        min_interval = max(float(self.params.get("min_interval_sec", 1.1)), 1.05)

        endpoints_called: list[str] = []
        warnings: list[str] = []
        quotes: dict[str, Any] = {}
        last_status: int | None = None

        for sym in symbols:
            try:
                resp = client.get_json(
                    base_url,
                    params={"symbol": sym},
                    headers={"X-Finnhub-Token": api_key},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                d = resp.data if isinstance(resp.data, dict) else {}
                quotes[sym] = {
                    "current": d.get("c"),
                    "change": d.get("d"),
                    "percent_change": d.get("dp"),
                    "high": d.get("h"),
                    "low": d.get("l"),
                    "open": d.get("o"),
                    "previous_close": d.get("pc"),
                    "timestamp": d.get("t"),
                }
            except HttpFetchError as exc:
                if not quotes and sym == symbols[-1]:
                    raise
                warnings.append(f"quote({sym}) 失敗：{exc}")

        return SourceResult(
            endpoint=base_url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(quotes),
            warnings=warnings,
            data={"quotes": quotes},
        )
