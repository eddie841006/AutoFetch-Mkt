"""SEC EDGAR 美股 CIK 對照與最新申報文件來源（強制帶描述性 User-Agent 與 <= 10 req/s）。"""

from __future__ import annotations

import os
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class SecEdgarSource(BaseSource):
    name = "sec_edgar"
    default_endpoint = "https://www.sec.gov/files/company_tickers.json"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        tickers_url = str(
            self.params.get("tickers_url", "https://www.sec.gov/files/company_tickers.json")
        )
        submissions_base = str(
            self.params.get("submissions_base_url", "https://data.sec.gov/submissions")
        ).rstrip("/")
        watchlist = [str(t).upper() for t in self.params.get("watchlist", ["AAPL", "NVDA", "MSFT"])]
        watchlist_set = set(watchlist)
        fetch_filings = bool(self.params.get("fetch_recent_filings", True))
        filings_limit = int(self.params.get("recent_filings_limit", 5))
        # SEC 上限 10 req/s -> 最小間隔強制 >= 0.12 秒
        min_interval = max(float(self.params.get("min_interval_sec", 0.15)), 0.12)

        sec_ua = os.getenv("SEC_EDGAR_USER_AGENT", "").strip()
        warnings: list[str] = []
        if not sec_ua or "example.com" in sec_ua:
            sec_ua = sec_ua or "AutoFetchMkt/1.0 (contact@autofetch-mkt.local)"
            warnings.append(
                "未於環境變數 SEC_EDGAR_USER_AGENT 設定真實聯絡信箱，建議儘速設定以免遭 SEC 限制"
            )

        headers = {
            "User-Agent": sec_ua,
            "Accept-Encoding": "gzip, deflate",
            "Accept": "application/json",
        }

        endpoints_called: list[str] = []
        t_resp = client.get_json(
            tickers_url,
            headers=headers,
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )
        endpoints_called.append(t_resp.url)

        raw_map = t_resp.data if isinstance(t_resp.data, dict) else {}
        matched_companies: list[dict[str, Any]] = []
        for entry in raw_map.values():
            if not isinstance(entry, dict):
                continue
            ticker = str(entry.get("ticker", "")).upper()
            if ticker not in watchlist_set:
                continue
            cik_num = int(entry.get("cik_str", 0))
            cik_padded = f"{cik_num:010d}"
            company_info: dict[str, Any] = {
                "ticker": ticker,
                "cik": cik_padded,
                "title": entry.get("title"),
                "recent_filings": [],
            }

            if fetch_filings and cik_num > 0:
                sub_url = f"{submissions_base}/CIK{cik_padded}.json"
                try:
                    s_resp = client.get_json(
                        sub_url,
                        headers=headers,
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(s_resp.url)
                    recent = (
                        (s_resp.data.get("filings") or {}).get("recent", {})
                        if isinstance(s_resp.data, dict)
                        else {}
                    )
                    forms = recent.get("form", [])
                    filing_dates = recent.get("filingDate", [])
                    report_dates = recent.get("reportDate", [])
                    acc_nums = recent.get("accessionNumber", [])
                    primary_docs = recent.get("primaryDocument", [])

                    filings_out: list[dict[str, Any]] = []
                    for idx in range(min(len(forms), filings_limit)):
                        filings_out.append(
                            {
                                "form": forms[idx],
                                "filing_date": filing_dates[idx] if idx < len(filing_dates) else None,
                                "report_date": report_dates[idx] if idx < len(report_dates) else None,
                                "accession_number": acc_nums[idx] if idx < len(acc_nums) else None,
                                "primary_document": primary_docs[idx] if idx < len(primary_docs) else None,
                            }
                        )
                    company_info["recent_filings"] = filings_out
                except HttpFetchError as exc:
                    warnings.append(f"submissions({ticker}/{cik_padded}) 失敗：{exc}")

            matched_companies.append(company_info)

        return SourceResult(
            endpoint=tickers_url,
            endpoints_called=endpoints_called,
            http_status=t_resp.status_code,
            status="partial" if warnings else "success",
            records=len(matched_companies),
            warnings=warnings,
            data={
                "total_sec_companies": len(raw_map),
                "companies": matched_companies,
            },
        )
