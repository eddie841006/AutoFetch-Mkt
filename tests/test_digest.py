"""測試雙層資料架構（LLM Daily Digest 建構、跨日 24h 變動率計算與精簡 Markdown 輸出）。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from autofetch_mkt.digest import build_llm_daily_digests
from autofetch_mkt.models import SourceOutput
from autofetch_mkt.utils import now_dual_tz


def _mk_out(source: str, data: dict) -> SourceOutput:
    return SourceOutput(
        run_at_utc="2026-12-11T00:00:00Z",
        run_at_taipei="2026-12-11T08:00:00+08:00",
        source=source,
        endpoint=f"https://example.test/{source}",
        status="success",
        http_status=200,
        duration_sec=0.5,
        records=1,
        data=data,
    )


def test_build_llm_daily_digests_with_24h_delta_and_markdown(tmp_path: Path) -> None:
    llm_dir = tmp_path / "llm_daily"
    # 建立前一日基準快照，測試跨日 24h OI / 穩定幣 / TVL 變化計算
    prev_dir = llm_dir / "2026-12-10"
    prev_dir.mkdir(parents=True)
    prev_crypto = {
        "module_a_market_derivatives": {
            "coins": {"BTC": {"open_interest_usd": 30_000_000_000.0}}
        },
        "module_b_institutional_liquidity": {
            "stablecoins": {"total_mcap_usd": 200_000_000_000.0}
        },
        "module_c_onchain_defi": {
            "focus_chains_tvl": [{"name": "Ethereum", "tvl_usd": 50_000_000_000.0}]
        },
    }
    (prev_dir / "crypto_onchain_daily.json").write_text(json.dumps(prev_crypto), encoding="utf-8")

    outputs = {
        "binance_spot": _mk_out(
            "binance_spot",
            {
                "tickers_24hr": [
                    {"symbol": "BTCUSDT", "last_price": 47000.0, "price_change_pct": 2.5, "quote_volume": 1_500_000_000.0},
                    {"symbol": "ADAUSDT", "last_price": 0.65, "price_change_pct": -1.2, "quote_volume": 120_000_000.0},
                ]
            },
        ),
        "coinboss": _mk_out(
            "coinboss",
            {
                "open_interest": {"BTC": {"total_usd": 33_000_000_000.0, "n_exchanges": 22}},
                "funding": {"BTC": {"oi_weighted_8h": 0.0001, "avg_8h": 0.00012}},
                "liquidations": {"BTC": {"windows": {"24h": {"long_usd": 80_000_000.0, "short_usd": 20_000_000.0, "total_usd": 100_000_000.0, "long_pct": 80.0}}}},
            },
        ),
        "okx": _mk_out(
            "okx",
            {"instruments": {"BTC-USDT-SWAP": {"funding": {"funding_rate": 0.0001}, "long_short_account_ratio": {"latest": 1.95, "ratio_24h_ago": 1.80}}}},
        ),
        "fear_greed": _mk_out(
            "fear_greed",
            {"latest": {"value": 15, "classification": "Extreme Fear"}, "change_1d": -5, "history": []},
        ),
        "coingecko": _mk_out(
            "coingecko",
            {"global": {"total_market_cap_usd": 2_500_000_000_000.0, "market_cap_change_pct_24h_usd": 1.4, "btc_dominance_pct": 57.5, "eth_dominance_pct": 12.0}, "markets": []},
        ),
        "defillama": _mk_out(
            "defillama",
            {
                "total_chains_tvl_usd": 100_000_000_000.0,
                "focus_chains_tvl": [{"name": "Ethereum", "tvl": 52_500_000_000.0}],
                "total_stablecoins_mcap_usd": 202_000_000_000.0,
                "focus_stablecoin_checks": [{"symbol": "USDT", "price": 1.0, "depeg_bps": 0.0, "is_depegged": False, "circulating_usd": 130_000_000_000.0}],
                "top_protocol_fees": [{"name": "Tether", "category": "Stablecoin", "fees_24h_usd": 15_000_000.0, "change_1d_pct": 3.0}],
            },
        ),
        "pipatlas": _mk_out(
            "pipatlas",
            {"events": [{"name": "US CPI", "currency": "USD", "impact": "High", "date": "2026-12-11T13:30:00Z", "forecast": "2.7%", "previous": "2.6%"}]},
        ),
    }

    ts = now_dual_tz(datetime(2026, 12, 11, 0, 0, 0, tzinfo=timezone.utc))
    manifest = build_llm_daily_digests(
        outputs,
        ts=ts,
        llm_daily_dir=llm_dir,
        raw_dir=tmp_path / "raw" / "2026-12-11_0800",
        raw_total_bytes=3_000_000,
        focus_crypto_coins=["BTC", "ADA"],
    )

    assert manifest["comparison_baseline_date"] == "2026-12-10"
    assert manifest["size_reduction_pct"] > 95.0

    latest_json = json.loads((llm_dir / "latest" / "crypto_onchain_daily.json").read_text(encoding="utf-8"))
    btc = latest_json["module_a_market_derivatives"]["coins"]["BTC"]
    assert btc["oi_change_24h_pct"] == 10.0
    assert "價漲OI升" in btc["oi_price_quadrant"]
    assert latest_json["module_b_institutional_liquidity"]["stablecoins"]["change_24h_pct"] == 1.0
    assert latest_json["module_c_onchain_defi"]["focus_chains_tvl"][0]["tvl_change_24h_pct"] == 5.0
    assert len(latest_json["module_d_events_catalysts"]["upcoming_us_macro_48h"]) == 1

    latest_md = (llm_dir / "latest" / "crypto_onchain_daily.md").read_text(encoding="utf-8")
    assert latest_md.startswith("---\n")
    assert "domain: crypto_onchain" in latest_md
    assert "| **BTC** |" in latest_md
    assert "價漲OI升" in latest_md
    assert "US CPI" in latest_md

    # 驗證優化 B：全領域標準化 Markdown 與儀表板總覽皆已產出並附 YAML Frontmatter
    for md_name in ("daily_overview.md", "equities_tw_daily.md", "macro_us_fx_daily.md"):
        md_text = (llm_dir / "latest" / md_name).read_text(encoding="utf-8")
        assert md_text.startswith("---\n"), f"{md_name} 缺少 YAML Frontmatter"
        assert "report_type:" in md_text


def test_incremental_domain_merge_preserves_other_domains(tmp_path: Path) -> None:
    """驗證分時排程先跑 crypto、後跑 equities_tw 時，crypto 資料不會被覆寫成空。"""
    llm_dir = tmp_path / "llm_daily"
    ts_morning = now_dual_tz(datetime(2026, 12, 11, 0, 0, 0, tzinfo=timezone.utc))
    ts_afternoon = now_dual_tz(datetime(2026, 12, 11, 7, 30, 0, tzinfo=timezone.utc))

    # 1. 早上執行 macro（cboe + fx）與 crypto
    build_llm_daily_digests(
        {
            "binance_spot": _mk_out(
                "binance_spot",
                {"tickers_24hr": [{"symbol": "BTCUSDT", "last_price": 47000.0, "price_change_pct": 1.5, "quote_volume": 1e9}]},
            ),
            "cboe": _mk_out(
                "cboe",
                {"chains": {"_SPX": {"current_price": 7000.0, "iv30": 20.0, "full_chain_stats": {"put_call_oi_ratio": 1.3}}}},
            ),
        },
        ts=ts_morning,
        llm_daily_dir=llm_dir,
        raw_dir=tmp_path / "raw" / "morning",
        raw_total_bytes=100_000,
        focus_crypto_coins=["BTC"],
    )

    # 2. 下午僅執行台股 + pipatlas（驗證共用 pipatlas 不會洗掉早上抓的 CBOE）
    manifest = build_llm_daily_digests(
        {
            "twse": _mk_out(
                "twse",
                {"market_date": "2026-12-11", "stocks": [{"code": "2330", "name": "台積電", "close": 2110.0, "change": 15.0}]},
            ),
            "pipatlas": _mk_out("pipatlas", {"events": []}),
        },
        ts=ts_afternoon,
        llm_daily_dir=llm_dir,
        raw_dir=tmp_path / "raw" / "afternoon",
        raw_total_bytes=5_000,
        focus_crypto_coins=["BTC"],
    )

    assert "equities_tw" in manifest["domains_updated_this_run"]
    assert "binance_spot" in manifest["source_health"]
    assert "twse" in manifest["source_health"]

    # 確認早上寫入的 BTC 與 CBOE 數據仍完整保留，且台股數據已更新進總覽
    crypto_after = json.loads((llm_dir / "latest" / "crypto_onchain_daily.json").read_text(encoding="utf-8"))
    assert crypto_after["module_a_market_derivatives"]["coins"]["BTC"]["spot_price_usd"] == 47000.0
    macro_after = json.loads((llm_dir / "latest" / "macro_us_fx_daily.json").read_text(encoding="utf-8"))
    assert macro_after["cboe_options_sentiment"]["_SPX"]["current_price"] == 7000.0

    overview_md = (llm_dir / "latest" / "daily_overview.md").read_text(encoding="utf-8")
    assert "$47,000.00" in overview_md
    assert "7000.0" in overview_md
    assert "2110.0" in overview_md
