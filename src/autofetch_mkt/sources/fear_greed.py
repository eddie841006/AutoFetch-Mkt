"""Alternative.me 加密市場恐懼與貪婪指數來源（免 Key，當日與近 7 日走勢）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import safe_int


class FearGreedSource(BaseSource):
    name = "fear_greed"
    default_endpoint = "https://api.alternative.me/fng/"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        url = str(self.params.get("base_url", "https://api.alternative.me/fng/"))
        limit = int(self.params.get("limit", 7))
        min_interval = float(self.params.get("min_interval_sec", 0.3))

        resp = client.get_json(
            url,
            params={"limit": limit, "format": "json"},
            min_interval_sec=min_interval,
            throttle_key=self.name,
        )

        rows = resp.data.get("data", []) if isinstance(resp.data, dict) else []
        history: list[dict[str, Any]] = [
            {
                "value": safe_int(item.get("value")),
                "classification": item.get("value_classification"),
                "timestamp": item.get("timestamp"),
            }
            for item in rows
            if isinstance(item, dict)
        ]

        latest = history[0] if history else None
        prev_day = history[1] if len(history) > 1 else None
        change_1d = (
            latest["value"] - prev_day["value"]
            if latest and prev_day and latest["value"] is not None and prev_day["value"] is not None
            else None
        )

        return SourceResult(
            endpoint=url,
            endpoints_called=[resp.url],
            http_status=resp.status_code,
            records=len(history),
            data={
                "latest": latest,
                "change_1d": change_1d,
                "history": history,
            },
        )
