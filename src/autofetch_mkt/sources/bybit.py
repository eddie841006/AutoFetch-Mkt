"""Bybit 永續合約公開來源（報價、資金費率、OI 與 K 線；若所在機器被 403 將自動不重試跳過）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class BybitSource(BaseSource):
    name = "bybit"
    default_endpoint = "https://api.bybit.com/v5/market/tickers"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.bybit.com")).rstrip("/")
        category = str(self.params.get("category", "linear"))
        symbols = list(self.params.get("symbols", ["BTCUSDT", "ETHUSDT", "SOLUSDT"]))
        kline_symbols = list(self.params.get("kline_symbols", symbols[:2]))
        kline_interval = str(self.params.get("kline_interval", "60"))
        kline_limit = int(self.params.get("kline_limit", 24))
        include_oi_history = bool(self.params.get("include_oi_history", True))
        min_interval = float(self.params.get("min_interval_sec", 0.25))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        tickers: list[dict[str, Any]] = []
        oi_history_24h: dict[str, Any] = {}
        klines: dict[str, list[dict[str, Any]]] = {}
        last_status: int | None = None

        for sym in symbols:
            resp = client.get_json(
                f"{base_url}/v5/market/tickers",
                params={"category": category, "symbol": sym},
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(resp.url)
            last_status = resp.status_code
            rows = ((resp.data or {}).get("result") or {}).get("list", []) if isinstance(resp.data, dict) else []
            for row in rows:
                tickers.append(
                    {
                        "symbol": row.get("symbol"),
                        "last_price": safe_float(row.get("lastPrice")),
                        "index_price": safe_float(row.get("indexPrice")),
                        "mark_price": safe_float(row.get("markPrice")),
                        "price_24h_pcnt": safe_float(row.get("price24hPcnt")),
                        "funding_rate": safe_float(row.get("fundingRate")),
                        "next_funding_time": row.get("nextFundingTime"),
                        "open_interest": safe_float(row.get("openInterest")),
                        "open_interest_value": safe_float(row.get("openInterestValue")),
                        "turnover_24h": safe_float(row.get("turnover24h")),
                        "volume_24h": safe_float(row.get("volume24h")),
                    }
                )

            if include_oi_history:
                try:
                    oi_resp = client.get_json(
                        f"{base_url}/v5/market/open-interest",
                        params={"category": category, "symbol": sym, "intervalTime": "1h", "limit": 25},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(oi_resp.url)
                    oi_rows = (
                        ((oi_resp.data or {}).get("result") or {}).get("list", [])
                        if isinstance(oi_resp.data, dict)
                        else []
                    )
                    if len(oi_rows) >= 2:
                        oi_now = safe_float(oi_rows[0].get("openInterest"))
                        oi_prev = safe_float(oi_rows[-1].get("openInterest"))
                        chg_pct = (
                            round((oi_now - oi_prev) / oi_prev * 100.0, 2)
                            if oi_now is not None and oi_prev is not None and oi_prev > 0
                            else None
                        )
                        oi_history_24h[sym] = {
                            "oi_latest": oi_now,
                            "oi_24h_ago": oi_prev,
                            "oi_change_24h_pct": chg_pct,
                        }
                except HttpFetchError as exc:
                    warnings.append(f"open-interest({sym}) 失敗：{exc}")

        for sym in kline_symbols:
            try:
                k_resp = client.get_json(
                    f"{base_url}/v5/market/kline",
                    params={"category": category, "symbol": sym, "interval": kline_interval, "limit": kline_limit},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(k_resp.url)
                raw_k = ((k_resp.data or {}).get("result") or {}).get("list", []) if isinstance(k_resp.data, dict) else []
                klines[sym] = [
                    {
                        "start_time_ms": item[0],
                        "open": safe_float(item[1]),
                        "high": safe_float(item[2]),
                        "low": safe_float(item[3]),
                        "close": safe_float(item[4]),
                        "volume": safe_float(item[5]),
                        "turnover": safe_float(item[6]) if len(item) > 6 else None,
                    }
                    for item in raw_k
                    if isinstance(item, list) and len(item) >= 6
                ]
            except HttpFetchError as exc:
                warnings.append(f"kline({sym}) 失敗：{exc}")

        total_klines = sum(len(v) for v in klines.values())
        return SourceResult(
            endpoint=f"{base_url}/v5/market/tickers",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(tickers) + total_klines,
            warnings=warnings,
            data={"category": category, "tickers": tickers, "oi_history_24h": oi_history_24h, "klines": klines},
        )
