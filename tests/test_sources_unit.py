"""使用 respx Mock 離線測試全部 14 個資料來源的解析、過濾、日期轉換與降級容錯。"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx
import pytest
import respx

from autofetch_mkt.http_client import ResilientHttpClient
from autofetch_mkt.sources import SOURCE_REGISTRY
from autofetch_mkt.sources.base import RunContext
from autofetch_mkt.sources.cboe import parse_occ_symbol
from autofetch_mkt.utils import now_dual_tz


def _make_ctx() -> RunContext:
    ts = now_dual_tz(datetime(2026, 12, 11, 0, 0, 0, tzinfo=timezone.utc))
    return RunContext(timestamp=ts, logger=logging.getLogger("test"))


def _make_client() -> ResilientHttpClient:
    return ResilientHttpClient(sleep_fn=lambda _: None)


def test_registry_has_all_32_sources() -> None:
    expected = {
        # 第 2 節 14 個來源
        "binance_spot",
        "coingecko",
        "hyperliquid",
        "okx",
        "coinboss",
        "defillama",
        "dexscreener",
        "geckoterminal",
        "twse",
        "finmind",
        "frankfurter",
        "worldbank",
        "sec_edgar",
        "cboe",
        # 第 4 節 16 個擴充來源
        "bybit",
        "kraken",
        "deribit",
        "coinpaprika",
        "mempool",
        "blockscout",
        "cftc_cot",
        "dukascopy",
        "pipatlas",
        "fear_greed",
        "farside_etf",
        "coinbase",
        "fred",
        "coinmarketcap",
        "finnhub",
        "twelvedata",
        "tiingo",
        "etherscan",
    }
    assert set(SOURCE_REGISTRY.keys()) == expected


@respx.mock
def test_binance_spot_source() -> None:
    respx.get("https://data-api.binance.vision/api/v3/ticker/24hr").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "symbol": "BTCUSDT",
                    "lastPrice": "95000.5",
                    "priceChangePercent": "2.5",
                    "highPrice": "96000",
                    "lowPrice": "92000",
                    "volume": "12345.6",
                    "quoteVolume": "1172832000",
                    "bidPrice": "95000.0",
                    "askPrice": "95001.0",
                    "count": 50000,
                }
            ],
        )
    )
    respx.get("https://data-api.binance.vision/api/v3/depth").mock(
        return_value=httpx.Response(200, json={"lastUpdateId": 1, "bids": [["95000", "1.2"]], "asks": [["95001", "0.8"]]})
    )
    respx.get("https://data-api.binance.vision/api/v3/klines").mock(
        return_value=httpx.Response(
            200,
            json=[[1700000000000, "94000", "95500", "93500", "95000", "100", 1700003599999, "9500000", 1200]],
        )
    )

    src = SOURCE_REGISTRY["binance_spot"](
        params={"symbols": ["BTCUSDT"], "depth_symbols": ["BTCUSDT"], "kline_symbols": ["BTCUSDT"], "kline_intervals": ["1h"]}
    )
    with _make_client() as client:
        res = src.fetch(client, _make_ctx())

    assert res.status == "success"
    assert res.data["tickers_24hr"][0]["last_price"] == 95000.5
    assert res.data["orderbooks"]["BTCUSDT"]["bids_count"] == 1
    assert len(res.data["klines"]["BTCUSDT"]["1h"]) == 1


@respx.mock
def test_coingecko_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COINGECKO_DEMO_API_KEY", "demo-key-123")
    route = respx.get("https://api.coingecko.com/api/v3/coins/markets").mock(
        return_value=httpx.Response(
            200,
            json=[{"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "current_price": 95000, "market_cap": 1800000000000}],
        )
    )
    respx.get("https://api.coingecko.com/api/v3/global").mock(
        return_value=httpx.Response(
            200,
            json={"data": {"total_market_cap": {"usd": 3000000000000}, "market_cap_percentage": {"btc": 58.2, "eth": 12.1}}},
        )
    )
    src = SOURCE_REGISTRY["coingecko"](params={"coin_ids": ["bitcoin"]})
    with _make_client() as client:
        res = src.fetch(client, _make_ctx())

    assert res.status == "success"
    assert res.records == 2
    assert res.data["global"]["btc_dominance_pct"] == 58.2
    assert res.data["used_demo_key"] is True
    assert route.calls[0].request.headers["x-cg-demo-api-key"] == "demo-key-123"


@respx.mock
def test_hyperliquid_fallback_to_all_mids_on_timeout() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode("utf-8")
        if "metaAndAssetCtxs" in body:
            raise httpx.ReadTimeout("timed out")
        if "allMids" in body:
            return httpx.Response(200, json={"BTC": "95100.5", "ETH": "3300.2"})
        if "l2Book" in body:
            return httpx.Response(200, json={"time": 123, "levels": [[{"px": "95100", "sz": "1"}], [{"px": "95101", "sz": "2"}]]})
        return httpx.Response(200, json=[{"t": 1, "T": 2, "o": "95000", "h": "95200", "l": "94900", "c": "95100", "v": "10", "n": 5}])

    respx.post("https://api.hyperliquid.xyz/info").mock(side_effect=_handler)
    src = SOURCE_REGISTRY["hyperliquid"](params={"coins": ["BTC"], "l2_book_coins": ["BTC"], "candle_coins": ["BTC"]})
    with _make_client() as client:
        res = src.fetch(client, _make_ctx())

    assert res.status == "partial"
    assert res.data["fallback_all_mids"]["BTC"] == 95100.5
    assert "BTC" in res.data["orderbooks"]


@respx.mock
def test_okx_source() -> None:
    respx.get("https://www.okx.com/api/v5/market/ticker").mock(
        return_value=httpx.Response(200, json={"code": "0", "data": [{"last": "95020", "vol24h": "1000"}]})
    )
    respx.get("https://www.okx.com/api/v5/public/funding-rate").mock(
        return_value=httpx.Response(200, json={"code": "0", "data": [{"fundingRate": "0.0001"}]})
    )
    respx.get("https://www.okx.com/api/v5/public/funding-rate-history").mock(
        return_value=httpx.Response(
            200,
            json={"code": "0", "data": [{"realizedRate": "0.00008"}, {"realizedRate": "0.00005"}, {"realizedRate": "0.00002"}]},
        )
    )
    respx.get("https://www.okx.com/api/v5/public/open-interest").mock(
        return_value=httpx.Response(200, json={"code": "0", "data": [{"oi": "50000", "oiUsd": "4750000000"}]})
    )
    respx.get("https://www.okx.com/api/v5/market/books").mock(
        return_value=httpx.Response(200, json={"code": "0", "data": [{"bids": [["95019", "1"]], "asks": [["95021", "1"]]}]})
    )
    respx.get("https://www.okx.com/api/v5/market/candles").mock(
        return_value=httpx.Response(200, json={"code": "0", "data": [["1700000000000", "94900", "95100", "94800", "95020", "50", "50", "4750000", "1"]]})
    )
    respx.get("https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio").mock(
        return_value=httpx.Response(200, json={"code": "0", "data": [["1700000000000", "1.85"]]})
    )
    respx.get("https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-volume").mock(
        return_value=httpx.Response(200, json={"code": "0", "data": [["1700000000000", "2000000000", "100"]] * 24})
    )

    src = SOURCE_REGISTRY["okx"](params={"inst_ids": ["BTC-USDT-SWAP"], "deep_inst_ids": ["BTC-USDT-SWAP"]})
    with _make_client() as client:
        res = src.fetch(client, _make_ctx())

    assert res.status == "success"
    inst = res.data["instruments"]["BTC-USDT-SWAP"]
    assert inst["ticker"]["last"] == 95020.0
    assert inst["funding"]["funding_rate"] == 0.0001
    assert len(inst["candles"]) == 1


@respx.mock
def test_coinboss_defillama_dexscreener_geckoterminal() -> None:
    respx.get("https://www.coinboss.com/api/sd/oi").mock(
        return_value=httpx.Response(200, json={"total_oi": 32000000000, "exchanges": 22})
    )
    respx.get("https://www.coinboss.com/api/sd/funding").mock(
        return_value=httpx.Response(200, json={"avg_8h": 0.0001, "oi_weighted_8h": 0.00008})
    )
    respx.get("https://www.coinboss.com/api/sd/liquidations").mock(
        return_value=httpx.Response(200, json={"windows": {"24h": {"long_usd": 100000000, "short_usd": 50000000, "total_usd": 150000000}}})
    )
    respx.get("https://api.llama.fi/v2/chains").mock(
        return_value=httpx.Response(200, json=[{"name": "Ethereum", "tokenSymbol": "ETH", "tvl": 50000000000}])
    )
    respx.get("https://api.llama.fi/v2/historicalChainTvl/Ethereum").mock(
        return_value=httpx.Response(
            200,
            json=[{"date": 1700000000 + i * 86400, "tvl": 48000000000 + i * 250000000} for i in range(9)],
        )
    )
    respx.get("https://stablecoins.llama.fi/stablecoins").mock(
        return_value=httpx.Response(200, json={"peggedAssets": [{"name": "Tether", "symbol": "USDT", "price": 1.0, "circulating": {"peggedUSD": 120000000000}}]})
    )
    respx.get("https://api.llama.fi/overview/fees").mock(
        return_value=httpx.Response(200, json={"total24h": 50000000, "protocols": [{"name": "Tether", "category": "Stablecoin", "total24h": 15000000, "change_1d": 2.5}]})
    )
    respx.get("https://api.llama.fi/tvl/aave").mock(return_value=httpx.Response(200, json=18500000000))
    respx.get("https://api.dexscreener.com/latest/dex/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "pairs": [
                    {"chainId": "solana", "dexId": "raydium", "pairAddress": "0x1", "baseToken": {"symbol": "SOL"}, "quoteToken": {"symbol": "USDC"}, "priceUsd": "180.5", "volume": {"h24": 5000000}, "liquidity": {"usd": 2000000}},
                    {"chainId": "solana", "dexId": "raydium", "pairAddress": "0x2", "baseToken": {"symbol": "TINY"}, "quoteToken": {"symbol": "USDC"}, "priceUsd": "0.01", "volume": {"h24": 100}, "liquidity": {"usd": 500}},
                ]
            },
        )
    )
    respx.get("https://api.geckoterminal.com/api/v2/networks/solana/trending_pools").mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"id": "solana_pool1", "attributes": {"address": "pool1", "name": "SOL / USDC", "base_token_price_usd": "180.5", "reserve_in_usd": "1000000", "volume_usd": {"h24": "500000"}, "price_change_percentage": {"h1": "0.5", "h24": "2.1"}}}]},
        )
    )
    respx.get("https://api.geckoterminal.com/api/v2/networks/solana/pools/pool1/ohlcv/hour").mock(
        return_value=httpx.Response(200, json={"data": {"attributes": {"ohlcv_list": [[1700000000, 179.0, 181.0, 178.5, 180.5, 250000.0]]}}})
    )

    ctx = _make_ctx()
    with _make_client() as client:
        cb_res = SOURCE_REGISTRY["coinboss"](params={"coins": ["BTC"]}).fetch(client, ctx)
        assert cb_res.records == 3

        dl_res = SOURCE_REGISTRY["defillama"](params={"protocols": ["aave"]}).fetch(client, ctx)
        assert dl_res.data["top_chains"][0]["name"] == "Ethereum"
        assert dl_res.data["protocol_tvls"]["aave"] == 18500000000.0

        ds_res = SOURCE_REGISTRY["dexscreener"](params={"queries": ["SOL"], "min_liquidity_usd": 100000}).fetch(client, ctx)
        assert ds_res.records == 1  # 低流動性幣對已被過濾

        gt_res = SOURCE_REGISTRY["geckoterminal"](params={"networks": ["solana"], "ohlcv_pools_per_network": 1}).fetch(client, ctx)
        assert len(gt_res.data["trending_pools"]["solana"]) == 1
        assert len(gt_res.data["pool_ohlcv"]["solana:pool1"]) == 1


@respx.mock
def test_twse_and_finmind() -> None:
    respx.get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"Date": "1151210", "Code": "2330", "Name": "台積電", "TradeVolume": "30000000", "OpeningPrice": "1050", "HighestPrice": "1065", "LowestPrice": "1045", "ClosingPrice": "1060", "Change": "10", "Transaction": "45000"},
                {"Date": "1151210", "Code": "9999", "Name": "其他股", "ClosingPrice": "10"},
            ],
        )
    )
    respx.get("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL").mock(
        return_value=httpx.Response(
            200,
            json=[{"Date": "1151210", "Code": "2330", "PEratio": "25.4", "DividendYield": "1.6", "PBratio": "6.8"}],
        )
    )
    respx.get("https://api.finmindtrade.com/api/v4/data").mock(
        return_value=httpx.Response(200, json={"status": 200, "msg": "success", "data": [{"date": "2026-12-10", "stock_id": "2330", "close": 1060}]})
    )

    ctx = _make_ctx()
    with _make_client() as client:
        twse_res = SOURCE_REGISTRY["twse"](params={"watchlist": ["2330"]}).fetch(client, ctx)
        assert twse_res.records == 1
        assert twse_res.data["market_date"] == "2026-12-10"
        assert twse_res.data["total_market_stocks"] == 2
        assert twse_res.data["stocks"][0]["pe_ratio"] == 25.4

        fm_res = SOURCE_REGISTRY["finmind"](params={"watchlist": ["2330"], "datasets": ["TaiwanStockPrice"]}).fetch(client, ctx)
        assert fm_res.records == 1


@respx.mock
def test_frankfurter_worldbank_sec_cboe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEC_EDGAR_USER_AGENT", "AutoFetchMkt/1.0 (eddie@test.tw)")

    respx.get("https://api.frankfurter.dev/v1/latest").mock(
        return_value=httpx.Response(200, json={"amount": 1.0, "base": "EUR", "date": "2026-12-10", "rates": {"USD": 1.05, "TWD": 34.125, "JPY": 162.75}})
    )
    respx.get("https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.CD").mock(
        return_value=httpx.Response(200, json=[{"page": 1}, [{"indicator": {"value": "GDP"}, "date": "2025", "value": 29000000000000}]])
    )
    sec_route = respx.get("https://www.sec.gov/files/company_tickers.json").mock(
        return_value=httpx.Response(200, json={"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}})
    )
    respx.get("https://data.sec.gov/submissions/CIK0000320193.json").mock(
        return_value=httpx.Response(200, json={"filings": {"recent": {"form": ["10-K"], "filingDate": ["2026-11-01"], "reportDate": ["2026-09-30"], "accessionNumber": ["0001"], "primaryDocument": ["aapl.htm"]}}})
    )
    cboe_route = respx.get("https://cdn.cboe.com/api/global/delayed_quotes/options/_SPX.json").mock(
        return_value=httpx.Response(
            200,
            json={
                "timestamp": "2026-12-10 21:00:00",
                "symbol": "^SPX",
                "data": {
                    "current_price": 6000.0,
                    "iv30": 14.5,
                    "options": [
                        # 近月價平（應保留）
                        {"option": "SPX261218C06000000", "bid": 50, "ask": 51, "iv": 0.14, "open_interest": 1000, "volume": 200, "delta": 0.5},
                        # 遠月深度價外（應被篩選掉，但仍計入全鏈 Put OI 統計）
                        {"option": "SPX270618P04000000", "bid": 2, "ask": 3, "iv": 0.25, "open_interest": 3000, "volume": 50, "delta": -0.05},
                    ],
                },
            },
        )
    )

    assert parse_occ_symbol("SPX261218C06000000") is not None

    ctx = _make_ctx()
    with _make_client() as client:
        fx_res = SOURCE_REGISTRY["frankfurter"](params={"symbols": ["USD", "TWD", "JPY"]}).fetch(client, ctx)
        assert fx_res.data["cross_rates"]["USD_TWD"] == pytest.approx(32.5, rel=1e-4)

        wb_res = SOURCE_REGISTRY["worldbank"](params={"countries": ["USA"], "indicators": ["NY.GDP.MKTP.CD"]}).fetch(client, ctx)
        assert wb_res.data["series"]["USA"]["NY.GDP.MKTP.CD"]["latest_valid"]["year"] == "2025"

        sec_res = SOURCE_REGISTRY["sec_edgar"](params={"watchlist": ["AAPL"]}).fetch(client, ctx)
        assert sec_res.status == "success"
        assert sec_res.data["companies"][0]["cik"] == "0000320193"
        assert sec_route.calls[0].request.headers["user-agent"] == "AutoFetchMkt/1.0 (eddie@test.tw)"

        cboe_res = SOURCE_REGISTRY["cboe"](params={"symbols": ["_SPX"], "filter_enabled": True, "max_dte_days": 45, "strike_range_pct": 0.10}).fetch(client, ctx)
        spx = cboe_res.data["chains"]["_SPX"]
        assert spx["raw_options_count"] == 2
        assert spx["kept_options_count"] == 1
        assert spx["full_chain_stats"]["total_call_oi"] == 1000
        assert spx["full_chain_stats"]["total_put_oi"] == 3000
        assert cboe_route.calls[0].request.headers["referer"] == "https://www.cboe.com/"
