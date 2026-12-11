"""Binance 現貨資料來源（使用 data-api.binance.vision，避開被擋的期貨端點）。"""

from __future__ import annotations

import json
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float, safe_int


class BinanceSpotSource(BaseSource):
    name = "binance_spot"
    default_endpoint = "https://data-api.binance.vision/api/v3/ticker/24hr"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://data-api.binance.vision")).rstrip("/")
        symbols = list(self.params.get("symbols", ["BTCUSDT", "ETHUSDT", "SOLUSDT"]))
        depth_symbols = list(self.params.get("depth_symbols", symbols[:3]))
        # 嚴格遵守指南 §5.3：單次 depth 不使用過重的 limit=5000，上限保護為 100
        depth_limit = min(int(self.params.get("depth_limit", 100)), 100)
        kline_symbols = list(self.params.get("kline_symbols", symbols[:3]))
        kline_intervals = list(self.params.get("kline_intervals", ["1h", "1d"]))
        kline_limit = int(self.params.get("kline_limit", 24))
        min_interval = float(self.params.get("min_interval_sec", 0.2))

        endpoints_called: list[str] = []
        warnings: list[str] = []

        # 1. 批量 24hr 行情快照（1 次請求取完所有 symbols）
        ticker_url = f"{base_url}/api/v3/ticker/24hr"
        ticker_resp = client.get_json(
            ticker_url,
            params={"symbols": json.dumps(symbols, separators=(",", ":"))},
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )
        endpoints_called.append(ticker_resp.url)

        raw_tickers = ticker_resp.data if isinstance(ticker_resp.data, list) else [ticker_resp.data]
        tickers: list[dict[str, Any]] = []
        for row in raw_tickers:
            tickers.append(
                {
                    "symbol": row.get("symbol"),
                    "last_price": safe_float(row.get("lastPrice")),
                    "price_change_pct": safe_float(row.get("priceChangePercent")),
                    "high_price": safe_float(row.get("highPrice")),
                    "low_price": safe_float(row.get("lowPrice")),
                    "volume": safe_float(row.get("volume")),
                    "quote_volume": safe_float(row.get("quoteVolume")),
                    "bid_price": safe_float(row.get("bidPrice")),
                    "ask_price": safe_float(row.get("askPrice")),
                    "trades": safe_int(row.get("count")),
                }
            )

        # 2. 訂單簿深度（limit <= 100）
        orderbooks: dict[str, Any] = {}
        for sym in depth_symbols:
            try:
                depth_resp = client.get_json(
                    f"{base_url}/api/v3/depth",
                    params={"symbol": sym, "limit": depth_limit},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(depth_resp.url)
                d = depth_resp.data
                orderbooks[sym] = {
                    "last_update_id": d.get("lastUpdateId"),
                    "bids_count": len(d.get("bids", [])),
                    "asks_count": len(d.get("asks", [])),
                    "bids": d.get("bids", []),
                    "asks": d.get("asks", []),
                }
            except HttpFetchError as exc:
                warnings.append(f"depth({sym}) 失敗：{exc}")

        # 3. K 線資料（OHLCV）
        klines: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for sym in kline_symbols:
            klines[sym] = {}
            for interval in kline_intervals:
                try:
                    k_resp = client.get_json(
                        f"{base_url}/api/v3/klines",
                        params={"symbol": sym, "interval": interval, "limit": kline_limit},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(k_resp.url)
                    parsed = [
                        {
                            "open_time_ms": item[0],
                            "open": safe_float(item[1]),
                            "high": safe_float(item[2]),
                            "low": safe_float(item[3]),
                            "close": safe_float(item[4]),
                            "volume": safe_float(item[5]),
                            "close_time_ms": item[6],
                            "quote_volume": safe_float(item[7]),
                            "trades": safe_int(item[8]),
                        }
                        for item in (k_resp.data or [])
                        if isinstance(item, list) and len(item) >= 9
                    ]
                    klines[sym][interval] = parsed
                except HttpFetchError as exc:
                    warnings.append(f"klines({sym},{interval}) 失敗：{exc}")

        total_klines = sum(len(iv_rows) for sym_map in klines.values() for iv_rows in sym_map.values())
        return SourceResult(
            endpoint=ticker_url,
            endpoints_called=endpoints_called,
            http_status=ticker_resp.status_code,
            status="partial" if warnings else "success",
            records=len(tickers) + len(orderbooks) + total_klines,
            warnings=warnings,
            data={
                "tickers_24hr": tickers,
                "orderbooks": orderbooks,
                "klines": klines,
            },
        )
