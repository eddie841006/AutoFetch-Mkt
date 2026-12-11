"""Tiingo 美股 EOD 日線歷史來源（需免費註冊 TIINGO_API_KEY，1,000 次/天）。"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class TiingoSource(BaseSource):
    name = "tiingo"
    default_endpoint = "https://api.tiingo.com/tiingo/daily"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        api_key = os.getenv("TIINGO_API_KEY", "").strip()
        if not api_key:
            raise ValueError("缺少環境變數 TIINGO_API_KEY，請申請 Tiingo 免費 Key 後設定於 .env")

        base_url = str(self.params.get("base_url", "https://api.tiingo.com/tiingo/daily")).rstrip("/")
        symbols = [str(s).upper() for s in self.params.get("symbols", ["AAPL", "NVDA", "SPY", "QQQ"])]
        lookback_days = int(self.params.get("lookback_days", 14))
        min_interval = float(self.params.get("min_interval_sec", 0.5))

        start_date = (ctx.timestamp.utc_dt.date() - timedelta(days=lookback_days)).isoformat()
        headers = {"Authorization": f"Token {api_key}"}

        endpoints_called: list[str] = []
        warnings: list[str] = []
        prices: dict[str, list[dict[str, Any]]] = {}
        total_records = 0
        last_status: int | None = None

        for sym in symbols:
            url = f"{base_url}/{sym}/prices"
            try:
                resp = client.get_json(
                    url,
                    params={"startDate": start_date},
                    headers=headers,
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                rows = resp.data if isinstance(resp.data, list) else []
                parsed = [
                    {
                        "date": str(r.get("date", ""))[:10],
                        "open": r.get("open"),
                        "high": r.get("high"),
                        "low": r.get("low"),
                        "close": r.get("close"),
                        "volume": r.get("volume"),
                        "adj_close": r.get("adjClose"),
                    }
                    for r in rows
                    if isinstance(r, dict)
                ]
                prices[sym] = parsed
                total_records += len(parsed)
            except HttpFetchError as exc:
                if not prices and sym == symbols[-1]:
                    raise
                warnings.append(f"prices({sym}) 失敗：{exc}")

        return SourceResult(
            endpoint=f"{base_url}/{{symbol}}/prices",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_records,
            warnings=warnings,
            data={"start_date": start_date, "prices": prices},
        )
