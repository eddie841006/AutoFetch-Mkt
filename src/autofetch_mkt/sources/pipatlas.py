"""PipAtlas 經濟日曆來源（免 Key，僅供總經參考，勿直連自動交易訊號）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class PipAtlasSource(BaseSource):
    name = "pipatlas"
    default_endpoint = "https://pipatlas.com/api/calendar"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        url = str(self.params.get("base_url", "https://pipatlas.com/api/calendar"))
        impact_filter = {
            str(x).lower() for x in self.params.get("impacts", ["high", "medium"])
        }
        currencies_filter = {
            str(c).upper() for c in self.params.get("currencies", [])
        }
        min_interval = float(self.params.get("min_interval_sec", 0.5))

        resp = client.get_json(url, min_interval_sec=min_interval, throttle_key=self.name)
        payload = resp.data if isinstance(resp.data, dict) else {}
        raw_events = payload.get("events", []) if isinstance(payload.get("events"), list) else []

        kept_events: list[dict[str, Any]] = []
        for ev in raw_events:
            if not isinstance(ev, dict):
                continue
            impact = str(ev.get("impact", "")).lower()
            ccy = str(ev.get("currency", ev.get("country", ""))).upper()
            if impact_filter and impact and impact not in impact_filter:
                continue
            if currencies_filter and ccy and ccy not in currencies_filter:
                continue
            kept_events.append(ev)

        return SourceResult(
            endpoint=url,
            endpoints_called=[resp.url],
            http_status=resp.status_code,
            records=len(kept_events),
            data={
                "note": "僅供總經日程參考，請勿直接串接自動交易訊號",
                "feed_source": payload.get("source"),
                "updated": payload.get("updated"),
                "total_raw_events": len(raw_events),
                "kept_events_count": len(kept_events),
                "events": kept_events,
            },
        )
