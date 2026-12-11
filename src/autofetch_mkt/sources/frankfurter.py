"""Frankfurter ECB 匯率來源（使用 api.frankfurter.dev 與 base=EUR，自動交叉換算 USD/TWD）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class FrankfurterSource(BaseSource):
    name = "frankfurter"
    default_endpoint = "https://api.frankfurter.dev/v1/latest"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.frankfurter.dev/v1/latest"))
        # 依指南實測：美元基準回 404，必須固定以 EUR 為基準再自行換算
        base_currency = str(self.params.get("base_currency", "EUR")).upper()
        symbols = [str(s).upper() for s in self.params.get("symbols", ["USD", "TWD", "JPY", "CNY", "GBP"])]
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        resp = client.get_json(
            base_url,
            params={"base": base_currency, "symbols": ",".join(symbols)},
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )

        payload = resp.data if isinstance(resp.data, dict) else {}
        rates_raw = payload.get("rates") if isinstance(payload.get("rates"), dict) else {}
        rates: dict[str, float] = {
            str(k).upper(): v
            for k, raw_v in rates_raw.items()
            if (v := safe_float(raw_v)) is not None
        }

        # 以 EUR 基準推算常用交叉匯率（例如 USD_TWD = EUR_TWD / EUR_USD）
        cross_rates: dict[str, float] = {}
        eur_usd = rates.get("USD")
        eur_twd = rates.get("TWD")
        eur_jpy = rates.get("JPY")
        eur_cny = rates.get("CNY")

        if eur_usd and eur_usd > 0:
            for quote_ccy, eur_quote in rates.items():
                if quote_ccy != "USD":
                    cross_rates[f"USD_{quote_ccy}"] = round(eur_quote / eur_usd, 6)
        if eur_twd and eur_twd > 0 and eur_jpy:
            cross_rates["TWD_JPY"] = round(eur_jpy / eur_twd, 6)
            cross_rates["JPY_TWD"] = round(eur_twd / eur_jpy, 6)
        if eur_twd and eur_twd > 0 and eur_cny:
            cross_rates["CNY_TWD"] = round(eur_twd / eur_cny, 6)

        return SourceResult(
            endpoint=base_url,
            endpoints_called=[resp.url],
            http_status=resp.status_code,
            records=len(rates) + len(cross_rates),
            data={
                "date": payload.get("date"),
                "base": payload.get("base", base_currency),
                "amount": payload.get("amount", 1.0),
                "rates": rates,
                "cross_rates": cross_rates,
            },
        )
