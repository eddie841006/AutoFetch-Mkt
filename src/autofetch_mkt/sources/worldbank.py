"""World Bank 總經年頻指標來源（GDP、CPI 通膨、失業率等）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_float


class WorldBankSource(BaseSource):
    name = "worldbank"
    default_endpoint = "https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.CD"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.worldbank.org/v2")).rstrip("/")
        countries = [str(c).upper() for c in self.params.get("countries", ["USA"])]
        indicators = [str(i) for i in self.params.get("indicators", ["NY.GDP.MKTP.CD"])]
        per_page = int(self.params.get("per_page", 5))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        series: dict[str, dict[str, Any]] = {}
        total_observations = 0
        last_status: int | None = None

        for country in countries:
            series[country] = {}
            for indicator in indicators:
                url = f"{base_url}/country/{country}/indicator/{indicator}"
                try:
                    resp = client.get_json(
                        url,
                        params={"format": "json", "per_page": per_page},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(resp.url)
                    last_status = resp.status_code

                    rows = (
                        resp.data[1]
                        if isinstance(resp.data, list) and len(resp.data) >= 2 and isinstance(resp.data[1], list)
                        else []
                    )
                    cleaned: list[dict[str, Any]] = []
                    indicator_name: str | None = None
                    for item in rows:
                        if not isinstance(item, dict):
                            continue
                        if indicator_name is None and isinstance(item.get("indicator"), dict):
                            indicator_name = item["indicator"].get("value")
                        cleaned.append(
                            {
                                "year": item.get("date"),
                                "value": safe_float(item.get("value")),
                            }
                        )
                    latest_valid = next((obs for obs in cleaned if obs["value"] is not None), None)
                    series[country][indicator] = {
                        "indicator_name": indicator_name,
                        "latest_valid": latest_valid,
                        "observations": cleaned,
                    }
                    total_observations += len(cleaned)
                except HttpFetchError as exc:
                    warnings.append(f"{country}/{indicator} 失敗：{exc}")

        if not endpoints_called:
            raise HttpFetchError("World Bank 所有指標查詢均失敗", status_code=last_status, url=self.default_endpoint)

        return SourceResult(
            endpoint=f"{base_url}/country/{{country}}/indicator/{{indicator}}",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_observations,
            warnings=warnings,
            data={"series": series},
        )
