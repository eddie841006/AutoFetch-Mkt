"""CoinMarketCap Basic 來源（需免費註冊 CMC_API_KEY，15,000 credits/月，免費版無 OHLCV）。"""

from __future__ import annotations

import os
from typing import Any

from autofetch_mkt.http_client import ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class CoinMarketCapSource(BaseSource):
    name = "coinmarketcap"
    default_endpoint = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/quotes/latest"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        api_key = os.getenv("CMC_API_KEY", "").strip()
        if not api_key:
            raise ValueError("缺少環境變數 CMC_API_KEY，請申請 CoinMarketCap Basic 免費 Key 後設定於 .env")

        url = str(
            self.params.get(
                "base_url",
                "https://pro-api.coinmarketcap.com/v1/cryptocurrency/quotes/latest",
            )
        )
        symbols = [str(s).upper() for s in self.params.get("symbols", ["BTC", "ETH", "SOL", "BNB", "XRP"])]
        convert = str(self.params.get("convert", "USD")).upper()
        min_interval = float(self.params.get("min_interval_sec", 1.0))

        resp = client.get_json(
            url,
            params={"symbol": ",".join(symbols), "convert": convert},
            headers={"X-CMC_PRO_API_KEY": api_key},
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )

        raw_data = resp.data.get("data", {}) if isinstance(resp.data, dict) else {}
        quotes: list[dict[str, Any]] = []
        for sym, item in raw_data.items():
            entry = item[0] if isinstance(item, list) and item else item
            if not isinstance(entry, dict):
                continue
            q = (entry.get("quote") or {}).get(convert) or {}
            quotes.append(
                {
                    "symbol": sym,
                    "name": entry.get("name"),
                    "cmc_rank": entry.get("cmc_rank"),
                    "price": q.get("price"),
                    "volume_24h": q.get("volume_24h"),
                    "percent_change_1h": q.get("percent_change_1h"),
                    "percent_change_24h": q.get("percent_change_24h"),
                    "percent_change_7d": q.get("percent_change_7d"),
                    "market_cap": q.get("market_cap"),
                    "last_updated": q.get("last_updated"),
                }
            )

        return SourceResult(
            endpoint=url,
            endpoints_called=[resp.url],
            http_status=resp.status_code,
            records=len(quotes),
            data={"convert": convert, "quotes": quotes},
        )
