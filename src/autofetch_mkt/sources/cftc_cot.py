"""CFTC COT 期貨持倉報告來源（免 Key，透過 CFTC Socrata Open Data API 抓取最新持倉）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_int


class CftcCotSource(BaseSource):
    name = "cftc_cot"
    default_endpoint = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        # 6dca-aqww 為 Legacy Futures Only 報表（涵蓋 1986 年至今）
        url = str(
            self.params.get(
                "base_url",
                "https://publicreporting.cftc.gov/resource/6dca-aqww.json",
            )
        )
        # 預設追蹤重點期貨合約關鍵字（S&P 500、黃金、WTI 原油、比特幣、美元指數）
        market_keywords = list(
            self.params.get(
                "market_keywords",
                ["E-MINI S&P 500", "GOLD - COMMODITY", "CRUDE OIL, LIGHT SWEET", "BITCOIN - CHICAGO"],
            )
        )
        rows_per_market = int(self.params.get("rows_per_market", 2))
        min_interval = float(self.params.get("min_interval_sec", 0.4))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        reports_by_keyword: dict[str, list[dict[str, Any]]] = {}
        total_records = 0
        last_status: int | None = None

        for kw in market_keywords:
            safe_kw = kw.replace("'", "''").upper()
            try:
                resp = client.get_json(
                    url,
                    params={
                        "$where": f"upper(market_and_exchange_names) like '%{safe_kw}%'",
                        "$order": "report_date_as_yyyy_mm_dd DESC",
                        "$limit": rows_per_market,
                    },
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                raw_rows = resp.data if isinstance(resp.data, list) else []
                parsed: list[dict[str, Any]] = []
                for row in raw_rows:
                    if not isinstance(row, dict):
                        continue
                    noncomm_long = safe_int(row.get("noncomm_positions_long_all"))
                    noncomm_short = safe_int(row.get("noncomm_positions_short_all"))
                    net_noncomm = (
                        noncomm_long - noncomm_short
                        if noncomm_long is not None and noncomm_short is not None
                        else None
                    )
                    parsed.append(
                        {
                            "market_name": row.get("market_and_exchange_names"),
                            "report_date": str(row.get("report_date_as_yyyy_mm_dd", ""))[:10],
                            "open_interest_all": safe_int(row.get("open_interest_all")),
                            "noncomm_long": noncomm_long,
                            "noncomm_short": noncomm_short,
                            "noncomm_net": net_noncomm,
                            "comm_long": safe_int(row.get("comm_positions_long_all")),
                            "comm_short": safe_int(row.get("comm_positions_short_all")),
                            "change_in_oi_all": safe_int(row.get("change_in_open_interest_all")),
                        }
                    )
                reports_by_keyword[kw] = parsed
                total_records += len(parsed)
            except HttpFetchError as exc:
                if not reports_by_keyword and kw == market_keywords[-1]:
                    raise
                warnings.append(f"cot({kw}) 失敗：{exc}")

        return SourceResult(
            endpoint=url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_records,
            warnings=warnings,
            data={"reports": reports_by_keyword},
        )
