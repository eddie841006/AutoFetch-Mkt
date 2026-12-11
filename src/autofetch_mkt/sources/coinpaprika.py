"""CoinPaprika 免 Key 加密市場行情來源（20,000 次/月）。"""

from __future__ import annotations

from typing import Any

from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult


class CoinPaprikaSource(BaseSource):
    name = "coinpaprika"
    default_endpoint = "https://api.coinpaprika.com/v1/tickers"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        base_url = str(self.params.get("base_url", "https://api.coinpaprika.com/v1")).rstrip("/")
        coin_ids = list(
            self.params.get(
                "coin_ids",
                ["btc-bitcoin", "eth-ethereum", "sol-solana", "bnb-binance-coin", "xrp-xrp"],
            )
        )
        min_interval = float(self.params.get("min_interval_sec", 0.4))

        endpoints_called: list[str] = []
        warnings: list[str] = []
        tickers: list[dict[str, Any]] = []
        last_status: int | None = None

        for cid in coin_ids:
            try:
                resp = client.get_json(
                    f"{base_url}/tickers/{cid}",
                    min_interval_sec=min_interval,
                    throttle_key=self.name,
                )
                endpoints_called.append(resp.url)
                last_status = resp.status_code
                d = resp.data if isinstance(resp.data, dict) else {}
                usd = (d.get("quotes") or {}).get("USD") or {}
                tickers.append(
                    {
                        "id": d.get("id"),
                        "symbol": d.get("symbol"),
                        "name": d.get("name"),
                        "rank": d.get("rank"),
                        "price_usd": usd.get("price"),
                        "volume_24h_usd": usd.get("volume_24h"),
                        "market_cap_usd": usd.get("market_cap"),
                        "percent_change_1h": usd.get("percent_change_1h"),
                        "percent_change_24h": usd.get("percent_change_24h"),
                        "percent_change_7d": usd.get("percent_change_7d"),
                        "ath_price": usd.get("ath_price"),
                        "percent_from_ath": usd.get("percent_from_price_ath"),
                        "last_updated": d.get("last_updated"),
                    }
                )
            except HttpFetchError as exc:
                if not tickers and cid == coin_ids[-1]:
                    raise
                warnings.append(f"ticker({cid}) 失敗：{exc}")

        return SourceResult(
            endpoint=f"{base_url}/tickers/{{coin_id}}",
            endpoints_called=endpoints_called,
            http_status=last_status or 200,
            status="partial" if warnings else "success",
            records=len(tickers),
            warnings=warnings,
            data={"tickers": tickers},
        )
