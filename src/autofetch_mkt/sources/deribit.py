"""Deribit 公開 API 來源（唯一免 Key 加密選擇權來源：指數價、全鏈 OI 統計與活躍合約精簡）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class DeribitSource(BaseSource):
    name = "deribit"
    default_endpoint = "https://www.deribit.com/api/v2/public/get_book_summary_by_currency"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://www.deribit.com/api/v2/public")).rstrip("/")
        currencies = [str(c).upper() for c in self.params.get("currencies", ["BTC", "ETH"])]
        top_active_options = int(self.params.get("top_active_options", 50))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        by_currency: dict[str, Any] = {}
        total_records = 0
        last_status: int | None = None

        for ccy in currencies:
            index_price: float | None = None
            try:
                idx_resp = client.get_json(
                    f"{base_url}/get_index_price",
                    params={"index_name": f"{ccy.lower()}_usd"},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(idx_resp.url)
                index_price = safe_float(((idx_resp.data or {}).get("result") or {}).get("index_price"))
            except HttpFetchError as exc:
                warnings.append(f"index_price({ccy}) 失敗：{exc}")

            opt_resp = client.get_json(
                f"{base_url}/get_book_summary_by_currency",
                params={"currency": ccy, "kind": "option"},
                min_interval_sec=min_interval,
                throttle_key=self.name,
            )
            endpoints_called.append(opt_resp.url)
            last_status = opt_resp.status_code
            raw_list = opt_resp.data.get("result", []) if isinstance(opt_resp.data, dict) else []

            total_call_oi = 0.0
            total_put_oi = 0.0
            total_vol_24h = 0.0
            parsed_options: list[dict[str, Any]] = []

            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                inst = str(item.get("instrument_name", ""))
                oi = safe_float(item.get("open_interest")) or 0.0
                vol = safe_float(item.get("volume")) or 0.0
                total_vol_24h += vol
                if inst.endswith("-C"):
                    total_call_oi += oi
                elif inst.endswith("-P"):
                    total_put_oi += oi

                if oi > 0 or vol > 0:
                    parsed_options.append(
                        {
                            "instrument_name": inst,
                            "underlying_price": safe_float(item.get("underlying_price")),
                            "mark_price": safe_float(item.get("mark_price")),
                            "bid_price": safe_float(item.get("bid_price")),
                            "ask_price": safe_float(item.get("ask_price")),
                            "mark_iv": safe_float(item.get("mark_iv")),
                            "open_interest": oi,
                            "volume_24h": vol,
                            "volume_usd_24h": safe_float(item.get("volume_usd")),
                        }
                    )

            parsed_options.sort(key=lambda x: x["open_interest"], reverse=True)
            kept = parsed_options[:top_active_options]
            pcr = round(total_put_oi / total_call_oi, 4) if total_call_oi > 0 else None

            by_currency[ccy] = {
                "index_price_usd": index_price,
                "raw_options_count": len(raw_list),
                "kept_options_count": len(kept),
                "stats": {
                    "total_call_oi": round(total_call_oi, 4),
                    "total_put_oi": round(total_put_oi, 4),
                    "put_call_oi_ratio": pcr,
                    "total_volume_24h": round(total_vol_24h, 4),
                },
                "top_options_by_oi": kept,
            }
            total_records += len(kept)

        return SourceResult(
            endpoint=f"{base_url}/get_book_summary_by_currency",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_records,
            warnings=warnings,
            data={"currencies": by_currency},
        )
