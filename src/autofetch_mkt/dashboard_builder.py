"""AutoFetch-Mkt 儀表板靜態資料編譯器（llm_daily + briefs -> Dashboard JSON Bundles）。

將每日排程產出的 `output/llm_daily/` 與 `output/briefs/`（或 Google Drive 同步目錄）
正規化為前端專用的輕量靜態 JSON：
- `index.json`：所有日期摘要清單與跨日歷史序列
- `dates/YYYY-MM-DD.json`：單日完整資料與四大領域簡報（支援無簡報時自動降級 Muse 數據卡）
- `latest.json`：最新日期完整複本
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from autofetch_mkt.utils import TAIPEI_TZ

SCHEMA_VERSION = "1.0"
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

BRIEF_SPECS: dict[str, tuple[str, str]] = {
    "all": ("daily_overview_brief.md", "daily_overview.md"),
    "crypto_onchain": ("crypto_onchain_brief.md", "crypto_onchain_daily.md"),
    "macro_us_fx": ("macro_us_fx_brief.md", "macro_us_fx_daily.md"),
    "equities_tw": ("equities_tw_brief.md", "equities_tw_daily.md"),
}

DOMAIN_JSON_FILES: dict[str, str] = {
    "crypto_onchain": "crypto_onchain_daily.json",
    "macro_us_fx": "macro_us_fx_daily.json",
    "equities_tw": "equities_tw_daily.json",
}


_DOC_DATE_FIELD_RE = re.compile(r'\bdate\s*:\s*["\']?(\d{4}-\d{2}-\d{2})["\']?')
_DOC_TITLE_DATE_RE = re.compile(r"[（(](\d{4}-\d{2}-\d{2})[）)]")


def _extract_doc_date(frontmatter: dict[str, Any], raw_text: str) -> str | None:
    """從 Frontmatter 或文件前段標題／欄位安全萃取該文件真實所屬日期（YYYY-MM-DD）。"""
    fm_date = str(frontmatter.get("date") or "").strip()
    if _DATE_RE.match(fm_date):
        return fm_date
    head = raw_text.lstrip("\ufeff")[:1500]
    m_field = _DOC_DATE_FIELD_RE.search(head)
    if m_field:
        return m_field.group(1)
    m_title = _DOC_TITLE_DATE_RE.search(head)
    if m_title:
        return m_title.group(1)
    return None


def _parse_google_docs_flattened_frontmatter(block: str) -> dict[str, Any]:
    """容錯解析 Google Docs 匯出時將多行 YAML 壓扁或轉成底線分隔的常見欄位。"""
    result: dict[str, Any] = {}
    for key in ("report_type", "domain", "title", "date", "generated_at_taipei", "muse_data_timestamp", "risk_level", "risk_label"):
        m = re.search(rf'\b{key}\s*:\s*"([^"]+)"', block)
        if not m:
            m = re.search(rf"\b{key}\s*:\s*'([^']+)'", block)
        if not m and key in {"report_type", "domain", "date", "risk_level"}:
            m = re.search(rf"\b{key}\s*:\s*([A-Za-z0-9_-]+)", block)
        if m:
            result[key] = m.group(1).strip()
    return result


def parse_markdown_with_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """解析帶 YAML Frontmatter 的 Markdown 文字（相容 Google Docs 匯出底線分隔），回傳 (frontmatter_dict, body_markdown)。"""
    cleaned = text.lstrip("\ufeff")
    match = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", cleaned, re.DOTALL)
    if match:
        raw_yaml = match.group(1)
        body = cleaned[match.end() :].lstrip("\r\n")
        try:
            parsed = yaml.safe_load(raw_yaml)
        except yaml.YAMLError:
            return _parse_google_docs_flattened_frontmatter(raw_yaml), body
        if isinstance(parsed, dict):
            return parsed, body
        return {}, body

    # 相容 Google Docs 將 `---` 轉為水平線 `________________` 匯出的情境
    gdoc_match = re.match(r"^_{5,}[ \t]*\r?\n(.*?)\r?\n_{5,}[ \t]*(?:\r?\n|$)", cleaned, re.DOTALL)
    if gdoc_match:
        raw_block = gdoc_match.group(1)
        body = cleaned[gdoc_match.end() :].lstrip("\r\n")
        try:
            parsed = yaml.safe_load(raw_block)
            if isinstance(parsed, dict):
                return parsed, body
        except yaml.YAMLError:
            pass
        return _parse_google_docs_flattened_frontmatter(raw_block), body

    return {}, cleaned.strip()


def _read_json_safe(path: Path | None) -> dict[str, Any] | None:
    if path is None or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _detect_latest_date(llm_daily_dir: Path | None, briefs_dir: Path | None) -> str | None:
    if llm_daily_dir is not None:
        manifest = _read_json_safe(llm_daily_dir / "latest" / "manifest.json")
        if manifest and isinstance(manifest.get("date_taipei"), str):
            val = manifest["date_taipei"]
            if _DATE_RE.match(val):
                return val
    if briefs_dir is not None:
        overview_path = briefs_dir / "latest" / "daily_overview_brief.md"
        if overview_path.exists():
            fm, _ = parse_markdown_with_frontmatter(overview_path.read_text(encoding="utf-8"))
            val = str(fm.get("date", ""))
            if _DATE_RE.match(val):
                return val
    return None


def _scan_date_dirs(root: Path | None) -> set[str]:
    dates: set[str] = set()
    if root is None or not root.exists():
        return dates
    for candidate_root in (root, root / "archive"):
        if not candidate_root.exists():
            continue
        for entry in candidate_root.iterdir():
            if entry.is_dir() and _DATE_RE.match(entry.name):
                dates.add(entry.name)
    return dates


def discover_available_dates(
    llm_daily_dir: Path | None,
    briefs_dir: Path | None,
) -> list[str]:
    """探索所有可用日期（倒序排列，最新日期在最前面）。"""
    dates = _scan_date_dirs(llm_daily_dir) | _scan_date_dirs(briefs_dir)
    latest_date = _detect_latest_date(llm_daily_dir, briefs_dir)
    if latest_date:
        dates.add(latest_date)
    return sorted(dates, reverse=True)


def _resolve_llm_date_dir(
    llm_daily_dir: Path | None,
    date_str: str,
    latest_date: str | None,
) -> Path | None:
    if llm_daily_dir is None or not llm_daily_dir.exists():
        return None
    for candidate in (llm_daily_dir / date_str, llm_daily_dir / "archive" / date_str):
        if candidate.is_dir():
            return candidate
    if latest_date == date_str and (llm_daily_dir / "latest").is_dir():
        manifest = _read_json_safe(llm_daily_dir / "latest" / "manifest.json")
        if manifest is None or manifest.get("date_taipei") == date_str:
            return llm_daily_dir / "latest"
    return None


def _find_matching_brief_file(
    briefs_dir: Path | None,
    date_str: str,
    brief_file: str,
) -> tuple[dict[str, Any], str] | None:
    """嚴格依日期尋找對應 Gemini 簡報；使用 briefs/latest/ 時強制校驗檔內真實日期相符，杜絕跨日錯置。"""
    if briefs_dir is None or not briefs_dir.exists():
        return None

    # 1. 優先讀取具明確日期資料夾（briefs/YYYY-MM-DD/ 或 briefs/archive/YYYY-MM-DD/）
    for dated_dir in (briefs_dir / date_str, briefs_dir / "archive" / date_str):
        p = dated_dir / brief_file
        if p.exists():
            raw = p.read_text(encoding="utf-8")
            fm, body = parse_markdown_with_frontmatter(raw)
            doc_date = _extract_doc_date(fm, raw)
            if doc_date and doc_date != date_str:
                continue
            if doc_date and "date" not in fm:
                fm["date"] = doc_date
            return fm, body

    # 2. 次之檢查 briefs/latest/，但僅當簡報內文日期明確吻合 date_str 時才採用
    latest_p = briefs_dir / "latest" / brief_file
    if latest_p.exists():
        raw = latest_p.read_text(encoding="utf-8")
        fm, body = parse_markdown_with_frontmatter(raw)
        doc_date = _extract_doc_date(fm, raw)
        if doc_date == date_str:
            if "date" not in fm:
                fm["date"] = doc_date
            return fm, body

    return None


def _load_brief_slot(
    domain_key: str,
    date_str: str,
    briefs_dir: Path | None,
    llm_date_dir: Path | None,
) -> dict[str, Any]:
    brief_file, fallback_file = BRIEF_SPECS[domain_key]

    matched_brief = _find_matching_brief_file(briefs_dir, date_str, brief_file)
    if matched_brief is not None:
        fm, body = matched_brief
        return {
            "available": True,
            "source_type": "gemini_brief",
            "filename": brief_file,
            "frontmatter": fm,
            "markdown": body,
        }

    if llm_date_dir is not None:
        p = llm_date_dir / fallback_file
        if p.exists():
            raw = p.read_text(encoding="utf-8")
            fm, body = parse_markdown_with_frontmatter(raw)
            doc_date = _extract_doc_date(fm, raw)
            if doc_date and "date" not in fm:
                fm["date"] = doc_date
            return {
                "available": True,
                "source_type": "muse_fallback",
                "filename": fallback_file,
                "frontmatter": fm,
                "markdown": body,
            }

    return {
        "available": False,
        "source_type": "missing",
        "filename": None,
        "frontmatter": {},
        "markdown": "",
    }


def _summarize_source_health(manifest: dict[str, Any] | None) -> dict[str, int]:
    health = (manifest or {}).get("source_health")
    if not isinstance(health, dict):
        return {"total": 0, "success": 0, "partial": 0, "failed": 0}
    total = len(health)
    success = sum(1 for v in health.values() if isinstance(v, dict) and v.get("status") == "success")
    partial = sum(1 for v in health.values() if isinstance(v, dict) and v.get("status") == "partial")
    failed = total - success - partial
    return {
        "total": total,
        "success": success,
        "partial": partial,
        "failed": failed,
    }


def _extract_summary(
    date_str: str,
    manifest: dict[str, Any] | None,
    domains: dict[str, dict[str, Any] | None],
    briefs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    all_fm = briefs["all"].get("frontmatter", {}) if briefs["all"].get("available") else {}
    crypto_fm = briefs["crypto_onchain"].get("frontmatter", {})
    macro_fm = briefs["macro_us_fx"].get("frontmatter", {})
    tw_fm = briefs["equities_tw"].get("frontmatter", {})

    crypto_data = domains.get("crypto_onchain") or {}
    macro_data = domains.get("macro_us_fx") or {}
    tw_data = domains.get("equities_tw") or {}

    raw_domain_risks = all_fm.get("domain_risks")
    if not isinstance(raw_domain_risks, dict):
        raw_domain_risks = {}

    domain_risks = {
        "crypto_onchain": (
            raw_domain_risks.get("crypto_onchain")
            or crypto_fm.get("risk_level")
            or crypto_data.get("risk_level")
            or "unknown"
        ),
        "macro_us_fx": (
            raw_domain_risks.get("macro_us_fx") or macro_fm.get("risk_level") or "unknown"
        ),
        "equities_tw": (
            raw_domain_risks.get("equities_tw") or tw_fm.get("risk_level") or "unknown"
        ),
    }

    risk_level = (
        all_fm.get("risk_level")
        or all_fm.get("crypto_risk_level")
        or domain_risks["crypto_onchain"]
        or "unknown"
    )
    risk_label = (
        all_fm.get("risk_label")
        or crypto_data.get("risk_label")
        or f"風險燈號：{risk_level}"
    )

    # 萃取跨市場核心 KPI（結構化 JSON 為主，Gemini 簡報 Frontmatter 補齊盤外指標如 US10Y / DXY / TAIEX）
    coins = (crypto_data.get("module_a_market_derivatives") or {}).get("coins") or {}
    btc = coins.get("BTC") or {}
    eth = coins.get("ETH") or {}
    mod_b = crypto_data.get("module_b_institutional_liquidity") or {}
    fng = (mod_b.get("fear_and_greed") or {}).get("latest") or {}
    etf = mod_b.get("us_spot_etf_flows") or {}
    btc_etf_latest = ((etf.get("BTC") or {}).get("latest") or {}).get("total_net_flow_m")
    eth_etf_latest = ((etf.get("ETH") or {}).get("latest") or {}).get("total_net_flow_m")
    spx = (macro_data.get("cboe_options_sentiment") or {}).get("_SPX") or {}
    fx_cross = (macro_data.get("ecb_fx_rates") or {}).get("cross_rates") or {}
    tw_list = tw_data.get("twse_watchlist") or []
    tsmc = next((item for item in tw_list if isinstance(item, dict) and item.get("code") == "2330"), {})

    all_km = all_fm.get("key_metrics") if isinstance(all_fm.get("key_metrics"), dict) else {}
    macro_km = macro_fm.get("key_metrics") if isinstance(macro_fm.get("key_metrics"), dict) else {}
    tw_km = tw_fm.get("key_metrics") if isinstance(tw_fm.get("key_metrics"), dict) else {}

    key_metrics: dict[str, Any] = {
        "btc_price_usd": btc.get("spot_price_usd", all_km.get("btc_price_usd")),
        "btc_change_24h_pct": btc.get("change_24h_pct"),
        "eth_price_usd": eth.get("spot_price_usd"),
        "eth_change_24h_pct": eth.get("change_24h_pct"),
        "fear_greed_index": fng.get("value", all_km.get("fear_greed_index")),
        "fear_greed_label": fng.get("classification"),
        "btc_etf_latest_m": btc_etf_latest if btc_etf_latest is not None else all_km.get("btc_etf_latest_m"),
        "eth_etf_latest_m": eth_etf_latest,
        "spx_price": spx.get("current_price", all_km.get("spx_price")),
        "spx_iv30": spx.get("iv30", all_km.get("spx_iv30")),
        "spx_put_call_oi_ratio": (spx.get("full_chain_stats") or {}).get(
            "put_call_oi_ratio",
            macro_km.get("spx_put_call_oi_ratio"),
        ),
        "us10y_yield_pct": macro_km.get("us10y_yield_pct"),
        "dxy_index": macro_km.get("dxy_index"),
        "usd_jpy": fx_cross.get("USD_JPY", all_km.get("usd_jpy")),
        "usd_cny": fx_cross.get("USD_CNY", macro_km.get("usd_cny")),
        "tsmc_2330_close": tsmc.get("close", all_km.get("tsmc_2330_close")),
        "tsmc_2330_change": tsmc.get("change"),
        "taiex_close": tw_km.get("taiex_close"),
        "taiex_change_pct": tw_km.get("taiex_change_pct"),
        "foreign_net_twd_bn": tw_km.get("foreign_net_twd_bn"),
    }

    has_gemini_briefs = {
        k: (v.get("source_type") == "gemini_brief") for k, v in briefs.items()
    }

    generated_at_taipei = (
        all_fm.get("generated_at_taipei")
        or (manifest or {}).get("generated_at_taipei")
        or f"{date_str}T00:00:00+08:00"
    )

    return {
        "date": date_str,
        "generated_at_taipei": generated_at_taipei,
        "muse_data_timestamp": (manifest or {}).get("generated_at_taipei")
        or all_fm.get("muse_data_timestamp"),
        "risk_level": risk_level,
        "risk_label": risk_label,
        "domain_risks": domain_risks,
        "key_metrics": key_metrics,
        "has_gemini_briefs": has_gemini_briefs,
        "source_health_summary": _summarize_source_health(manifest),
    }


def build_daily_bundle(
    date_str: str,
    llm_daily_dir: Path | None,
    briefs_dir: Path | None,
    *,
    latest_date: str | None = None,
) -> dict[str, Any]:
    """建構單日完整儀表板 JSON Bundle。"""
    resolved_latest = latest_date or _detect_latest_date(llm_daily_dir, briefs_dir)
    llm_date_dir = _resolve_llm_date_dir(llm_daily_dir, date_str, resolved_latest)

    manifest = _read_json_safe(llm_date_dir / "manifest.json") if llm_date_dir else None
    domains: dict[str, dict[str, Any] | None] = {}
    for domain_key, filename in DOMAIN_JSON_FILES.items():
        domains[domain_key] = _read_json_safe(llm_date_dir / filename) if llm_date_dir else None

    briefs: dict[str, dict[str, Any]] = {}
    for domain_key in BRIEF_SPECS:
        briefs[domain_key] = _load_brief_slot(domain_key, date_str, briefs_dir, llm_date_dir)

    summary = _extract_summary(date_str, manifest, domains, briefs)

    return {
        "schema_version": SCHEMA_VERSION,
        "date_taipei": date_str,
        "built_at_taipei": datetime.now(TAIPEI_TZ).isoformat(timespec="seconds"),
        "summary": summary,
        "manifest": manifest,
        "domains": domains,
        "briefs": briefs,
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def build_dashboard_data(
    *,
    llm_daily_dir: Path | None,
    briefs_dir: Path | None,
    out_dir: Path,
    only_date: str | None = None,
    retention_days: int = 90,
    clean: bool = False,
) -> dict[str, Any]:
    """掃描每日排程輸出，產出（或增量更新）儀表板靜態資料目錄。"""
    dates_dir = out_dir / "dates"
    if clean and dates_dir.exists():
        for f in dates_dir.glob("*.json"):
            f.unlink()
    dates_dir.mkdir(parents=True, exist_ok=True)

    latest_detected = _detect_latest_date(llm_daily_dir, briefs_dir)
    if only_date:
        if not _DATE_RE.match(only_date):
            raise ValueError(f"日期格式不合法，必須為 YYYY-MM-DD：{only_date}")
        target_dates = [only_date]
    else:
        target_dates = discover_available_dates(llm_daily_dir, briefs_dir)

    built_dates: list[str] = []
    for date_str in target_dates:
        bundle = build_daily_bundle(
            date_str,
            llm_daily_dir,
            briefs_dir,
            latest_date=latest_detected,
        )
        _write_json(dates_dir / f"{date_str}.json", bundle)
        built_dates.append(date_str)

    # 讀取所有保留於 dates/ 的歷史檔案（支援增量合併）
    all_bundles: list[tuple[str, dict[str, Any]]] = []
    for path in sorted(dates_dir.glob("*.json"), key=lambda p: p.stem, reverse=True):
        if not _DATE_RE.match(path.stem):
            continue
        data = _read_json_safe(path)
        if data is not None:
            all_bundles.append((path.stem, data))

    # 套用保留天數上限（依日期倒序保留最新 N 筆）
    if retention_days > 0 and len(all_bundles) > retention_days:
        for stale_date, _ in all_bundles[retention_days:]:
            stale_file = dates_dir / f"{stale_date}.json"
            if stale_file.exists():
                stale_file.unlink()
        all_bundles = all_bundles[:retention_days]

    date_summaries = [bundle["summary"] for _, bundle in all_bundles if "summary" in bundle]

    history_series = [
        {
            "date": s["date"],
            "risk_level": s.get("risk_level"),
            "btc_price_usd": (s.get("key_metrics") or {}).get("btc_price_usd"),
            "eth_price_usd": (s.get("key_metrics") or {}).get("eth_price_usd"),
            "fear_greed_index": (s.get("key_metrics") or {}).get("fear_greed_index"),
            "btc_etf_latest_m": (s.get("key_metrics") or {}).get("btc_etf_latest_m"),
            "spx_price": (s.get("key_metrics") or {}).get("spx_price"),
            "spx_iv30": (s.get("key_metrics") or {}).get("spx_iv30"),
            "tsmc_2330_close": (s.get("key_metrics") or {}).get("tsmc_2330_close"),
        }
        for s in reversed(date_summaries)
    ]

    latest_date_str = all_bundles[0][0] if all_bundles else None
    index_payload = {
        "schema_version": SCHEMA_VERSION,
        "built_at_taipei": datetime.now(TAIPEI_TZ).isoformat(timespec="seconds"),
        "latest_date": latest_date_str,
        "total_dates": len(date_summaries),
        "dates": date_summaries,
        "history_series": history_series,
    }
    _write_json(out_dir / "index.json", index_payload)

    if all_bundles:
        _write_json(out_dir / "latest.json", all_bundles[0][1])

    return {
        "built_dates": built_dates,
        "total_dates": len(date_summaries),
        "latest_date": latest_date_str,
        "out_dir": str(out_dir),
    }


def _fetch_live_etf_flows(missing_assets: list[str]) -> dict[str, Any]:
    """透過 FarsideEtfSource（含 TFTC BTC 備援）抓取缺少的現貨 ETF 資產。"""
    import logging

    from autofetch_mkt.http_client import ResilientHttpClient
    from autofetch_mkt.sources.base import RunContext
    from autofetch_mkt.sources.farside_etf import FarsideEtfSource
    from autofetch_mkt.utils import build_run_timestamp

    feed_map = {
        "BTC": "https://farside.co.uk/btc/",
        "ETH": "https://farside.co.uk/eth/",
    }
    selected = {a: feed_map[a] for a in missing_assets if a in feed_map}
    if not selected:
        return {}

    ctx = RunContext(run_ts=build_run_timestamp(), logger=logging.getLogger("etf_backfill"))
    source = FarsideEtfSource(params={"feeds": selected, "recent_days": 7})
    with ResilientHttpClient(timeout_sec=30.0, max_retries=1, retry_interval_sec=3.0) as client:
        res = source.fetch(client, ctx)
    return dict(res.data.get("etf_flows") or {})


def backfill_missing_etf_flows(
    out_dir: Path,
    *,
    fetcher: Any | None = None,
) -> dict[str, Any]:
    """檢查最新日期 Bundle，若缺少 BTC 或 ETH 現貨 ETF 數據則嘗試自動補齊並更新 JSON。"""
    index_path = out_dir / "index.json"
    index_data = _read_json_safe(index_path)
    if not index_data or not index_data.get("latest_date"):
        return {"status": "skipped", "reason": "no_latest_date", "filled": []}

    latest_date = str(index_data["latest_date"])
    date_path = out_dir / "dates" / f"{latest_date}.json"
    bundle = _read_json_safe(date_path)
    if not bundle:
        return {"status": "skipped", "reason": "bundle_not_found", "filled": []}

    crypto = (bundle.get("domains") or {}).get("crypto_onchain")
    if not isinstance(crypto, dict):
        return {"status": "skipped", "reason": "no_crypto_domain", "filled": []}

    mod_b = crypto.setdefault("module_b_institutional_liquidity", {})
    etf_flows = mod_b.get("us_spot_etf_flows")
    if not isinstance(etf_flows, dict):
        etf_flows = {}
        mod_b["us_spot_etf_flows"] = etf_flows

    def _is_etf_stale(cur_asset: Any, ref_date_str: str) -> tuple[bool, str | None]:
        if not isinstance(cur_asset, dict) or not cur_asset.get("recent_sessions"):
            return True, None
        cur_latest = str(((cur_asset.get("latest") or {}).get("date")) or "").strip()
        if not _DATE_RE.match(cur_latest):
            return True, None
        try:
            gap_days = (date.fromisoformat(ref_date_str) - date.fromisoformat(cur_latest)).days
        except ValueError:
            return True, cur_latest
        # 美股現貨 ETF 正常會落後台北時間 1 天（遇週末最多 3 天）；若落後 >= 2 天即嘗試刷新檢查有無新交易日
        return gap_days >= 2, cur_latest

    candidates: list[str] = []
    current_dates: dict[str, str | None] = {}
    for asset in ("BTC", "ETH"):
        needs_refresh, cur_dt = _is_etf_stale(etf_flows.get(asset), latest_date)
        current_dates[asset] = cur_dt
        if needs_refresh:
            candidates.append(asset)

    if not candidates:
        return {"status": "already_fresh", "date": latest_date, "filled": []}

    fetch_fn = fetcher or _fetch_live_etf_flows
    try:
        fetched = fetch_fn(candidates)
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "failed",
            "date": latest_date,
            "missing": candidates,
            "filled": [],
            "error": str(exc),
        }

    filled: list[str] = []
    for asset in candidates:
        payload = fetched.get(asset)
        if not isinstance(payload, dict) or not payload.get("recent_sessions"):
            continue
        new_dt = str(((payload.get("latest") or {}).get("date")) or "").strip()
        old_dt = current_dates.get(asset)
        # 僅在原本缺資料，或新抓到的最新交易日嚴格比原本更新時才覆寫（絕不倒退）
        if old_dt is None or (new_dt and new_dt > old_dt):
            etf_flows[asset] = payload
            filled.append(asset)

    if not filled:
        return {
            "status": "no_newer_data",
            "date": latest_date,
            "checked": candidates,
            "filled": [],
        }

    etf_flows["status"] = "available"
    etf_flows.setdefault("source", "farside_etf")
    etf_flows.setdefault("unit", "USD_millions")

    # 同步更新 summary.key_metrics 與 index.json 內的最新日摘要
    summary_km = (bundle.get("summary") or {}).get("key_metrics")
    if isinstance(summary_km, dict):
        btc_latest = ((etf_flows.get("BTC") or {}).get("latest") or {}).get("total_net_flow_m")
        eth_latest = ((etf_flows.get("ETH") or {}).get("latest") or {}).get("total_net_flow_m")
        if btc_latest is not None:
            summary_km["btc_etf_latest_m"] = btc_latest
        if eth_latest is not None:
            summary_km["eth_etf_latest_m"] = eth_latest

    _write_json(date_path, bundle)
    _write_json(out_dir / "latest.json", bundle)

    # 更新 index.json 對應最新日期
    for item in index_data.get("dates", []):
        if isinstance(item, dict) and item.get("date") == latest_date:
            item["key_metrics"] = bundle["summary"]["key_metrics"]
            break
    for pt in index_data.get("history_series", []):
        if isinstance(pt, dict) and pt.get("date") == latest_date:
            pt["btc_etf_latest_m"] = bundle["summary"]["key_metrics"].get("btc_etf_latest_m")
            break
    _write_json(index_path, index_data)

    return {"status": "backfilled", "date": latest_date, "filled": filled}
