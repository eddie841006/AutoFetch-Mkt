"""CBOE 選擇權鏈來源（帶瀏覽器 UA 與 Referer，並針對 13.8MB 原始檔進行近月/價平精簡瘦身）。"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float, safe_int

# OCC 選擇權代碼，例如 SPX261218C05900000 或 SPXW261218P05850000
_OCC_OPTION_RE = re.compile(r"^[A-Z0-9]+?(\d{6})([CP])(\d{8})$")


def parse_occ_symbol(option_code: str) -> tuple[date, str, float] | None:
    """解析 OCC 選擇權代碼為（到期日, C/P, 履約價）。"""
    match = _OCC_OPTION_RE.match(option_code.strip().upper())
    if not match:
        return None
    yymmdd, opt_type, strike_raw = match.group(1), match.group(2), match.group(3)
    try:
        exp_date = datetime.strptime(yymmdd, "%y%m%d").date()
    except ValueError:
        return None
    strike = int(strike_raw) / 1000.0
    return exp_date, opt_type, strike


class CboeSource(BaseSource):
    name = "cboe"
    default_endpoint = "https://cdn.cboe.com/api/global/delayed_quotes/options/_SPX.json"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(
            self.params.get(
                "base_url",
                "https://cdn.cboe.com/api/global/delayed_quotes/options",
            )
        ).rstrip("/")
        symbols = list(self.params.get("symbols", ["_SPX"]))
        filter_enabled = bool(self.params.get("filter_enabled", True))
        max_dte_days = int(self.params.get("max_dte_days", 30))
        strike_range_pct = float(self.params.get("strike_range_pct", 0.06))
        drop_zero_activity = bool(self.params.get("drop_zero_activity", True))
        browser_ua = str(
            self.params.get(
                "browser_user_agent",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            )
        )
        referer = str(self.params.get("referer", "https://www.cboe.com/"))
        min_interval = float(self.params.get("min_interval_sec", 1.0))

        headers = {
            "User-Agent": browser_ua,
            "Referer": referer,
            "Accept": "application/json, text/plain, */*",
        }

        today_utc = ctx.timestamp.utc_dt.date()
        endpoints_called: list[str] = []
        warnings: list[str] = []
        chains: dict[str, Any] = {}
        total_kept_options = 0
        last_status: int | None = None

        for sym in symbols:
            url = f"{base_url}/{sym}.json"
            try:
                resp = client.get_json(
                    url,
                    headers=headers,
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code

                root = resp.data if isinstance(resp.data, dict) else {}
                body = root.get("data") if isinstance(root.get("data"), dict) else {}
                spot_price = safe_float(body.get("current_price")) or safe_float(body.get("close"))
                raw_options = body.get("options") if isinstance(body.get("options"), list) else []

                total_call_oi = 0
                total_put_oi = 0
                total_call_vol = 0
                total_put_vol = 0
                kept_options: list[dict[str, Any]] = []

                for opt in raw_options:
                    if not isinstance(opt, dict):
                        continue
                    code = str(opt.get("option", ""))
                    parsed = parse_occ_symbol(code)
                    oi = safe_int(opt.get("open_interest")) or 0
                    vol = safe_int(opt.get("volume")) or 0

                    exp_date: date | None = None
                    opt_type: str | None = None
                    strike: float | None = None
                    dte: int | None = None

                    if parsed is not None:
                        exp_date, opt_type, strike = parsed
                        dte = (exp_date - today_utc).days
                        if opt_type == "C":
                            total_call_oi += oi
                            total_call_vol += vol
                        elif opt_type == "P":
                            total_put_oi += oi
                            total_put_vol += vol

                    if filter_enabled and parsed is not None:
                        if dte is None or dte < 0 or dte > max_dte_days:
                            continue
                        if spot_price and spot_price > 0 and strike is not None:
                            if abs(strike - spot_price) / spot_price > strike_range_pct:
                                continue
                        if drop_zero_activity and oi == 0 and vol == 0:
                            continue

                    kept_options.append(
                        {
                            "option": code,
                            "expiration": exp_date.isoformat() if exp_date else None,
                            "dte": dte,
                            "type": opt_type,
                            "strike": strike,
                            "bid": safe_float(opt.get("bid")),
                            "ask": safe_float(opt.get("ask")),
                            "last": safe_float(opt.get("last_trade_price")),
                            "iv": safe_float(opt.get("iv")),
                            "open_interest": oi,
                            "volume": vol,
                            "delta": safe_float(opt.get("delta")),
                            "gamma": safe_float(opt.get("gamma")),
                            "theta": safe_float(opt.get("theta")),
                            "vega": safe_float(opt.get("vega")),
                            "rho": safe_float(opt.get("rho")),
                        }
                    )

                pcr_oi = round(total_put_oi / total_call_oi, 4) if total_call_oi > 0 else None
                chains[sym] = {
                    "quote_timestamp": root.get("timestamp"),
                    "symbol": root.get("symbol", sym),
                    "current_price": spot_price,
                    "iv30": safe_float(body.get("iv30")),
                    "raw_options_count": len(raw_options),
                    "kept_options_count": len(kept_options),
                    "filter_config": {
                        "enabled": filter_enabled,
                        "max_dte_days": max_dte_days,
                        "strike_range_pct": strike_range_pct,
                        "drop_zero_activity": drop_zero_activity,
                    },
                    "full_chain_stats": {
                        "total_call_oi": total_call_oi,
                        "total_put_oi": total_put_oi,
                        "put_call_oi_ratio": pcr_oi,
                        "total_call_volume": total_call_vol,
                        "total_put_volume": total_put_vol,
                    },
                    "options": kept_options,
                }
                total_kept_options += len(kept_options)
            except HttpFetchError as exc:
                if not chains and sym == symbols[-1]:
                    raise
                warnings.append(f"cboe({sym}) 失敗：{exc}")

        return SourceResult(
            endpoint=f"{base_url}/{symbols[0]}.json" if symbols else self.default_endpoint,
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_kept_options,
            warnings=warnings,
            data={"chains": chains},
        )
