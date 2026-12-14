"""Farside Investors 美國 BTC / ETH 現貨 ETF 每日資金流與發行商明細來源（免 Key，零額外依賴）。"""

from __future__ import annotations

import re
from datetime import datetime
from html.parser import HTMLParser
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult

_DATE_ROW_RE = re.compile(r"^\d{1,2}\s+[A-Za-z]{3}\s+\d{4}$")


class _HtmlTableParser(HTMLParser):
    """使用標準函式庫 html.parser 解析網頁表格。"""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._cur_table: list[list[str]] | None = None
        self._cur_row: list[str] | None = None
        self._cur_cell: list[str] | None = None
        self._in_cell = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._cur_table = []
        elif tag == "tr" and self._cur_table is not None:
            self._cur_row = []
        elif tag in ("td", "th") and self._cur_row is not None:
            self._in_cell = True
            self._cur_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_cell and self._cur_cell is not None:
            self._cur_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._in_cell:
            if self._cur_row is not None and self._cur_cell is not None:
                text = " ".join("".join(self._cur_cell).split())
                self._cur_row.append(text)
            self._in_cell = False
            self._cur_cell = None
        elif tag == "tr" and self._cur_row is not None:
            if self._cur_table is not None and self._cur_row:
                self._cur_table.append(self._cur_row)
            self._cur_row = None
        elif tag == "table" and self._cur_table is not None:
            if self._cur_table:
                self.tables.append(self._cur_table)
            self._cur_table = None


def _parse_farside_number(raw: str | None) -> float | None:
    """解析 Farside 數值（例如 '(86.3)' -> -86.3，'1,119.9' -> 1119.9，'-' -> None）。"""
    if raw is None:
        return None
    text = raw.strip().replace(",", "")
    if not text or text in {"-", "--", "N/A"}:
        return None
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()
    try:
        val = float(text)
        return -val if negative else val
    except ValueError:
        return None


def _parse_farside_date(raw: str) -> str | None:
    text = raw.strip()
    if not _DATE_ROW_RE.match(text):
        return None
    try:
        return datetime.strptime(text, "%d %b %Y").date().isoformat()
    except ValueError:
        return None


def parse_farside_etf_html(html_text: str, *, recent_days: int = 7) -> dict[str, Any]:
    """解析 Farside BTC/ETH ETF HTML 頁面為結構化每日發行商淨流量（單位：US$M）。"""
    parser = _HtmlTableParser()
    parser.feed(html_text)
    if not parser.tables:
        return {"issuers": [], "recent_sessions": [], "latest": None, "cumulative_total_m": None}

    main_table = max(parser.tables, key=len)

    # 尋找發行商代碼列（通常為第 2 列，含 IBIT / ETHA 等 Ticker）
    issuers: list[str] = []
    for row in main_table[:4]:
        non_empty = [c for c in row if c and c.lower() not in {"date", "fee", "total"}]
        if len(non_empty) >= 5 and all(len(c) <= 8 and c.isupper() for c in non_empty[:5]):
            issuers = [c.strip() for c in row[1:-1] if c.strip()]
            break

    daily_rows: list[dict[str, Any]] = []
    cumulative_total_m: float | None = None

    for row in main_table:
        if not row:
            continue
        first = row[0].strip()
        if first.lower() == "total":
            cumulative_total_m = _parse_farside_number(row[-1])
            continue

        iso_date = _parse_farside_date(first)
        if not iso_date:
            continue

        total_m = _parse_farside_number(row[-1])
        issuer_cells = row[1:-1]
        by_issuer: dict[str, float | None] = {}
        pending_issuers: list[str] = []
        for idx, ticker in enumerate(issuers):
            cell_raw = issuer_cells[idx] if idx < len(issuer_cells) else "-"
            val = _parse_farside_number(cell_raw)
            by_issuer[ticker] = val
            if val is None:
                pending_issuers.append(ticker)

        daily_rows.append(
            {
                "date": iso_date,
                "total_net_flow_m": total_m,
                "by_issuer_m": by_issuer,
                "pending_issuers": pending_issuers,
            }
        )

    recent = daily_rows[-recent_days:] if recent_days > 0 else daily_rows
    latest = recent[-1] if recent else None
    sum_5d = round(
        sum(r["total_net_flow_m"] for r in daily_rows[-5:] if r["total_net_flow_m"] is not None),
        2,
    ) if daily_rows else None

    return {
        "unit": "USD_millions",
        "issuers": issuers,
        "latest": latest,
        "sum_last_5_sessions_m": sum_5d,
        "cumulative_total_m": cumulative_total_m,
        "recent_sessions": recent,
        "source": "farside_etf",
    }


def parse_tftc_btc_etf_json(payload: dict[str, Any], *, recent_days: int = 7) -> dict[str, Any]:
    """解析 TFTC / SoSoValue 公開 BTC 現貨 ETF JSON 為與 Farside 相容之結構（單位：US$M）。"""
    days = payload.get("days")
    if not isinstance(days, list) or not days:
        return {"issuers": [], "recent_sessions": [], "latest": None, "cumulative_total_m": None}

    cumulative_usd = 0.0
    daily_rows: list[dict[str, Any]] = []
    issuers_seen: list[str] = []

    for row in days:
        if not isinstance(row, dict):
            continue
        iso_date = str(row.get("date") or "").strip()
        if not iso_date:
            continue
        net_usd = row.get("netFlowUsd")
        total_m = round(float(net_usd) / 1_000_000.0, 4) if isinstance(net_usd, (int, float)) else None
        if isinstance(net_usd, (int, float)):
            cumulative_usd += float(net_usd)

        per_etf = row.get("perEtfUsd")
        by_issuer: dict[str, float | None] = {}
        pending_issuers: list[str] = []
        if isinstance(per_etf, dict):
            for ticker, val in per_etf.items():
                t = str(ticker).strip()
                if t and t not in issuers_seen:
                    issuers_seen.append(t)
                if isinstance(val, (int, float)):
                    by_issuer[t] = round(float(val) / 1_000_000.0, 4)
                else:
                    by_issuer[t] = None
                    pending_issuers.append(t)

        daily_rows.append(
            {
                "date": iso_date,
                "total_net_flow_m": total_m,
                "by_issuer_m": by_issuer,
                "pending_issuers": pending_issuers,
            }
        )

    recent = daily_rows[-recent_days:] if recent_days > 0 else daily_rows
    latest = recent[-1] if recent else None
    sum_5d = (
        round(
            sum(r["total_net_flow_m"] for r in daily_rows[-5:] if r["total_net_flow_m"] is not None),
            2,
        )
        if daily_rows
        else None
    )
    provider_credit = (payload.get("dataProvider") or {}).get("credit") or "Data provided by SoSoValue"
    return {
        "unit": "USD_millions",
        "issuers": issuers_seen,
        "latest": latest,
        "sum_last_5_sessions_m": sum_5d,
        "cumulative_total_m": round(cumulative_usd / 1_000_000.0, 4),
        "recent_sessions": recent,
        "source": "tftc_open_json",
        "data_provider": provider_credit,
    }


class FarsideEtfSource(BaseSource):
    name = "farside_etf"
    default_endpoint = "https://farside.co.uk/btc/"
    tftc_btc_fallback_url = "https://tftc.io/bitcoin-etf-flows/data.json"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        feeds: dict[str, str] = dict(
            self.params.get(
                "feeds",
                {
                    "BTC": "https://farside.co.uk/btc/",
                    "ETH": "https://farside.co.uk/eth/",
                },
            )
        )
        recent_days = int(self.params.get("recent_days", 7))
        browser_ua = str(
            self.params.get(
                "browser_user_agent",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            )
        )
        min_interval = float(self.params.get("min_interval_sec", 0.5))

        headers = {
            "User-Agent": browser_ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

        endpoints_called: list[str] = []
        warnings: list[str] = []
        etf_flows: dict[str, Any] = {}
        total_records = 0
        last_status: int | None = None

        items = list(feeds.items())
        for idx, (asset, url) in enumerate(items):
            asset_upper = asset.upper()
            try:
                resp = client.get_text(
                    url,
                    headers=headers,
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                parsed = parse_farside_etf_html(resp.data, recent_days=recent_days)
                if parsed.get("recent_sessions"):
                    etf_flows[asset_upper] = parsed
                    total_records += len(parsed["recent_sessions"])
                    continue
                raise HttpFetchError(f"farside_etf({asset_upper}) HTML 未解析出有效交易日", url=url)
            except HttpFetchError as exc:
                # BTC 若遭 Farside 擋下，自動回退至 TFTC / SoSoValue 公開 JSON
                if asset_upper == "BTC":
                    try:
                        fb_resp = client.get_json(
                            self.tftc_btc_fallback_url,
                            headers={"User-Agent": browser_ua, "Accept": "application/json"},
                            min_interval_sec=min_interval,
                            throttle_key="tftc_etf",
                        )
                        endpoints_called.append(fb_resp.url)
                        last_status = fb_resp.status_code
                        fb_parsed = parse_tftc_btc_etf_json(fb_resp.data, recent_days=recent_days)
                        if fb_parsed.get("recent_sessions"):
                            etf_flows["BTC"] = fb_parsed
                            total_records += len(fb_parsed["recent_sessions"])
                            warnings.append(f"farside_etf(BTC) 失敗改用 tftc_open_json：{exc}")
                            continue
                    except HttpFetchError as fb_exc:
                        warnings.append(f"tftc_btc_fallback 失敗：{fb_exc}")

                if not etf_flows and idx == len(items) - 1:
                    raise
                warnings.append(f"farside_etf({asset_upper}) 失敗：{exc}")

        first_url = items[0][1] if items else self.default_endpoint
        return SourceResult(
            endpoint=first_url,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_records,
            warnings=warnings,
            data={"etf_flows": etf_flows},
        )
