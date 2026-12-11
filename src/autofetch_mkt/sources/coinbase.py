"""Coinbase 公開市場 API 來源（Ticker 與 1H K 線；本機若遭 SSL 攔截可於 Muse 海外主機啟用）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class CoinbaseSource(BaseSource):
    name = "coinbase"
    default_endpoint = "https://api.exchange.coinbase.com/products/BTC-USD/ticker"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.exchange.coinbase.com")).rstrip("/")
        products = list(self.params.get("products", ["BTC-USD", "ETH-USD", "SOL-USD"]))
        granularity = int(self.params.get("candle_granularity_sec", 3600))
        candle_limit = int(self.params.get("candle_limit", 24))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        tickers: dict[str, Any] = {}
        candles: dict[str, list[dict[str, Any]]] = {}
        last_status: int | None = None

        for prod in products:
            t_resp = client.get_json(
                f"{base_url}/products/{prod}/ticker",
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(t_resp.url)
            last_status = t_resp.status_code
            d = t_resp.data if isinstance(t_resp.data, dict) else {}
            tickers[prod] = {
                "price": safe_float(d.get("price")),
                "bid": safe_float(d.get("bid")),
                "ask": safe_float(d.get("ask")),
                "volume": safe_float(d.get("volume")),
                "time": d.get("time"),
            }

            try:
                c_resp = client.get_json(
                    f"{base_url}/products/{prod}/candles",
                    params={"granularity": granularity},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(c_resp.url)
                rows = c_resp.data if isinstance(c_resp.data, list) else []
                candles[prod] = [
                    {
                        "time_sec": r[0],
                        "low": safe_float(r[1]),
                        "high": safe_float(r[2]),
                        "open": safe_float(r[3]),
                        "close": safe_float(r[4]),
                        "volume": safe_float(r[5]),
                    }
                    for r in rows[:candle_limit]
                    if isinstance(r, list) and len(r) >= 6
                ]
            except HttpFetchError as exc:
                warnings.append(f"candles({prod}) 失敗：{exc}")

        total_bars = sum(len(v) for v in candles.values())
        return SourceResult(
            endpoint=f"{base_url}/products/{{product_id}}/ticker",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(tickers) + total_bars,
            warnings=warnings,
            data={"tickers": tickers, "candles": candles},
        )
