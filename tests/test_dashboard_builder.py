"""儀表板資料編譯器與 Google Drive 唯讀同步器離線單元測試。"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import respx

from autofetch_mkt.dashboard_builder import (
    backfill_missing_etf_flows,
    build_dashboard_data,
    discover_available_dates,
    parse_markdown_with_frontmatter,
)
from autofetch_mkt.sources.farside_etf import parse_tftc_btc_etf_json
from autofetch_mkt.gdrive_sync import (
    DRIVE_API_BASE,
    GOOGLE_DOC_MIME,
    GOOGLE_FOLDER_MIME,
    GDriveFolderConfig,
    sync_from_gdrive,
)


def _write_sample_day(
    llm_root: Path,
    briefs_root: Path | None,
    date_str: str,
    *,
    btc_price: float = 47000.0,
    with_briefs: bool = True,
) -> None:
    day_llm = llm_root / date_str
    day_llm.mkdir(parents=True, exist_ok=True)
    (day_llm / "manifest.json").write_text(
        json.dumps(
            {
                "date_taipei": date_str,
                "generated_at_taipei": f"{date_str}T12:35:00+08:00",
                "raw_total_human": "600 KB",
                "llm_total_human": "60 KB",
                "size_reduction_pct": 90.0,
                "source_health": {
                    "binance_spot": {"status": "success", "http_status": 200, "records": 10},
                    "sec_edgar": {"status": "partial", "http_status": 200, "records": 5},
                },
            }
        ),
        encoding="utf-8",
    )
    (day_llm / "crypto_onchain_daily.json").write_text(
        json.dumps(
            {
                "risk_level": "red",
                "risk_label": "🔴 紅燈",
                "module_a_market_derivatives": {
                    "coins": {
                        "BTC": {"spot_price_usd": btc_price, "change_24h_pct": -4.1},
                        "ETH": {"spot_price_usd": 1460.0, "change_24h_pct": -1.6},
                    }
                },
                "module_b_institutional_liquidity": {
                    "fear_and_greed": {"latest": {"value": 5, "classification": "Extreme Fear"}},
                    "us_spot_etf_flows": {
                        "BTC": {"latest": {"date": date_str, "total_net_flow_m": -86.3}},
                        "ETH": {"latest": {"date": date_str, "total_net_flow_m": -67.3}},
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    (day_llm / "macro_us_fx_daily.json").write_text(
        json.dumps(
            {
                "cboe_options_sentiment": {
                    "_SPX": {
                        "current_price": 7046.5,
                        "iv30": 21.5,
                        "full_chain_stats": {"put_call_oi_ratio": 1.35},
                    }
                },
                "ecb_fx_rates": {"cross_rates": {"USD_JPY": 161.2, "USD_CNY": 6.67}},
            }
        ),
        encoding="utf-8",
    )
    (day_llm / "equities_tw_daily.json").write_text(
        json.dumps(
            {
                "twse_market_date": date_str,
                "twse_watchlist": [{"code": "2330", "name": "台積電", "close": 2110.0, "change": 0.0}],
                "finmind_latest_institutional": {},
            }
        ),
        encoding="utf-8",
    )
    (day_llm / "daily_overview.md").write_text(
        f"---\nreport_type: daily_overview\ndate: '{date_str}'\ncrypto_risk_level: red\n---\n\n# Muse Overview {date_str}\n",
        encoding="utf-8",
    )
    (day_llm / "crypto_onchain_daily.md").write_text(
        f"---\ndomain: crypto_onchain\ndate: '{date_str}'\n---\n\n# Muse Crypto {date_str}\n",
        encoding="utf-8",
    )

    if with_briefs and briefs_root is not None:
        day_briefs = briefs_root / date_str
        day_briefs.mkdir(parents=True, exist_ok=True)
        (day_briefs / "daily_overview_brief.md").write_text(
            f"---\nreport_type: daily_brief\ndomain: all\ndate: '{date_str}'\nrisk_level: red\n"
            f"risk_label: '🔴 紅燈'\ndomain_risks:\n  crypto_onchain: red\n  macro_us_fx: yellow\n  equities_tw: green\n"
            f"takeaways:\n  - '重點一'\n---\n\n# Gemini Overview {date_str}\n",
            encoding="utf-8",
        )


def test_parse_markdown_with_frontmatter_handles_bom_and_plain_md() -> None:
    fm, body = parse_markdown_with_frontmatter(
        "\ufeff---\ntitle: 測試簡報\nrisk_level: green\n---\n\n# 標題\n內容"
    )
    assert fm["title"] == "測試簡報"
    assert fm["risk_level"] == "green"
    assert body.startswith("# 標題")

    fm2, body2 = parse_markdown_with_frontmatter("# 純 Markdown\n無 Frontmatter")
    assert fm2 == {}
    assert body2.startswith("# 純 Markdown")


def test_build_dashboard_data_with_fallback_and_incremental_merge(tmp_path: Path) -> None:
    llm_root = tmp_path / "llm_daily"
    briefs_root = tmp_path / "briefs"
    out_dir = tmp_path / "public_data"

    # 第一天：完整（含 Gemini 簡報）
    _write_sample_day(llm_root, briefs_root, "2026-12-10", btc_price=49000.0, with_briefs=True)
    res1 = build_dashboard_data(llm_daily_dir=llm_root, briefs_dir=briefs_root, out_dir=out_dir)
    assert res1["latest_date"] == "2026-12-10"
    assert res1["total_dates"] == 1

    day10 = json.loads((out_dir / "dates" / "2026-12-10.json").read_text(encoding="utf-8"))
    assert day10["briefs"]["all"]["source_type"] == "gemini_brief"
    assert day10["briefs"]["crypto_onchain"]["source_type"] == "muse_fallback"
    assert day10["summary"]["domain_risks"]["macro_us_fx"] == "yellow"
    assert day10["summary"]["source_health_summary"] == {
        "total": 2,
        "success": 1,
        "partial": 1,
        "failed": 0,
    }

    # 第二天：僅傳新一天進行增量同步，且尚無 Gemini 簡報（測試平滑降級）
    llm_root_day2 = tmp_path / "llm_daily_day2"
    _write_sample_day(llm_root_day2, None, "2026-12-11", btc_price=46953.5, with_briefs=False)
    res2 = build_dashboard_data(
        llm_daily_dir=llm_root_day2,
        briefs_dir=tmp_path / "empty_briefs",
        out_dir=out_dir,
    )
    assert res2["latest_date"] == "2026-12-11"
    assert res2["total_dates"] == 2

    index = json.loads((out_dir / "index.json").read_text(encoding="utf-8"))
    assert [d["date"] for d in index["dates"]] == ["2026-12-11", "2026-12-10"]
    assert [h["date"] for h in index["history_series"]] == ["2026-12-10", "2026-12-11"]

    day11 = json.loads((out_dir / "dates" / "2026-12-11.json").read_text(encoding="utf-8"))
    assert day11["briefs"]["all"]["source_type"] == "muse_fallback"
    assert day11["briefs"]["equities_tw"]["source_type"] == "missing"


def test_discover_dates_includes_latest_only_folder(tmp_path: Path) -> None:
    llm_latest = tmp_path / "llm_daily" / "latest"
    llm_latest.mkdir(parents=True)
    (llm_latest / "manifest.json").write_text(
        json.dumps({"date_taipei": "2026-12-12"}), encoding="utf-8"
    )
    assert discover_available_dates(tmp_path / "llm_daily", None) == ["2026-12-12"]


@respx.mock
def test_sync_from_gdrive_downloads_latest_and_archive(tmp_path: Path) -> None:
    cfg = GDriveFolderConfig(
        llm_latest_id="f_llm_latest",
        llm_archive_id="f_llm_arch",
        briefs_latest_id="f_briefs_latest",
        briefs_archive_id="f_briefs_arch",
    )

    def _list_route(folder_id: str, files: list[dict[str, str]]) -> None:
        respx.get(
            f"{DRIVE_API_BASE}/files",
            params__contains={"q": f"'{folder_id}' in parents and trashed = false"},
        ).mock(return_value=httpx.Response(200, json={"files": files}))

    _list_route(
        "f_llm_latest",
        [{"id": "id_manifest", "name": "manifest.json", "mimeType": "application/json"}],
    )
    _list_route(
        "f_llm_arch",
        [{"id": "id_d1", "name": "2026-12-10", "mimeType": GOOGLE_FOLDER_MIME}],
    )
    _list_route(
        "id_d1",
        [{"id": "id_m10", "name": "manifest.json", "mimeType": "application/json"}],
    )
    _list_route(
        "f_briefs_latest",
        [{"id": "id_doc", "name": "daily_overview_brief", "mimeType": GOOGLE_DOC_MIME}],
    )
    _list_route("f_briefs_arch", [])

    respx.get(f"{DRIVE_API_BASE}/files/id_manifest").mock(
        return_value=httpx.Response(200, content=b'{"date_taipei":"2026-12-11"}')
    )
    respx.get(f"{DRIVE_API_BASE}/files/id_m10").mock(
        return_value=httpx.Response(200, content=b'{"date_taipei":"2026-12-10"}')
    )
    respx.get(
        f"{DRIVE_API_BASE}/files/id_doc/export",
        params={"mimeType": "text/plain"},
    ).mock(return_value=httpx.Response(200, content=b"# Exported Brief"))

    summary = sync_from_gdrive(tmp_path, folder_config=cfg, access_token="fake-token")
    assert summary["files_downloaded"] == 3
    assert summary["llm_archive_dates"] == ["2026-12-10"]
    assert (tmp_path / "llm_daily" / "latest" / "manifest.json").exists()
    assert (tmp_path / "llm_daily" / "archive" / "2026-12-10" / "manifest.json").exists()
    assert (tmp_path / "briefs" / "latest" / "daily_overview_brief.md").read_text(
        encoding="utf-8"
    ) == "# Exported Brief"


def test_parse_tftc_btc_etf_json_and_backfill_missing_eth(tmp_path: Path) -> None:
    tftc_parsed = parse_tftc_btc_etf_json(
        {
            "dataProvider": {"credit": "Data provided by SoSoValue"},
            "days": [
                {"date": "2026-12-10", "netFlowUsd": -41000000, "perEtfUsd": {"IBIT": -41000000}},
                {"date": "2026-12-11", "netFlowUsd": -197200000, "perEtfUsd": {"IBIT": -75800000, "FBTC": -121400000}},
            ],
        },
        recent_days=5,
    )
    assert tftc_parsed["latest"]["date"] == "2026-12-11"
    assert tftc_parsed["latest"]["total_net_flow_m"] == -197.2
    assert tftc_parsed["source"] == "tftc_open_json"

    # 模擬最新日有 BTC 但缺 ETH，驗證 backfill 只補 ETH 且同步更新 latest.json 與 index.json
    llm_root = tmp_path / "llm_daily"
    out_dir = tmp_path / "public_data"
    _write_sample_day(llm_root, None, "2026-12-14", with_briefs=False)
    # 清除 ETH 模擬 Muse 僅有 BTC
    c_path = llm_root / "2026-12-14" / "crypto_onchain_daily.json"
    c_data = json.loads(c_path.read_text(encoding="utf-8"))
    c_data["module_b_institutional_liquidity"]["us_spot_etf_flows"]["ETH"] = None
    c_data["module_b_institutional_liquidity"]["us_spot_etf_flows"]["BTC"]["recent_sessions"] = [
        {"date": "2026-12-11", "total_net_flow_m": -197.2, "by_issuer_m": {"IBIT": -75.8}}
    ]
    c_path.write_text(json.dumps(c_data), encoding="utf-8")

    build_dashboard_data(llm_daily_dir=llm_root, briefs_dir=None, out_dir=out_dir)

    requested_assets: list[str] = []

    def fake_fetcher(missing: list[str]) -> dict[str, object]:
        requested_assets.extend(missing)
        return {
            "ETH": {
                "unit": "USD_millions",
                "issuers": ["ETHA", "FETH"],
                "latest": {"date": "2026-12-11", "total_net_flow_m": -3.0, "by_issuer_m": {"ETHA": 42.9, "FETH": -43.0}},
                "sum_last_5_sessions_m": -21.7,
                "cumulative_total_m": 10573.0,
                "recent_sessions": [
                    {"date": "2026-12-11", "total_net_flow_m": -3.0, "by_issuer_m": {"ETHA": 42.9, "FETH": -43.0}}
                ],
                "source": "farside_etf",
            }
        }

    bf = backfill_missing_etf_flows(out_dir, fetcher=fake_fetcher)
    assert requested_assets == ["ETH"]
    assert bf["status"] == "backfilled"
    assert bf["filled"] == ["ETH"]

    latest = json.loads((out_dir / "latest.json").read_text(encoding="utf-8"))
    assert latest["summary"]["key_metrics"]["eth_etf_latest_m"] == -3.0
    assert latest["domains"]["crypto_onchain"]["module_b_institutional_liquidity"]["us_spot_etf_flows"]["ETH"]["latest"]["total_net_flow_m"] == -3.0


def test_stale_brief_in_latest_never_attaches_to_newer_date_and_stale_etf_refreshes(
    tmp_path: Path,
) -> None:
    llm_root = tmp_path / "llm_daily"
    briefs_root = tmp_path / "briefs"
    out_dir = tmp_path / "public_data"

    # 12/11 與 12/16 兩天都有 llm_daily
    _write_sample_day(llm_root, None, "2026-12-11", with_briefs=False)
    _write_sample_day(llm_root, None, "2026-12-16", with_briefs=False)

    # 模擬 Google Drive briefs/latest/ 裡面只有舊的 2026-12-11 Google Docs 匯出簡報（含底線分隔）
    latest_briefs = briefs_root / "latest"
    latest_briefs.mkdir(parents=True, exist_ok=True)
    (latest_briefs / "crypto_onchain_brief.md").write_text(
        '________________\n'
        'report_type: "daily_brief" domain: "crypto_onchain" title: "區塊鏈簡報" date: "2026-12-11"\n'
        '________________\n\n'
        '# 區塊鏈每日情報（2026-12-11）\n舊日簡報內容\n',
        encoding="utf-8",
    )

    # 模擬 12/16 的 BTC ETF 還停在 12/11（過期 5 天）
    c16_path = llm_root / "2026-12-16" / "crypto_onchain_daily.json"
    c16 = json.loads(c16_path.read_text(encoding="utf-8"))
    c16["module_b_institutional_liquidity"]["us_spot_etf_flows"]["BTC"] = {
        "latest": {"date": "2026-12-11", "total_net_flow_m": -197.2},
        "recent_sessions": [{"date": "2026-12-11", "total_net_flow_m": -197.2}],
    }
    c16["module_b_institutional_liquidity"]["us_spot_etf_flows"]["ETH"] = {
        "latest": {"date": "2026-12-14", "total_net_flow_m": -46.5},
        "recent_sessions": [{"date": "2026-12-14", "total_net_flow_m": -46.5}],
    }
    c16_path.write_text(json.dumps(c16), encoding="utf-8")

    build_dashboard_data(llm_daily_dir=llm_root, briefs_dir=briefs_root, out_dir=out_dir)

    day11 = json.loads((out_dir / "dates" / "2026-12-11.json").read_text(encoding="utf-8"))
    day16 = json.loads((out_dir / "dates" / "2026-12-16.json").read_text(encoding="utf-8"))

    # 12/11 應收到該份 12/11 Gemini 簡報且清除底線雜訊
    assert day11["briefs"]["crypto_onchain"]["source_type"] == "gemini_brief"
    assert day11["briefs"]["crypto_onchain"]["frontmatter"]["date"] == "2026-12-11"
    assert day11["briefs"]["crypto_onchain"]["markdown"].startswith("# 區塊鏈每日情報")

    # 12/16 絕不可錯掛 12/11 簡報，必須正確降級顯示 12/16 的 Muse 數據卡
    assert day16["briefs"]["crypto_onchain"]["source_type"] == "muse_fallback"
    assert "2026-12-16" in day16["briefs"]["crypto_onchain"]["markdown"]

    # 驗證過期 ETF 自動刷新：只更新比原本更新的 BTC (12/15 > 12/11)，不倒退 ETH (12/11 < 12/14)
    bf = backfill_missing_etf_flows(
        out_dir,
        fetcher=lambda assets: {
            "BTC": {
                "latest": {"date": "2026-12-15", "total_net_flow_m": 120.5},
                "recent_sessions": [{"date": "2026-12-15", "total_net_flow_m": 120.5}],
                "source": "tftc_open_json",
            },
            "ETH": {
                "latest": {"date": "2026-12-11", "total_net_flow_m": -3.0},
                "recent_sessions": [{"date": "2026-12-11", "total_net_flow_m": -3.0}],
                "source": "farside_etf",
            },
        },
    )
    assert bf["status"] == "backfilled"
    assert bf["filled"] == ["BTC"]
    latest16 = json.loads((out_dir / "latest.json").read_text(encoding="utf-8"))
    assert latest16["domains"]["crypto_onchain"]["module_b_institutional_liquidity"]["us_spot_etf_flows"]["BTC"]["latest"]["date"] == "2026-12-15"
    assert latest16["domains"]["crypto_onchain"]["module_b_institutional_liquidity"]["us_spot_etf_flows"]["ETH"]["latest"]["date"] == "2026-12-14"
