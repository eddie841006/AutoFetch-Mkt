"""CoinBoss 跨交易所衍生品彙總來源（OI、OI 加權 8h 資金費率、全網多空爆倉）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class CoinBossSource(BaseSource):
    name = "coinboss"
    default_endpoint = "https://www.coinboss.com/api/sd/oi"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://www.coinboss.com")).rstrip("/")
        coins = [str(c).upper() for c in self.params.get("coins", ["BTC", "ETH", "SOL", "ADA", "DOGE"])]
        include_funding = bool(self.params.get("include_funding", True))
        include_liquidations = bool(self.params.get("include_liquidations", True))
        min_interval = float(self.params.get("min_interval_sec", 0.4))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        oi_by_coin: dict[str, Any] = {}
        funding_by_coin: dict[str, Any] = {}
        liquidations_by_coin: dict[str, Any] = {}
        last_status: int | None = None

        for coin in coins:
            try:
                resp = client.get_json(
                    f"{base_url}/api/sd/oi",
                    params={"coin": coin},
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                oi_by_coin[coin] = resp.data
            except HttpFetchError as exc:
                warnings.append(f"oi({coin}) 失敗：{exc}")

            if include_funding:
                try:
                    f_resp = client.get_json(
                        f"{base_url}/api/sd/funding",
                        params={"coin": coin},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(f_resp.url)
                    last_status = f_resp.status_code
                    funding_by_coin[coin] = f_resp.data
                except HttpFetchError as exc:
                    warnings.append(f"funding({coin}) 失敗：{exc}")

            if include_liquidations:
                try:
                    l_resp = client.get_json(
                        f"{base_url}/api/sd/liquidations",
                        params={"coin": coin},
                        min_interval_sec=min_interval,
                        throttle_key=self.name,
                    )
                    endpoints_called.append(l_resp.url)
                    last_status = l_resp.status_code
                    liquidations_by_coin[coin] = l_resp.data
                except HttpFetchError as exc:
                    warnings.append(f"liquidations({coin}) 失敗：{exc}")

        total_items = len(oi_by_coin) + len(funding_by_coin) + len(liquidations_by_coin)
        if total_items == 0:
            raise HttpFetchError(
                "所有 CoinBoss 衍生品查詢均失敗",
                status_code=last_status,
                url=self.default_endpoint,
            )

        return SourceResult(
            endpoint=f"{base_url}/api/sd/oi",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=total_items,
            warnings=warnings,
            data={
                "open_interest": oi_by_coin,
                "funding": funding_by_coin,
                "liquidations": liquidations_by_coin,
            },
        )
