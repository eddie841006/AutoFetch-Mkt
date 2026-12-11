"""Kraken 公開現貨 API 來源（Ticker 與 1H OHLC）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float, safe_int


class KrakenSource(BaseSource):
    name = "kraken"
    default_endpoint = "https://api.kraken.com/0/public/Ticker"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.kraken.com")).rstrip("/")
        pairs = list(self.params.get("pairs", ["XBTUSD", "ETHUSD", "SOLUSD"]))
        ohlc_pairs = list(self.params.get("ohlc_pairs", ["XBTUSD", "ETHUSD"]))
        ohlc_interval = int(self.params.get("ohlc_interval_min", 60))
        ohlc_limit = int(self.params.get("ohlc_limit", 24))
        min_interval = float(self.params.get("min_interval_sec", 0.5))

        endpoints_called: list[str] = []
        warnings: list[str] = []

        t_resp = client.get_json(
            f"{base_url}/0/public/Ticker",
            params={"pair": ",".join(pairs)},
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )
        endpoints_called.append(t_resp.url)
        raw_result = t_resp.data.get("result", {}) if isinstance(t_resp.data, dict) else {}

        tickers: dict[str, Any] = {}
        for pair_key, row in raw_result.items():
            if not isinstance(row, dict):
                continue
            tickers[pair_key] = {
                "ask": safe_float((row.get("a") or [None])[0]),
                "bid": safe_float((row.get("b") or [None])[0]),
                "last": safe_float((row.get("c") or [None])[0]),
                "volume_today": safe_float((row.get("v") or [None, None])[0]),
                "volume_24h": safe_float((row.get("v") or [None, None])[1]),
                "vwap_24h": safe_float((row.get("p") or [None, None])[1]),
                "trades_24h": safe_int((row.get("t") or [None, None])[1]),
                "low_24h": safe_float((row.get("l") or [None, None])[1]),
                "high_24h": safe_float((row.get("h") or [None, None])[1]),
                "open": safe_float(row.get("o")),
            }

        ohlc: dict[str, list[dict[str, Any]]] = {}
        for pair in ohlc_pairs:
            try:
                o_resp = client.get_json(
                    f"{base_url}/0/public/OHLC",
                    params={"pair": pair, "interval": ohlc_interval},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(o_resp.url)
                o_res = o_resp.data.get("result", {}) if isinstance(o_resp.data, dict) else {}
                series_key = next((k for k in o_res if k != "last"), None)
                rows = o_res.get(series_key, []) if series_key else []
                ohlc[pair] = [
                    {
                        "time_sec": r[0],
                        "open": safe_float(r[1]),
                        "high": safe_float(r[2]),
                        "low": safe_float(r[3]),
                        "close": safe_float(r[4]),
                        "vwap": safe_float(r[5]),
                        "volume": safe_float(r[6]),
                        "count": safe_int(r[7]),
                    }
                    for r in rows[-ohlc_limit:]
                    if isinstance(r, list) and len(r) >= 8
                ]
            except HttpFetchError as exc:
                warnings.append(f"OHLC({pair}) 失敗：{exc}")

        total_bars = sum(len(v) for v in ohlc.values())
        return SourceResult(
            endpoint=f"{base_url}/0/public/Ticker",
            endpoints_called=endpoints_called,
            http_status=t_resp.status_code,
            status="partial" if warnings else "success",
            records=len(tickers) + total_bars,
            warnings=warnings,
            data={"tickers": tickers, "ohlc_interval_min": ohlc_interval, "ohlc": ohlc},
        )
