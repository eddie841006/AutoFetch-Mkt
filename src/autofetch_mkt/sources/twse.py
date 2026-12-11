"""TWSE 證交所 OpenAPI 來源（STOCK_DAY_ALL + BWIBBU_ALL，含程式內過濾與民國年轉西元）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import roc_to_ad_date, safe_float, safe_int


class TwseSource(BaseSource):
    name = "twse"
    default_endpoint = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        stock_day_url = str(
            self.params.get(
                "stock_day_all_url",
                "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
            )
        )
        bwibbu_url = str(
            self.params.get(
                "bwibbu_all_url",
                "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL",
            )
        )
        raw_watchlist = [str(code).strip().upper() for code in self.params.get("watchlist", ["2330", "0050"])]
        keep_all = "ALL" in raw_watchlist
        watchlist_set = set(raw_watchlist)
        min_interval = float(self.params.get("min_interval_sec", 0.5))

        endpoints_called: list[str] = []
        warnings: list[str] = []

        # 1. 全市場日行情（STOCK_DAY_ALL）
        day_resp = client.get_json(stock_day_url, min_interval_sec=min_interval, throttle_key=self.name)
        endpoints_called.append(day_resp.url)
        raw_day_rows = day_resp.data if isinstance(day_resp.data, list) else []

        # 2. 本益比／股價淨值比／殖利率（BWIBBU_ALL）
        valuation_map: dict[str, dict[str, Any]] = {}
        try:
            val_resp = client.get_json(bwibbu_url, min_interval_sec=min_interval, throttle_key=self.name)
            endpoints_called.append(val_resp.url)
            raw_val_rows = val_resp.data if isinstance(val_resp.data, list) else []
            for row in raw_val_rows:
                if not isinstance(row, dict):
                    continue
                code = str(row.get("Code", "")).strip()
                if not code or (not keep_all and code not in watchlist_set):
                    continue
                valuation_map[code] = {
                    "pe_ratio": safe_float(row.get("PEratio")),
                    "dividend_yield": safe_float(row.get("DividendYield")),
                    "pb_ratio": safe_float(row.get("PBratio")),
                    "valuation_date": roc_to_ad_date(row.get("Date")),
                }
        except HttpFetchError as exc:
            warnings.append(f"BWIBBU_ALL 失敗：{exc}")

        stocks: list[dict[str, Any]] = []
        market_date_ad: str | None = None
        market_date_roc: str | None = None

        for row in raw_day_rows:
            if not isinstance(row, dict):
                continue
            raw_date = row.get("Date")
            if raw_date and market_date_roc is None:
                market_date_roc = str(raw_date).strip()
                market_date_ad = roc_to_ad_date(market_date_roc)

            code = str(row.get("Code", "")).strip()
            if not code or (not keep_all and code not in watchlist_set):
                continue

            ad_date = roc_to_ad_date(raw_date) or market_date_ad
            item: dict[str, Any] = {
                "code": code,
                "name": str(row.get("Name", "")).strip(),
                "date": ad_date,
                "date_roc": str(raw_date).strip() if raw_date is not None else None,
                "trade_volume": safe_int(row.get("TradeVolume")),
                "trade_value": safe_int(row.get("TradeValue")),
                "open": safe_float(row.get("OpeningPrice")),
                "high": safe_float(row.get("HighestPrice")),
                "low": safe_float(row.get("LowestPrice")),
                "close": safe_float(row.get("ClosingPrice")),
                "change": safe_float(row.get("Change")),
                "transactions": safe_int(row.get("Transaction")),
            }
            if code in valuation_map:
                item.update(valuation_map[code])
            stocks.append(item)

        return SourceResult(
            endpoint=stock_day_url,
            endpoints_called=endpoints_called,
            http_status=day_resp.status_code,
            status="partial" if warnings else "success",
            records=len(stocks),
            warnings=warnings,
            data={
                "market_date": market_date_ad,
                "market_date_roc": market_date_roc,
                "total_market_stocks": len(raw_day_rows),
                "filtered_mode": "ALL" if keep_all else "watchlist",
                "stocks": stocks,
            },
        )
