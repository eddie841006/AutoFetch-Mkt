"""第 4 節擴充來源（10 個免 Key + 6 個需免費 Key）離線單元測試。"""

from __future__ import annotations

import logging
import lzma
import struct
from datetime import datetime, timezone

import httpx
import pytest
import respx

from autofetch_mkt.http_client import ResilientHttpClient
from autofetch_mkt.sources import SOURCE_REGISTRY
from autofetch_mkt.sources.base import RunContext
from autofetch_mkt.sources.dukascopy import decode_dukascopy_bi5
from autofetch_mkt.sources.farside_etf import parse_farside_etf_html
from autofetch_mkt.utils import now_dual_tz


def _make_ctx() -> RunContext:
    ts = now_dual_tz(datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc))
    return RunContext(timestamp=ts, logger=logging.getLogger("test.sec4"))


def _make_client() -> ResilientHttpClient:
    return ResilientHttpClient(sleep_fn=lambda _: None)


@respx.mock
def test_bybit_kraken_deribit_coinpaprika_coinbase() -> None:
    respx.get("https://api.bybit.com/v5/market/tickers").mock(
        return_value=httpx.Response(200, json={"result": {"list": [{"symbol": "BTCUSDT", "lastPrice": "95000", "fundingRate": "0.0001", "openInterest": "1000"}]}})
    )
    respx.get("https://api.bybit.com/v5/market/kline").mock(
        return_value=httpx.Response(200, json={"result": {"list": [["1700000000000", "94000", "95500", "93500", "95000", "10", "950000"]]}})
    )
    respx.get("https://api.bybit.com/v5/market/open-interest").mock(
        return_value=httpx.Response(200, json={"result": {"list": [{"openInterest": "75000"}, {"openInterest": "70000"}]}})
    )
    respx.get("https://api.kraken.com/0/public/Ticker").mock(
        return_value=httpx.Response(200, json={"error": [], "result": {"XXBTZUSD": {"a": ["95001"], "b": ["94999"], "c": ["95000"], "v": ["10", "100"], "p": ["95000", "95000"], "t": [10, 100], "l": ["94000", "93000"], "h": ["95500", "96000"], "o": "94500"}}})
    )
    respx.get("https://api.kraken.com/0/public/OHLC").mock(
        return_value=httpx.Response(200, json={"error": [], "result": {"XXBTZUSD": [[1700000000, "94000", "95500", "93500", "95000", "94800", "12.5", 200]], "last": 1700000000}})
    )
    respx.get("https://www.deribit.com/api/v2/public/get_index_price").mock(
        return_value=httpx.Response(200, json={"result": {"index_price": 95000.0}})
    )
    respx.get("https://www.deribit.com/api/v2/public/get_book_summary_by_currency").mock(
        return_value=httpx.Response(
            200,
            json={
                "result": [
                    {"instrument_name": "BTC-18DEC26-100000-C", "open_interest": 120.5, "volume": 10.0, "mark_iv": 55.2},
                    {"instrument_name": "BTC-18DEC26-90000-P", "open_interest": 241.0, "volume": 5.0, "mark_iv": 58.0},
                ]
            },
        )
    )
    respx.get("https://api.coinpaprika.com/v1/tickers/btc-bitcoin").mock(
        return_value=httpx.Response(200, json={"id": "btc-bitcoin", "symbol": "BTC", "name": "Bitcoin", "rank": 1, "quotes": {"USD": {"price": 95000.0}}})
    )
    respx.get("https://api.exchange.coinbase.com/products/BTC-USD/ticker").mock(
        return_value=httpx.Response(200, json={"price": "95010.0", "bid": "95009", "ask": "95011", "volume": "500"})
    )
    respx.get("https://api.exchange.coinbase.com/products/BTC-USD/candles").mock(
        return_value=httpx.Response(200, json=[[1700000000, 94000, 95500, 94500, 95010, 50.0]])
    )

    ctx = _make_ctx()
    with _make_client() as client:
        assert SOURCE_REGISTRY["bybit"](params={"symbols": ["BTCUSDT"], "kline_symbols": ["BTCUSDT"]}).fetch(client, ctx).records == 2
        assert SOURCE_REGISTRY["kraken"](params={"pairs": ["XBTUSD"], "ohlc_pairs": ["XBTUSD"]}).fetch(client, ctx).records == 2

        db_res = SOURCE_REGISTRY["deribit"](params={"currencies": ["BTC"]}).fetch(client, ctx)
        assert db_res.data["currencies"]["BTC"]["stats"]["put_call_oi_ratio"] == 2.0

        assert SOURCE_REGISTRY["coinpaprika"](params={"coin_ids": ["btc-bitcoin"]}).fetch(client, ctx).records == 1
        assert SOURCE_REGISTRY["coinbase"](params={"products": ["BTC-USD"]}).fetch(client, ctx).records == 2


@respx.mock
def test_mempool_blockscout_cftc_dukascopy_pipatlas() -> None:
    respx.get("https://mempool.space/api/v1/fees/recommended").mock(
        return_value=httpx.Response(200, json={"fastestFee": 5, "halfHourFee": 3})
    )
    respx.get("https://mempool.space/api/blocks/tip/height").mock(return_value=httpx.Response(200, text="979636"))
    respx.get("https://mempool.space/api/mempool").mock(return_value=httpx.Response(200, json={"count": 1000, "vsize": 500000, "total_fee": 100000}))
    respx.get("https://mempool.space/api/v1/difficulty-adjustment").mock(return_value=httpx.Response(200, json={"progressPercent": 50.5}))
    respx.get("https://eth.blockscout.com/api/v2/stats").mock(
        return_value=httpx.Response(200, json={"coin_price": "3200.5", "total_blocks": "20000000", "transactions_today": "1200000"})
    )
    respx.get("https://publicreporting.cftc.gov/resource/6dca-aqww.json").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.",
                    "report_date_as_yyyy_mm_dd": "2026-12-08T00:00:00.000",
                    "open_interest_all": "500000",
                    "noncomm_positions_long_all": "300000",
                    "noncomm_positions_short_all": "100000",
                }
            ],
        )
    )

    # 建立測試用 Dukascopy .bi5 二進位 tick 檔（2 筆 tick）
    raw_ticks = struct.pack(">IIIff", 100, 108520, 108500, 1.5, 2.0) + struct.pack(">IIIff", 200, 108560, 108540, 2.5, 3.0)
    bi5_payload = lzma.compress(raw_ticks)
    assert decode_dukascopy_bi5(bi5_payload, symbol="EURUSD")["tick_count"] == 2
    respx.get("https://datafeed.dukascopy.com/datafeed/EURUSD/2026/11/11/10h_ticks.bi5").mock(
        return_value=httpx.Response(200, content=bi5_payload)
    )

    respx.get("https://pipatlas.com/api/calendar").mock(
        return_value=httpx.Response(
            200,
            json={
                "source": "ForexFactory",
                "updated": "2026-12-11T00:00:00Z",
                "events": [
                    {"name": "US CPI", "impact": "High", "currency": "USD"},
                    {"name": "Minor Speech", "impact": "Low", "currency": "USD"},
                ],
            },
        )
    )

    ctx = _make_ctx()
    with _make_client() as client:
        mp_res = SOURCE_REGISTRY["mempool"]().fetch(client, ctx)
        assert mp_res.data["tip_height"] == 979636

        bs_res = SOURCE_REGISTRY["blockscout"](params={"chains": {"ethereum": "https://eth.blockscout.com/api/v2/stats"}}).fetch(client, ctx)
        assert bs_res.data["chains"]["ethereum"]["coin_price_usd"] == 3200.5

        cot_res = SOURCE_REGISTRY["cftc_cot"](params={"market_keywords": ["GOLD"]}).fetch(client, ctx)
        assert cot_res.data["reports"]["GOLD"][0]["noncomm_net"] == 200000

        dk_res = SOURCE_REGISTRY["dukascopy"](params={"symbols": ["EURUSD"], "max_lookback_hours": 2}).fetch(client, ctx)
        assert dk_res.data["hourly_tick_summaries"]["EURUSD"]["tick_count"] == 2

        pa_res = SOURCE_REGISTRY["pipatlas"](params={"impacts": ["high"]}).fetch(client, ctx)
        assert pa_res.records == 1


@respx.mock
def test_optional_key_sources_require_env_and_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = _make_ctx()
    # 未設定環境變數時應拋出明確 ValueError
    for src_name, env_var in [
        ("fred", "FRED_API_KEY"),
        ("coinmarketcap", "CMC_API_KEY"),
        ("finnhub", "FINNHUB_API_KEY"),
        ("twelvedata", "TWELVEDATA_API_KEY"),
        ("tiingo", "TIINGO_API_KEY"),
        ("etherscan", "ETHERSCAN_API_KEY"),
    ]:
        monkeypatch.delenv(env_var, raising=False)
        with _make_client() as client:
            with pytest.raises(ValueError, match=env_var):
                SOURCE_REGISTRY[src_name]().fetch(client, ctx)

    # 設定環境變數後正常解析
    monkeypatch.setenv("FRED_API_KEY", "k1")
    monkeypatch.setenv("CMC_API_KEY", "k2")
    monkeypatch.setenv("FINNHUB_API_KEY", "k3")
    monkeypatch.setenv("TWELVEDATA_API_KEY", "k4")
    monkeypatch.setenv("TIINGO_API_KEY", "k5")
    monkeypatch.setenv("ETHERSCAN_API_KEY", "k6")

    respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
        return_value=httpx.Response(200, json={"observations": [{"date": "2026-11-01", "value": "4.50"}]})
    )
    respx.get("https://pro-api.coinmarketcap.com/v1/cryptocurrency/quotes/latest").mock(
        return_value=httpx.Response(200, json={"data": {"BTC": {"name": "Bitcoin", "cmc_rank": 1, "quote": {"USD": {"price": 95000}}}}})
    )
    respx.get("https://finnhub.io/api/v1/quote").mock(
        return_value=httpx.Response(200, json={"c": 230.5, "d": 2.1, "dp": 0.92, "h": 232, "l": 228, "o": 229, "pc": 228.4, "t": 1700000000})
    )
    respx.get("https://api.twelvedata.com/time_series").mock(
        return_value=httpx.Response(200, json={"status": "ok", "values": [{"datetime": "2026-12-10", "open": "600", "high": "605", "low": "598", "close": "604", "volume": "1000000"}]})
    )
    respx.get("https://api.tiingo.com/tiingo/daily/AAPL/prices").mock(
        return_value=httpx.Response(200, json=[{"date": "2026-12-10T00:00:00Z", "open": 229, "high": 232, "low": 228, "close": 230.5, "volume": 5000000, "adjClose": 230.5}])
    )
    respx.get("https://api.etherscan.io/v2/api").mock(
        return_value=httpx.Response(200, json={"status": "1", "result": {"ethusd": "3200.0", "SafeGasPrice": "12"}})
    )

    with _make_client() as client:
        assert SOURCE_REGISTRY["fred"](params={"series_ids": ["FEDFUNDS"]}).fetch(client, ctx).records == 1
        assert SOURCE_REGISTRY["coinmarketcap"](params={"symbols": ["BTC"]}).fetch(client, ctx).records == 1
        assert SOURCE_REGISTRY["finnhub"](params={"symbols": ["AAPL"]}).fetch(client, ctx).records == 1
        assert SOURCE_REGISTRY["twelvedata"](params={"symbols": ["SPY"]}).fetch(client, ctx).records == 1
        assert SOURCE_REGISTRY["tiingo"](params={"symbols": ["AAPL"]}).fetch(client, ctx).records == 1
        assert SOURCE_REGISTRY["etherscan"]().fetch(client, ctx).records == 2


def test_farside_etf_html_parser() -> None:
    sample_html = """
    <html><body><table>
      <tr><th></th><th></th><th></th><th></th><th></th><th></th><th>Total</th></tr>
      <tr><th></th><th>IBIT</th><th>FBTC</th><th>BITB</th><th>ARKB</th><th>GBTC</th><th></th></tr>
      <tr><td>09 Dec 2026</td><td>60.9</td><td>130.1</td><td>(6.2)</td><td>0.0</td><td>0.0</td><td>184.8</td></tr>
      <tr><td>10 Dec 2026</td><td>-</td><td>(41.2)</td><td>(8.7)</td><td>0.0</td><td>(31.3)</td><td>(81.2)</td></tr>
      <tr><td>Total</td><td>60,025</td><td>10,435</td><td>1,834</td><td>836</td><td>(28,376)</td><td>44,754</td></tr>
    </table></body></html>
    """
    parsed = parse_farside_etf_html(sample_html, recent_days=5)
    assert parsed["latest"]["date"] == "2026-12-10"
    assert parsed["latest"]["total_net_flow_m"] == -81.2
    assert parsed["latest"]["by_issuer_m"]["FBTC"] == -41.2
    assert parsed["latest"]["pending_issuers"] == ["IBIT"]
    assert parsed["cumulative_total_m"] == 44754.0
