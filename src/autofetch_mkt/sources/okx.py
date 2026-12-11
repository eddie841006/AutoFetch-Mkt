"""OKX 永續合約來源（合約報價、資金費率、未平倉量 OI、訂單簿與 K 線）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class OkxSource(BaseSource):
    name = "okx"
    default_endpoint = "https://www.okx.com/api/v5/market/ticker"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://www.okx.com")).rstrip("/")
        inst_ids = list(self.params.get("inst_ids", ["BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP"]))
        deep_inst_ids = list(self.params.get("deep_inst_ids", inst_ids[:3]))
        book_depth = int(self.params.get("book_depth", 20))
        candle_bar = str(self.params.get("candle_bar", "1H"))
        candle_limit = int(self.params.get("candle_limit", 24))
        include_ls_ratio = bool(self.params.get("include_long_short_ratio", True))
        min_interval = float(self.params.get("min_interval_sec", 0.25))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        instruments: dict[str, dict[str, Any]] = {}
        last_status: int | None = None

        for inst in inst_ids:
            entry: dict[str, Any] = {"inst_id": inst}

            # 1. 合約 Ticker
            t_resp = client.get_json(
                f"{base_url}/api/v5/market/ticker",
                params={"instId": inst},
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(t_resp.url)
            last_status = t_resp.status_code
            t_list = t_resp.data.get("data", []) if isinstance(t_resp.data, dict) else []
            if t_list:
                t0 = t_list[0]
                entry["ticker"] = {
                    "last": safe_float(t0.get("last")),
                    "bid_px": safe_float(t0.get("bidPx")),
                    "ask_px": safe_float(t0.get("askPx")),
                    "open_24h": safe_float(t0.get("open24h")),
                    "high_24h": safe_float(t0.get("high24h")),
                    "low_24h": safe_float(t0.get("low24h")),
                    "vol_24h": safe_float(t0.get("vol24h")),
                    "vol_ccy_24h": safe_float(t0.get("volCcy24h")),
                    "ts": t0.get("ts"),
                }

            # 2. 資金費率
            try:
                f_resp = client.get_json(
                    f"{base_url}/api/v5/public/funding-rate",
                    params={"instId": inst},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(f_resp.url)
                f_list = f_resp.data.get("data", []) if isinstance(f_resp.data, dict) else []
                if f_list:
                    f0 = f_list[0]
                    entry["funding"] = {
                        "funding_rate": safe_float(f0.get("fundingRate")),
                        "next_funding_rate": safe_float(f0.get("nextFundingRate")),
                        "funding_time": f0.get("fundingTime"),
                        "next_funding_time": f0.get("nextFundingTime"),
                    }
            except HttpFetchError as exc:
                warnings.append(f"funding-rate({inst}) 失敗：{exc}")

            # 2.5 資金費率歷史（近 4 期＝過去 24–32 小時，計算 24h 資費變化）
            try:
                fh_resp = client.get_json(
                    f"{base_url}/api/v5/public/funding-rate-history",
                    params={"instId": inst, "limit": 4},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(fh_resp.url)
                fh_list = fh_resp.data.get("data", []) if isinstance(fh_resp.data, dict) else []
                if fh_list:
                    rates_hist = [
                        safe_float(x.get("realizedRate") or x.get("fundingRate"))
                        for x in fh_list
                        if isinstance(x, dict)
                    ]
                    cur_f = (entry.get("funding") or {}).get("funding_rate")
                    rate_24h_ago = rates_hist[2] if len(rates_hist) >= 3 else rates_hist[-1]
                    chg_24h_bps = (
                        round((cur_f - rate_24h_ago) * 10000.0, 3)
                        if cur_f is not None and rate_24h_ago is not None
                        else None
                    )
                    entry["funding_history"] = {
                        "recent_realized_rates": rates_hist,
                        "rate_24h_ago": rate_24h_ago,
                        "change_24h_bps": chg_24h_bps,
                    }
            except HttpFetchError as exc:
                warnings.append(f"funding-rate-history({inst}) 失敗：{exc}")

            # 3. 未平倉量（OI）
            try:
                oi_resp = client.get_json(
                    f"{base_url}/api/v5/public/open-interest",
                    params={"instType": "SWAP", "instId": inst},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(oi_resp.url)
                oi_list = oi_resp.data.get("data", []) if isinstance(oi_resp.data, dict) else []
                if oi_list:
                    o0 = oi_list[0]
                    entry["open_interest"] = {
                        "oi": safe_float(o0.get("oi")),
                        "oi_ccy": safe_float(o0.get("oiCcy")),
                        "oi_usd": safe_float(o0.get("oiUsd")),
                        "ts": o0.get("ts"),
                    }
            except HttpFetchError as exc:
                warnings.append(f"open-interest({inst}) 失敗：{exc}")

            # 3.5 多空人數比與 24h OI 歷史變動（免 Key 公開大數據端點）
            if include_ls_ratio:
                base_ccy = inst.split("-")[0].upper()
                try:
                    ls_resp = client.get_json(
                        f"{base_url}/api/v5/rubik/stat/contracts/long-short-account-ratio",
                        params={"ccy": base_ccy, "period": "1H"},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(ls_resp.url)
                    ls_list = ls_resp.data.get("data", []) if isinstance(ls_resp.data, dict) else []
                    if ls_list:
                        latest_ratio = safe_float(ls_list[0][1]) if len(ls_list[0]) >= 2 else None
                        ratio_24h_ago = (
                            safe_float(ls_list[23][1])
                            if len(ls_list) >= 24 and len(ls_list[23]) >= 2
                            else None
                        )
                        entry["long_short_account_ratio"] = {
                            "latest": latest_ratio,
                            "ratio_24h_ago": ratio_24h_ago,
                            "ts": ls_list[0][0] if ls_list[0] else None,
                        }
                except HttpFetchError as exc:
                    warnings.append(f"long-short-ratio({base_ccy}) 失敗：{exc}")

                # 24h OI 歷史變動（首日執行即可取得 24h OI 變化%）
                try:
                    oih_resp = client.get_json(
                        f"{base_url}/api/v5/rubik/stat/contracts/open-interest-volume",
                        params={"ccy": base_ccy, "period": "1H"},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(oih_resp.url)
                    oih_list = oih_resp.data.get("data", []) if isinstance(oih_resp.data, dict) else []
                    if oih_list and len(oih_list[0]) >= 2:
                        oi_now = safe_float(oih_list[0][1])
                        oi_24h = (
                            safe_float(oih_list[23][1])
                            if len(oih_list) >= 24 and len(oih_list[23]) >= 2
                            else None
                        )
                        oi_chg_pct = (
                            round((oi_now - oi_24h) / oi_24h * 100.0, 2)
                            if oi_now is not None and oi_24h is not None and oi_24h > 0
                            else None
                        )
                        entry["oi_24h_history"] = {
                            "oi_usd_latest": oi_now,
                            "oi_usd_24h_ago": oi_24h,
                            "oi_change_24h_pct": oi_chg_pct,
                            "ts": oih_list[0][0],
                        }
                except HttpFetchError as exc:
                    warnings.append(f"open-interest-volume({base_ccy}) 失敗：{exc}")

            # 4. 訂單簿與 K 線（僅對重點合約抓深度數據）
            if inst in deep_inst_ids:
                try:
                    b_resp = client.get_json(
                        f"{base_url}/api/v5/market/books",
                        params={"instId": inst, "sz": book_depth},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(b_resp.url)
                    b_list = b_resp.data.get("data", []) if isinstance(b_resp.data, dict) else []
                    if b_list:
                        entry["orderbook"] = {
                            "bids": b_list[0].get("bids", []),
                            "asks": b_list[0].get("asks", []),
                            "ts": b_list[0].get("ts"),
                        }
                except HttpFetchError as exc:
                    warnings.append(f"books({inst}) 失敗：{exc}")

                try:
                    c_resp = client.get_json(
                        f"{base_url}/api/v5/market/candles",
                        params={"instId": inst, "bar": candle_bar, "limit": candle_limit},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(c_resp.url)
                    c_list = c_resp.data.get("data", []) if isinstance(c_resp.data, dict) else []
                    entry["candles"] = [
                        {
                            "ts_ms": row[0],
                            "open": safe_float(row[1]),
                            "high": safe_float(row[2]),
                            "low": safe_float(row[3]),
                            "close": safe_float(row[4]),
                            "vol": safe_float(row[5]),
                            "vol_ccy": safe_float(row[6]),
                            "vol_ccy_quote": safe_float(row[7]) if len(row) > 7 else None,
                            "confirm": row[8] if len(row) > 8 else None,
                        }
                        for row in c_list
                        if isinstance(row, list) and len(row) >= 7
                    ]
                except HttpFetchError as exc:
                    warnings.append(f"candles({inst}) 失敗：{exc}")

            instruments[inst] = entry

        total_candles = sum(len(v.get("candles", [])) for v in instruments.values())
        return SourceResult(
            endpoint=f"{base_url}/api/v5/market/ticker",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(instruments) + total_candles,
            warnings=warnings,
            data={
                "candle_bar": candle_bar,
                "instruments": instruments,
            },
        )
