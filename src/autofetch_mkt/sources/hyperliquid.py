"""Hyperliquid 永續合約來源（資金費率、OI、訂單簿與 K 線，內建 allMids 降級容錯）。"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class HyperliquidSource(BaseSource):
    name = "hyperliquid"
    default_endpoint = "https://api.hyperliquid.xyz/info"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        url = str(self.params.get("base_url", "https://api.hyperliquid.xyz/info"))
        target_coins = {c.upper() for c in self.params.get("coins", ["BTC", "ETH", "SOL"])}
        l2_book_coins = list(self.params.get("l2_book_coins", ["BTC", "ETH", "SOL"]))
        l2_levels = int(self.params.get("l2_book_levels", 20))
        candle_coins = list(self.params.get("candle_coins", ["BTC", "ETH", "SOL"]))
        candle_interval = str(self.params.get("candle_interval", "1h"))
        lookback_hours = int(self.params.get("candle_lookback_hours", 24))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        assets_snapshot: list[dict[str, Any]] = []
        all_mids_filtered: dict[str, float | None] = {}
        total_market_oi_usd = 0.0
        primary_status: int | None = 200

        # 1. 優先抓取 metaAndAssetCtxs（含 funding, openInterest, markPx, oraclePx）
        try:
            resp = client.post_json(
                url,
                json_body={"type": "metaAndAssetCtxs"},
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(f"{url}#metaAndAssetCtxs")
            primary_status = resp.status_code

            if isinstance(resp.data, list) and len(resp.data) >= 2:
                universe = resp.data[0].get("universe", []) if isinstance(resp.data[0], dict) else []
                asset_ctxs = resp.data[1] if isinstance(resp.data[1], list) else []
                for meta, ctx_row in zip(universe, asset_ctxs):
                    coin = str(meta.get("name", "")).upper()
                    oi = safe_float(ctx_row.get("openInterest")) or 0.0
                    mark_px = safe_float(ctx_row.get("markPx")) or 0.0
                    oi_usd = oi * mark_px
                    total_market_oi_usd += oi_usd

                    if coin in target_coins:
                        assets_snapshot.append(
                            {
                                "coin": coin,
                                "mark_px": mark_px,
                                "oracle_px": safe_float(ctx_row.get("oraclePx")),
                                "mid_px": safe_float(ctx_row.get("midPx")),
                                "funding_rate": safe_float(ctx_row.get("funding")),
                                "open_interest": oi,
                                "open_interest_usd": round(oi_usd, 2),
                                "day_ntl_vlm": safe_float(ctx_row.get("dayNtlVlm")),
                                "prev_day_px": safe_float(ctx_row.get("prevDayPx")),
                                "premium": safe_float(ctx_row.get("premium")),
                                "max_leverage": meta.get("maxLeverage"),
                            }
                        )
        except HttpFetchError as exc:
            # 依指南實測經驗：若 metaAndAssetCtxs 逾時，自動降級抓 allMids
            warnings.append(f"metaAndAssetCtxs 失敗，已改抓 allMids：{exc}")
            mids_resp = client.post_json(
                url,
                json_body={"type": "allMids"},
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(f"{url}#allMids")
            primary_status = mids_resp.status_code
            if isinstance(mids_resp.data, dict):
                for coin in sorted(target_coins):
                    if coin in mids_resp.data:
                        all_mids_filtered[coin] = safe_float(mids_resp.data[coin])

        # 2. L2 訂單簿深度
        orderbooks: dict[str, Any] = {}
        for coin in l2_book_coins:
            try:
                book_resp = client.post_json(
                    url,
                    json_body={"type": "l2Book", "coin": coin},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(f"{url}#l2Book:{coin}")
                levels = book_resp.data.get("levels", [[], []]) if isinstance(book_resp.data, dict) else [[], []]
                bids = levels[0][:l2_levels] if len(levels) > 0 else []
                asks = levels[1][:l2_levels] if len(levels) > 1 else []
                orderbooks[coin] = {
                    "time": book_resp.data.get("time") if isinstance(book_resp.data, dict) else None,
                    "bids": bids,
                    "asks": asks,
                }
            except HttpFetchError as exc:
                warnings.append(f"l2Book({coin}) 失敗：{exc}")

        # 3. 近期 K 線（candleSnapshot）
        end_ms = int(ctx.timestamp.utc_dt.timestamp() * 1000)
        start_ms = int((ctx.timestamp.utc_dt - timedelta(hours=lookback_hours)).timestamp() * 1000)
        candles: dict[str, list[dict[str, Any]]] = {}
        for coin in candle_coins:
            try:
                c_resp = client.post_json(
                    url,
                    json_body={
                        "type": "candleSnapshot",
                        "req": {
                            "coin": coin,
                            "interval": candle_interval,
                            "startTime": start_ms,
                            "endTime": end_ms,
                        },
                    },
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(f"{url}#candleSnapshot:{coin}")
                rows = c_resp.data if isinstance(c_resp.data, list) else []
                candles[coin] = [
                    {
                        "open_time_ms": r.get("t"),
                        "close_time_ms": r.get("T"),
                        "open": safe_float(r.get("o")),
                        "high": safe_float(r.get("h")),
                        "low": safe_float(r.get("l")),
                        "close": safe_float(r.get("c")),
                        "volume": safe_float(r.get("v")),
                        "trades": r.get("n"),
                    }
                    for r in rows
                    if isinstance(r, dict)
                ]
            except HttpFetchError as exc:
                warnings.append(f"candleSnapshot({coin}) 失敗：{exc}")

        total_candles = sum(len(v) for v in candles.values())
        record_count = len(assets_snapshot) + len(all_mids_filtered) + len(orderbooks) + total_candles
        return SourceResult(
            endpoint=url,
            endpoints_called=endpoints_called,
            http_status=primary_status,
            status="partial" if warnings else "success",
            records=record_count,
            warnings=warnings,
            data={
                "total_market_oi_usd": round(total_market_oi_usd, 2) if total_market_oi_usd else None,
                "perpetuals": assets_snapshot,
                "fallback_all_mids": all_mids_filtered or None,
                "orderbooks": orderbooks,
                "candles": {
                    "interval": candle_interval,
                    "series": candles,
                },
            },
        )
