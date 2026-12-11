"""Dukascopy 外匯 Tick 歷史來源（免 Key .bi5 LZMA 解壓縮並彙總為最新小時 OHLC 與價差）。"""

from __future__ import annotations

import lzma
import struct
from datetime import timedelta
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


def decode_dukascopy_bi5(raw_bytes: bytes, *, symbol: str) -> dict[str, Any] | None:
    """解碼 Dukascopy .bi5 二進位 tick 檔為小時級 OHLC 與平均價差統計。"""
    if not raw_bytes:
        return None
    decompressed = lzma.decompress(raw_bytes)
    if len(decompressed) < 20:
        return None

    divisor = 1000.0 if "JPY" in symbol.upper() else 100000.0
    tick_count = len(decompressed) // 20

    open_mid = high_mid = low_mid = close_mid = None
    spread_sum = 0.0
    ask_vol_sum = 0.0
    bid_vol_sum = 0.0

    for offset in range(0, tick_count * 20, 20):
        _ms, ask_int, bid_int, ask_vol, bid_vol = struct.unpack_from(">IIIff", decompressed, offset)
        ask = ask_int / divisor
        bid = bid_int / divisor
        mid = (ask + bid) / 2.0
        spread_sum += ask - bid
        ask_vol_sum += ask_vol
        bid_vol_sum += bid_vol

        if open_mid is None:
            open_mid = high_mid = low_mid = mid
        else:
            if mid > high_mid:
                high_mid = mid
            if mid < low_mid:
                low_mid = mid
        close_mid = mid

    return {
        "tick_count": tick_count,
        "open_mid": round(open_mid, 6) if open_mid is not None else None,
        "high_mid": round(high_mid, 6) if high_mid is not None else None,
        "low_mid": round(low_mid, 6) if low_mid is not None else None,
        "close_mid": round(close_mid, 6) if close_mid is not None else None,
        "avg_spread": round(spread_sum / tick_count, 6),
        "total_ask_volume": round(ask_vol_sum, 4),
        "total_bid_volume": round(bid_vol_sum, 4),
    }


class DukascopySource(BaseSource):
    name = "dukascopy"
    default_endpoint = "https://datafeed.dukascopy.com/datafeed"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://datafeed.dukascopy.com/datafeed")).rstrip("/")
        symbols = [str(s).upper() for s in self.params.get("symbols", ["EURUSD", "USDJPY"])]
        # 往回搜尋最新有交易 tick 的小時（預設最多回溯 72 小時以涵蓋週末休市）
        max_lookback_hours = int(self.params.get("max_lookback_hours", 72))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        summaries: dict[str, Any] = {}
        last_status: int | None = None

        anchor_utc = ctx.timestamp.utc_dt.replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)

        for sym in symbols:
            found: dict[str, Any] | None = None
            for step in range(max_lookback_hours):
                dt = anchor_utc - timedelta(hours=step)
                # Dukascopy 月份為 0-indexed（00=Jan, 11=Dec）
                month_zero = f"{dt.month - 1:02d}"
                url = f"{base_url}/{sym}/{dt.year}/{month_zero}/{dt.day:02d}/{dt.hour:02d}h_ticks.bi5"
                try:
                    resp = client.get_bytes(url, min_interval_sec=min_interval, throttle_key=self.name)
                    last_status = resp.status_code
                    decoded = decode_dukascopy_bi5(resp.data, symbol=sym)
                    if decoded is not None:
                        endpoints_called.append(resp.url)
                        found = {
                            "hour_utc": dt.strftime("%Y-%m-%dT%H:00:00Z"),
                            "source_url": resp.url,
                            **decoded,
                        }
                        break
                except HttpFetchError as exc:
                    if exc.status_code == 404:
                        continue
                    warnings.append(f"dukascopy({sym}@{dt.strftime('%Y-%m-%d %H:00Z')}) 失敗：{exc}")
                    break
                except lzma.LZMAError as exc:
                    warnings.append(f"dukascopy({sym}) 解壓縮失敗：{exc}")
                    break

            if found is not None:
                summaries[sym] = found
            else:
                warnings.append(f"dukascopy({sym}) 在回溯 {max_lookback_hours} 小時內查無有效 tick 檔")

        if not summaries:
            raise HttpFetchError("Dukascopy 所有外匯幣對均查無有效資料", status_code=last_status, url=base_url)

        return SourceResult(
            endpoint=f"{base_url}/{{symbol}}/{{year}}/{{month_0idx}}/{{day}}/{{hour}}h_ticks.bi5",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(summaries),
            warnings=warnings,
            data={"hourly_tick_summaries": summaries},
        )
