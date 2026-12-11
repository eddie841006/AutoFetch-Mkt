"""雙層資料架構的 LLM 每日精簡資料建構器（Raw Data -> Dashboard-Ready Markdown + JSON）。

將各來源的原始高頻／大體積 JSON 精煉為按領域切分、帶 YAML Frontmatter 的標準化 `.md` 數據卡與 `.json`，
同時服務兩大下游：
1. 每日 Gemini 排程（低 Token、零噪音直讀分析）
2. 未來視覺化儀表板（直接讀取 manifest.json 與各領域帶 Frontmatter 的 .md / .json）
"""

from __future__ import annotations

import json
import logging
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from autofetch_mkt.models import SourceOutput
from autofetch_mkt.utils import TAIPEI_TZ, RunTimestamp, format_size, safe_float

_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_COIN_TO_COINGECKO_ID = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "ADA": "cardano",
    "DOGE": "dogecoin",
    "BNB": "binancecoin",
    "XRP": "ripple",
    "SUI": "sui",
    "AVAX": "avalanche-2",
}


def _pct_change(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous == 0:
        return None
    return round((current - previous) / abs(previous) * 100.0, 2)


def _with_frontmatter(frontmatter: dict[str, Any], body_md: str) -> str:
    """為 Markdown 檔案加上標準 YAML Frontmatter，供儀表板前端與 LLM 直接解析。"""
    fm_yaml = yaml.safe_dump(
        frontmatter,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    ).strip()
    return f"---\n{fm_yaml}\n---\n\n{body_md.lstrip()}"


def _classify_oi_price_quadrant(
    price_chg_pct: float | None,
    oi_chg_pct: float | None,
) -> str | None:
    """依多空結構交叉研判矩陣進行價量/OI 四象限初判。"""
    if price_chg_pct is None or oi_chg_pct is None:
        return None
    if price_chg_pct >= 0 and oi_chg_pct >= 0:
        return "價漲OI升（多頭主動建倉／趨勢延續）"
    if price_chg_pct >= 0 and oi_chg_pct < 0:
        return "價漲OI降（空頭回補／軋空反彈，留意動能續航）"
    if price_chg_pct < 0 and oi_chg_pct >= 0:
        return "價跌OI升（空頭主動加倉／下行動能增強）"
    return "價跌OI降（多頭停損／去槓桿出清，留意超賣反彈）"


def _compute_crypto_risk_level(
    *,
    btc_change_24h: float | None,
    fng_value: int | None,
    total_liq_24h: float | None,
    any_depeg: bool,
) -> tuple[str, str]:
    """依客觀量化指標自動計算風險燈號（供儀表板徽章與 Gemini 簡報參考）。"""
    if any_depeg:
        return "red", "🔴 紅燈（穩定幣脫錨警示）"
    if (
        (fng_value is not None and fng_value <= 20)
        or (btc_change_24h is not None and btc_change_24h <= -4.0)
        or (total_liq_24h is not None and total_liq_24h >= 250_000_000)
    ):
        return "red", "🔴 紅燈（高壓去槓桿／極度恐懼）"
    if (
        (fng_value is not None and (fng_value <= 35 or fng_value >= 78))
        or (btc_change_24h is not None and abs(btc_change_24h) >= 2.5)
    ):
        return "yellow", "🟡 黃燈（波動加劇／情緒偏極端）"
    return "green", "🟢 綠燈（結構平穩／風險可控）"


def _find_previous_crypto_digest(
    llm_daily_base: Path,
    current_date_str: str,
) -> tuple[str | None, dict[str, Any] | None]:
    """尋找最近一份前一日（不同於今日）的 crypto_onchain_daily.json 用於計算 24h 變動率。"""
    archive_dir = llm_daily_base / "archive"
    search_roots = [archive_dir, llm_daily_base]
    candidates: list[Path] = []
    for root in search_roots:
        if not root.exists():
            continue
        candidates.extend(
            d
            for d in root.iterdir()
            if d.is_dir() and _DATE_DIR_RE.match(d.name) and d.name < current_date_str
        )
    for d in sorted(candidates, key=lambda p: p.name, reverse=True):
        candidate = d / "crypto_onchain_daily.json"
        if candidate.exists():
            try:
                return d.name, json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
    return None, None


def _parse_iso_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _extract_upcoming_events(
    pipatlas_out: SourceOutput | None,
    now_utc: datetime,
    *,
    hours_ahead: int = 48,
    only_usd: bool = False,
) -> list[dict[str, Any]]:
    if not pipatlas_out or pipatlas_out.status == "failed" or not isinstance(pipatlas_out.data, dict):
        return []
    events = pipatlas_out.data.get("events", []) or []
    end_utc = now_utc + timedelta(hours=hours_ahead)
    out: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        ccy = str(ev.get("currency", "")).upper()
        if only_usd and ccy != "USD":
            continue
        ev_dt = _parse_iso_dt(ev.get("date"))
        if ev_dt is None:
            continue
        ev_utc = ev_dt.astimezone(now_utc.tzinfo)
        if now_utc - timedelta(hours=6) <= ev_utc <= end_utc:
            out.append(
                {
                    "name": ev.get("name"),
                    "currency": ccy,
                    "impact": ev.get("impact"),
                    "time_taipei": ev_utc.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M"),
                    "time_utc": ev_utc.strftime("%Y-%m-%dT%H:%MZ"),
                    "forecast": ev.get("forecast") or None,
                    "previous": ev.get("previous") or None,
                    "url": ev.get("url"),
                }
            )
    return out


def _fmt_num(val: float | None, *, prefix: str = "", suffix: str = "", digits: int = 2) -> str:
    if val is None:
        return "N/A"
    if abs(val) >= 1e12:
        return f"{prefix}{val / 1e12:.2f}T{suffix}"
    if abs(val) >= 1e9:
        return f"{prefix}{val / 1e9:.2f}B{suffix}"
    if abs(val) >= 1e6:
        return f"{prefix}{val / 1e6:.2f}M{suffix}"
    if abs(val) >= 1e3:
        return f"{prefix}{val:,.{digits}f}{suffix}"
    return f"{prefix}{val:.{digits}f}{suffix}"


def _build_crypto_onchain_digest(
    outputs: dict[str, SourceOutput],
    ts: RunTimestamp,
    focus_coins: list[str],
    prev_date: str | None,
    prev_digest: dict[str, Any] | None,
) -> dict[str, Any]:
    """建構對齊《區塊鏈與加密市場每日情報收集規格書》模組 A–D 的高密度精簡 JSON。"""
    binance = outputs.get("binance_spot")
    coingecko = outputs.get("coingecko")
    okx = outputs.get("okx")
    hyperliquid = outputs.get("hyperliquid")
    bybit = outputs.get("bybit")
    coinboss = outputs.get("coinboss")
    deribit = outputs.get("deribit")
    defillama = outputs.get("defillama")
    fear_greed = outputs.get("fear_greed")
    farside_etf = outputs.get("farside_etf")
    mempool = outputs.get("mempool")
    blockscout = outputs.get("blockscout")
    pipatlas = outputs.get("pipatlas")

    # 建立各來源快查表
    binance_map: dict[str, dict[str, Any]] = {}
    if binance and isinstance(binance.data, dict):
        for row in binance.data.get("tickers_24hr", []) or []:
            sym = str(row.get("symbol", "")).upper()
            if sym.endswith("USDT"):
                binance_map[sym[:-4]] = row

    cg_map: dict[str, dict[str, Any]] = {}
    cg_global: dict[str, Any] | None = None
    if coingecko and isinstance(coingecko.data, dict):
        cg_global = coingecko.data.get("global")
        for row in coingecko.data.get("markets", []) or []:
            cg_map[str(row.get("symbol", "")).upper()] = row
            cg_map[str(row.get("id", "")).lower()] = row

    okx_map: dict[str, dict[str, Any]] = {}
    if okx and isinstance(okx.data, dict):
        for inst_id, row in (okx.data.get("instruments") or {}).items():
            okx_map[inst_id.split("-")[0].upper()] = row

    hl_map: dict[str, dict[str, Any]] = {}
    if hyperliquid and isinstance(hyperliquid.data, dict):
        for row in hyperliquid.data.get("perpetuals", []) or []:
            hl_map[str(row.get("coin", "")).upper()] = row

    bybit_map: dict[str, dict[str, Any]] = {}
    bybit_oi_hist: dict[str, dict[str, Any]] = {}
    if bybit and isinstance(bybit.data, dict):
        for row in bybit.data.get("tickers", []) or []:
            sym = str(row.get("symbol", "")).upper()
            if sym.endswith("USDT"):
                bybit_map[sym[:-4]] = row
        for sym, row in (bybit.data.get("oi_history_24h") or {}).items():
            s = str(sym).upper()
            if s.endswith("USDT"):
                bybit_oi_hist[s[:-4]] = row

    cb_oi = (coinboss.data.get("open_interest") or {}) if (coinboss and isinstance(coinboss.data, dict)) else {}
    cb_fund = (coinboss.data.get("funding") or {}) if (coinboss and isinstance(coinboss.data, dict)) else {}
    cb_liq = (coinboss.data.get("liquidations") or {}) if (coinboss and isinstance(coinboss.data, dict)) else {}
    deribit_ccys = (deribit.data.get("currencies") or {}) if (deribit and isinstance(deribit.data, dict)) else {}

    prev_coins = (
        (prev_digest.get("module_a_market_derivatives") or {}).get("coins", {})
        if isinstance(prev_digest, dict)
        else {}
    )

    # ===== 模組 A：五大監控幣種微觀結構與衍生品 =====
    coins_digest: dict[str, Any] = {}
    total_liq_24h_usd = 0.0
    total_liq_24h_long = 0.0
    total_liq_24h_short = 0.0

    for coin in [c.upper() for c in focus_coins]:
        bn = binance_map.get(coin)
        cg = cg_map.get(coin) or cg_map.get(_COIN_TO_COINGECKO_ID.get(coin, ""))
        ox = okx_map.get(coin) or {}
        hl = hl_map.get(coin) or {}
        bb = bybit_map.get(coin) or {}

        spot_price = (bn or {}).get("last_price") or (cg or {}).get("current_price")
        price_chg_24h = (bn or {}).get("price_change_pct")
        if price_chg_24h is None and cg:
            price_chg_24h = safe_float(cg.get("price_change_pct_24h"))
        vol_24h_usd = (bn or {}).get("quote_volume") or (cg or {}).get("total_volume")
        price_source = "binance_spot" if bn else ("coingecko" if cg else None)

        # 全網 OI（優先 CoinBoss 21–22 交易所彙總）
        oi_node = cb_oi.get(coin) if isinstance(cb_oi.get(coin), dict) else {}
        oi_usd = safe_float(oi_node.get("total_usd"))
        oi_exchanges = oi_node.get("n_exchanges")
        oi_source = "coinboss" if oi_usd is not None else None
        if oi_usd is None and ox.get("open_interest"):
            oi_usd = safe_float(ox["open_interest"].get("oi_usd"))
            oi_source = "okx_only"

        # 優化 A：優先用跨日全網快照差值；若首日無前日快照，自動回退至 OKX / Bybit 1H OI 歷史
        prev_oi = safe_float((prev_coins.get(coin) or {}).get("open_interest_usd"))
        oi_chg_24h_pct = _pct_change(oi_usd, prev_oi)
        oi_chg_source: str | None = "coinboss_24h_snapshot" if oi_chg_24h_pct is not None else None

        okx_oi_chg = safe_float((ox.get("oi_24h_history") or {}).get("oi_change_24h_pct"))
        bybit_oi_chg = safe_float((bybit_oi_hist.get(coin) or {}).get("oi_change_24h_pct"))

        if oi_chg_24h_pct is None and okx_oi_chg is not None:
            oi_chg_24h_pct = okx_oi_chg
            oi_chg_source = "okx_1h_history"
        elif oi_chg_24h_pct is None and bybit_oi_chg is not None:
            oi_chg_24h_pct = bybit_oi_chg
            oi_chg_source = "bybit_1h_history"

        # 8h 資金費率
        fund_node = cb_fund.get(coin) if isinstance(cb_fund.get(coin), dict) else {}
        oi_weighted_8h_frac = safe_float(fund_node.get("oi_weighted_8h"))
        avg_8h_frac = safe_float(fund_node.get("avg_8h"))
        okx_fund_frac = safe_float((ox.get("funding") or {}).get("funding_rate"))
        bybit_fund_frac = safe_float(bb.get("funding_rate"))
        hl_fund_1h_frac = safe_float(hl.get("funding_rate"))

        primary_funding_8h_pct = (
            round(oi_weighted_8h_frac * 100.0, 5)
            if oi_weighted_8h_frac is not None
            else (round(okx_fund_frac * 100.0, 5) if okx_fund_frac is not None else None)
        )
        funding_change_24h_bps = safe_float((ox.get("funding_history") or {}).get("change_24h_bps"))
        funding_apr_pct = safe_float(fund_node.get("apr_pct"))

        # 永續 vs 現貨基差（bps）：正值為期貨溢價，負值為期貨貼水
        perp_px = safe_float((ox.get("ticker") or {}).get("last")) or safe_float(hl.get("mark_px"))
        perp_spot_basis_bps = (
            round((perp_px - spot_price) / spot_price * 10000.0, 2)
            if perp_px is not None and spot_price is not None and spot_price > 0
            else None
        )

        # 24h 爆倉（CoinBoss 全網）
        liq_node = cb_liq.get(coin) if isinstance(cb_liq.get(coin), dict) else {}
        liq_24h = (liq_node.get("windows") or {}).get("24h") if isinstance(liq_node.get("windows"), dict) else None
        liq_summary = None
        if isinstance(liq_24h, dict):
            l_long = safe_float(liq_24h.get("long_usd")) or 0.0
            l_short = safe_float(liq_24h.get("short_usd")) or 0.0
            l_total = safe_float(liq_24h.get("total_usd")) or (l_long + l_short)
            total_liq_24h_long += l_long
            total_liq_24h_short += l_short
            total_liq_24h_usd += l_total
            liq_summary = {
                "total_usd": round(l_total, 2),
                "long_usd": round(l_long, 2),
                "short_usd": round(l_short, 2),
                "long_pct": safe_float(liq_24h.get("long_pct")),
                "max_single_order_usd": safe_float((liq_24h.get("max_order") or {}).get("value_usd")),
                "source": "coinboss",
            }

        ls_ratio = ox.get("long_short_account_ratio")

        opt_summary = None
        if coin in deribit_ccys and isinstance(deribit_ccys[coin], dict):
            opt_summary = {
                "index_price_usd": deribit_ccys[coin].get("index_price_usd"),
                **(deribit_ccys[coin].get("stats") or {}),
                "source": "deribit",
            }

        coins_digest[coin] = {
            "spot_price_usd": spot_price,
            "change_24h_pct": round(price_chg_24h, 2) if price_chg_24h is not None else None,
            "volume_24h_usd": round(vol_24h_usd, 2) if vol_24h_usd is not None else None,
            "price_source": price_source,
            "funding_rate_8h_pct": primary_funding_8h_pct,
            "funding_change_24h_bps": funding_change_24h_bps,
            "funding_apr_pct": round(funding_apr_pct, 2) if funding_apr_pct is not None else None,
            "perp_spot_basis_bps": perp_spot_basis_bps,
            "funding_breakdown_8h_pct": {
                "coinboss_oi_weighted": round(oi_weighted_8h_frac * 100.0, 5) if oi_weighted_8h_frac is not None else None,
                "coinboss_avg": round(avg_8h_frac * 100.0, 5) if avg_8h_frac is not None else None,
                "okx": round(okx_fund_frac * 100.0, 5) if okx_fund_frac is not None else None,
                "bybit": round(bybit_fund_frac * 100.0, 5) if bybit_fund_frac is not None else None,
                "hyperliquid_8h_equiv": round(hl_fund_1h_frac * 8.0 * 100.0, 5) if hl_fund_1h_frac is not None else None,
            },
            "open_interest_usd": round(oi_usd, 2) if oi_usd is not None else None,
            "oi_exchanges_count": oi_exchanges,
            "oi_source": oi_source,
            "oi_change_24h_pct": oi_chg_24h_pct,
            "oi_change_24h_source": oi_chg_source,
            "oi_change_24h_breakdown": {
                "okx_1h_history": okx_oi_chg,
                "bybit_1h_history": bybit_oi_chg,
            },
            "liquidations_24h": liq_summary,
            "okx_long_short_account_ratio": ls_ratio,
            "deribit_options": opt_summary,
            "oi_price_quadrant": _classify_oi_price_quadrant(price_chg_24h, oi_chg_24h_pct),
            "needs_web_search": [
                "spot_vs_perp_cvd",
                "liquidation_heatmap_levels",
                *(["oi_change_24h_pct"] if oi_chg_24h_pct is None else []),
            ],
        }

    # ===== 模組 B：機構資金、ETF 流量與流動性 =====
    fng_data = fear_greed.data if (fear_greed and isinstance(fear_greed.data, dict)) else None
    dl_data = defillama.data if (defillama and isinstance(defillama.data, dict)) else {}

    stable_mcap = safe_float(dl_data.get("total_stablecoins_mcap_usd"))
    prev_stable_mcap = safe_float(
        ((prev_digest or {}).get("module_b_institutional_liquidity") or {})
        .get("stablecoins", {})
        .get("total_mcap_usd")
    )
    stable_checks = dl_data.get("focus_stablecoin_checks") or []
    any_depeg = any(bool(s.get("is_depegged")) for s in stable_checks)

    # 優化 C：整合 Farside 美國 BTC / ETH 現貨 ETF 每日發行商明細
    etf_block: dict[str, Any]
    if farside_etf and farside_etf.status != "failed" and isinstance(farside_etf.data, dict):
        flows = farside_etf.data.get("etf_flows") or {}
        etf_block = {
            "status": "available",
            "source": "farside_etf",
            "unit": "USD_millions",
            "BTC": flows.get("BTC"),
            "ETH": flows.get("ETH"),
        }
    else:
        etf_block = {
            "status": "needs_web_search",
            "suggested_sources": ["Farside Investors", "SoSoValue"],
            "note": "Farside 抓取失敗或未啟用，請透過網頁搜尋補齊美國 BTC / ETH 現貨 ETF 淨流量",
        }

    # ===== 模組 C：重點公鏈 24h / 7d TVL 與協議費用 =====
    prev_chains_list = (
        ((prev_digest or {}).get("module_c_onchain_defi") or {}).get("focus_chains_tvl") or []
    )
    prev_chains_map = {
        str(c.get("name", "")).lower(): safe_float(c.get("tvl_usd") or c.get("tvl"))
        for c in prev_chains_list
        if isinstance(c, dict)
    }
    focus_chains_digest: list[dict[str, Any]] = []
    for c in dl_data.get("focus_chains_tvl") or []:
        cname = str(c.get("name", ""))
        tvl = safe_float(c.get("tvl"))
        # 優化 A：優先用 DefiLlama 歷史日線直接計算的 24h / 7d 變動率，備援前日快照
        chg_24h = safe_float(c.get("tvl_change_24h_pct"))
        if chg_24h is None:
            chg_24h = _pct_change(tvl, prev_chains_map.get(cname.lower()))
        focus_chains_digest.append(
            {
                "name": cname,
                "tvl_usd": round(tvl, 2) if tvl is not None else None,
                "tvl_change_24h_pct": chg_24h,
                "tvl_change_7d_pct": safe_float(c.get("tvl_change_7d_pct")),
            }
        )

    # ===== 模組 D：未來 48h 美國總經事件 =====
    us_macro_48h = _extract_upcoming_events(pipatlas, ts.utc_dt, hours_ahead=48, only_usd=True)

    # 自動計算客觀風險燈號（供儀表板與簡報使用）
    btc_chg = (coins_digest.get("BTC") or {}).get("change_24h_pct")
    fng_val = ((fng_data or {}).get("latest") or {}).get("value")
    risk_level, risk_label = _compute_crypto_risk_level(
        btc_change_24h=btc_chg,
        fng_value=fng_val,
        total_liq_24h=total_liq_24h_usd or None,
        any_depeg=any_depeg,
    )

    return {
        "schema_version": "1.1",
        "domain": "crypto_onchain",
        "date_taipei": ts.taipei_dt.strftime("%Y-%m-%d"),
        "generated_at_utc": ts.utc_iso,
        "generated_at_taipei": ts.taipei_iso,
        "comparison_baseline_date": prev_date,
        "risk_level": risk_level,
        "risk_label": risk_label,
        "module_a_market_derivatives": {
            "focus_coins": focus_coins,
            "tracked_5coins_liq_24h_usd": {
                "total_usd": round(total_liq_24h_usd, 2) if total_liq_24h_usd else None,
                "long_usd": round(total_liq_24h_long, 2) if total_liq_24h_long else None,
                "short_usd": round(total_liq_24h_short, 2) if total_liq_24h_short else None,
                "source": "coinboss",
            },
            "coins": coins_digest,
        },
        "module_b_institutional_liquidity": {
            "fear_and_greed": {
                "latest": (fng_data or {}).get("latest"),
                "change_1d": (fng_data or {}).get("change_1d"),
                "history_7d": (fng_data or {}).get("history"),
                "source": "alternative.me",
            },
            "global_market": {
                **(cg_global or {}),
                "source": "coingecko",
            },
            "stablecoins": {
                "total_mcap_usd": stable_mcap,
                "change_24h_usd": round(stable_mcap - prev_stable_mcap, 2)
                if stable_mcap is not None and prev_stable_mcap is not None
                else None,
                "change_24h_pct": _pct_change(stable_mcap, prev_stable_mcap),
                "any_depeg_alert": any_depeg,
                "focus_checks": stable_checks,
                "source": "defillama",
            },
            "us_spot_etf_flows": etf_block,
        },
        "module_c_onchain_defi": {
            "focus_chains_tvl": focus_chains_digest,
            "total_defi_tvl_usd": dl_data.get("total_chains_tvl_usd"),
            "total_protocol_fees_24h_usd": dl_data.get("total_protocol_fees_24h_usd"),
            "top_protocol_fees_24h": (dl_data.get("top_protocol_fees") or [])[:10],
            "protocol_tvls": dl_data.get("protocol_tvls") or {},
            "btc_onchain_mempool": mempool.data if (mempool and isinstance(mempool.data, dict)) else None,
            "eth_onchain_blockscout": (
                (blockscout.data.get("chains") or {}).get("ethereum")
                if (blockscout and isinstance(blockscout.data, dict))
                else None
            ),
            "whale_and_exchange_flows": {
                "status": "needs_web_search",
                "suggested_sources": ["Lookonchain", "Arkham", "CryptoQuant"],
                "note": "請透過網頁搜尋補齊近 24h 交易所淨流入／流出與聰明錢／巨鯨大額異動",
            },
        },
        "module_d_events_catalysts": {
            "upcoming_us_macro_48h": us_macro_48h,
            "macro_calendar_source": "pipatlas (ForexFactory public feed，僅供參考)",
            "security_unlocks_news": {
                "status": "needs_web_search",
                "suggested_sources": ["The Block", "CoinDesk", "Wu Blockchain", "Tokenomist"],
                "note": "請透過網頁搜尋補齊近 24h 資安／黑天鵝、未來 7 日單次解鎖 >1.5% 代幣、五大幣種催化劑與監管新聞",
            },
        },
    }


def _render_crypto_markdown(digest: dict[str, Any]) -> str:
    """將 crypto_onchain_daily.json 轉成帶 YAML Frontmatter 的儀表板＆LLM 共用 Markdown 數據卡。"""
    mod_a = digest["module_a_market_derivatives"]
    mod_b = digest["module_b_institutional_liquidity"]
    mod_c = digest["module_c_onchain_defi"]
    mod_d = digest["module_d_events_catalysts"]

    btc_node = mod_a["coins"].get("BTC") or {}
    fng_latest = (mod_b.get("fear_and_greed") or {}).get("latest") or {}
    etf_node = mod_b.get("us_spot_etf_flows") or {}
    btc_etf_latest = ((etf_node.get("BTC") or {}).get("latest") or {}) if etf_node.get("status") == "available" else {}
    eth_etf_latest = ((etf_node.get("ETH") or {}).get("latest") or {}) if etf_node.get("status") == "available" else {}

    frontmatter = {
        "schema_version": "1.1",
        "report_type": "daily_data_card",
        "domain": "crypto_onchain",
        "title": "區塊鏈與衍生品每日精簡數據卡",
        "date": digest["date_taipei"],
        "generated_at_taipei": digest["generated_at_taipei"],
        "generated_at_utc": digest["generated_at_utc"],
        "risk_level": digest["risk_level"],
        "risk_label": digest["risk_label"],
        "key_metrics": {
            "btc_price_usd": btc_node.get("spot_price_usd"),
            "btc_change_24h_pct": btc_node.get("change_24h_pct"),
            "btc_oi_change_24h_pct": btc_node.get("oi_change_24h_pct"),
            "fear_greed_index": fng_latest.get("value"),
            "btc_dominance_pct": (mod_b.get("global_market") or {}).get("btc_dominance_pct"),
            "btc_etf_latest_date": btc_etf_latest.get("date"),
            "btc_etf_latest_m": btc_etf_latest.get("total_net_flow_m"),
            "eth_etf_latest_m": eth_etf_latest.get("total_net_flow_m"),
            "stablecoin_depeg_alert": (mod_b.get("stablecoins") or {}).get("any_depeg_alert"),
        },
    }

    lines: list[str] = [
        f"# 區塊鏈與衍生品每日精簡數據卡（{digest['date_taipei']}）",
        "",
        f"- **風險燈號**：{digest['risk_label']}",
        f"- **產出時間（台北）**：`{digest['generated_at_taipei']}`｜**UTC**：`{digest['generated_at_utc']}`",
        "",
        "## 模組 A：監控幣種微觀結構與衍生品",
        "",
        "| 幣種 | 現貨價 (USD) | 24h 漲跌 | 8h 資費 (OI加權) | 24h 資費變化 | 永續基差 | 全網 OI | 24h OI 變動 | 24h 爆倉 (多/空) | OKX 多空比 | 結構初判 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    for coin, c in mod_a["coins"].items():
        price_str = _fmt_num(c.get("spot_price_usd"), prefix="$", digits=4 if (c.get("spot_price_usd") or 0) < 10 else 2)
        chg_str = f"{c['change_24h_pct']:+.2f}%" if c.get("change_24h_pct") is not None else "N/A"
        fund_str = f"{c['funding_rate_8h_pct']:+.4f}%" if c.get("funding_rate_8h_pct") is not None else "N/A"
        f_chg_str = f"{c['funding_change_24h_bps']:+.2f} bps" if c.get("funding_change_24h_bps") is not None else "N/A"
        basis_str = f"{c['perp_spot_basis_bps']:+.1f} bps" if c.get("perp_spot_basis_bps") is not None else "N/A"
        oi_str = _fmt_num(c.get("open_interest_usd"), prefix="$")
        if c.get("oi_change_24h_pct") is not None:
            src_tag = "OKX" if c.get("oi_change_24h_source") == "okx_1h_history" else (
                "Bybit" if c.get("oi_change_24h_source") == "bybit_1h_history" else "全網"
            )
            oi_chg = f"{c['oi_change_24h_pct']:+.2f}% ({src_tag})"
        else:
            oi_chg = "N/A"
        liq = c.get("liquidations_24h")
        if liq:
            liq_str = f"{_fmt_num(liq['total_usd'], prefix='$')} ({_fmt_num(liq['long_usd'], prefix='$')}/{_fmt_num(liq['short_usd'], prefix='$')})"
        else:
            liq_str = "N/A"
        ls = c.get("okx_long_short_account_ratio") or {}
        if ls.get("latest") is not None and ls.get("ratio_24h_ago") is not None:
            ls_str = f"{ls['latest']:.2f} ({ls['ratio_24h_ago']:.2f})"
        elif ls.get("latest") is not None:
            ls_str = f"{ls['latest']:.2f}"
        else:
            ls_str = "N/A"
        quad = c.get("oi_price_quadrant") or "待補 CVD"
        lines.append(
            f"| **{coin}** | {price_str} | {chg_str} | {fund_str} | {f_chg_str} | {basis_str} | {oi_str} | {oi_chg} | {liq_str} | {ls_str} | {quad} |"
        )

    opt_lines = []
    for coin in ("BTC", "ETH"):
        opt = (mod_a["coins"].get(coin) or {}).get("deribit_options")
        if opt:
            opt_lines.append(
                f"- **{coin} Deribit 選擇權**：Call OI `{opt.get('total_call_oi')}` / Put OI `{opt.get('total_put_oi')}`，"
                f"Put/Call OI 比 `{opt.get('put_call_oi_ratio')}`，24h 成交量 `{opt.get('total_volume_24h')}`"
            )
    if opt_lines:
        lines.extend(["", "### Deribit 加密選擇權結構", *opt_lines])

    # 模組 B：ETF + 情緒 + 穩定幣
    fng_chg = (mod_b.get("fear_and_greed") or {}).get("change_1d")
    gm = mod_b.get("global_market") or {}
    st = mod_b.get("stablecoins") or {}
    st_chg_str = (
        f"{_fmt_num(st.get('change_24h_usd'), prefix='$')} / {st['change_24h_pct']:+.2f}%"
        if st.get("change_24h_usd") is not None and st.get("change_24h_pct") is not None
        else "首日無基準"
    )

    lines.extend(["", "## 模組 B：機構 ETF 資金流、情緒與穩定幣", ""])

    # 美國現貨 ETF 表格（優化 C）
    if etf_node.get("status") == "available":
        for asset_key in ("BTC", "ETH"):
            asset_etf = etf_node.get(asset_key) or {}
            latest_s = asset_etf.get("latest") or {}
            if latest_s:
                tot = latest_s.get("total_net_flow_m")
                tot_str = f"{tot:+.1f}M" if tot is not None else "N/A"
                sum5 = asset_etf.get("sum_last_5_sessions_m")
                sum5_str = f"{sum5:+.1f}M" if sum5 is not None else "N/A"
                cum = asset_etf.get("cumulative_total_m")
                cum_str = f"{cum:,.1f}M" if cum is not None else "N/A"
                # 挑選當日變動最大的前 4 家發行商
                issuer_items = [
                    (k, v) for k, v in (latest_s.get("by_issuer_m") or {}).items() if v is not None and v != 0
                ]
                issuer_items.sort(key=lambda x: abs(x[1]), reverse=True)
                top_issuers = "、".join(f"{k} `{v:+.1f}M`" for k, v in issuer_items[:4]) or "無顯著變動"
                pending = latest_s.get("pending_issuers") or []
                pending_str = f"（尚未公布：{', '.join(pending)}）" if pending else ""
                lines.append(
                    f"- **美國 {asset_key} 現貨 ETF（Farside, {latest_s.get('date')}）**："
                    f"單日淨流量 **`${tot_str}`**｜近 5 日累計 `${sum5_str}`｜歷史累計 `${cum_str}`"
                    f"｜主要發行商：{top_issuers}{pending_str}"
                )
    else:
        lines.append("- **美國 BTC / ETH 現貨 ETF**：[尚未取得 Farside 數據，請由網頁補強]")

    lines.extend(
        [
            f"- **恐懼貪婪指數（Alternative.me）**：`{fng_latest.get('value', 'N/A')}`（{fng_latest.get('classification', 'N/A')}，較昨日 `{fng_chg:+d}`）"
            if fng_chg is not None
            else f"- **恐懼貪婪指數（Alternative.me）**：`{fng_latest.get('value', 'N/A')}`（{fng_latest.get('classification', 'N/A')}）",
            f"- **全網市值與市佔（CoinGecko）**：總市值 `{_fmt_num(gm.get('total_market_cap_usd'), prefix='$')}`"
            f"（24h `{gm.get('market_cap_change_pct_24h_usd'):+.2f}%`）、BTC.D `{gm.get('btc_dominance_pct')}%`、ETH.D `{gm.get('eth_dominance_pct')}%`"
            if gm.get("market_cap_change_pct_24h_usd") is not None
            else f"- **全網市值與市佔（CoinGecko）**：總市值 `{_fmt_num(gm.get('total_market_cap_usd'), prefix='$')}`、BTC.D `{gm.get('btc_dominance_pct')}%`",
            f"- **穩定幣總市值（DefiLlama）**：`{_fmt_num(st.get('total_mcap_usd'), prefix='$')}`"
            f"（24h 變化：`{st_chg_str}`，脫錨警示：`{'有異常！' if st.get('any_depeg_alert') else '正常無脫錨'}`）",
        ]
    )
    for sc in st.get("focus_checks") or []:
        p_val = safe_float(sc.get("price"))
        p_str = f"${p_val:.4f}" if p_val is not None else "N/A"
        bps = sc.get("depeg_bps")
        bps_str = f"{bps:+.2f} bps" if bps is not None else "N/A"
        lines.append(
            f"  - `{sc.get('symbol')}`：價格 `{p_str}`（偏離 `{bps_str}`），市值 `{_fmt_num(sc.get('circulating_usd'), prefix='$')}`"
        )

    # 模組 C
    lines.extend(["", "## 模組 C：重點公鏈 TVL、協議費用與鏈上指標", ""])
    lines.append("| 公鏈 | TVL (USD) | 24h 變動 | 7d 變動 |")
    lines.append("|---|---:|---:|---:|")
    for ch in mod_c.get("focus_chains_tvl") or []:
        c24 = f"{ch['tvl_change_24h_pct']:+.2f}%" if ch.get("tvl_change_24h_pct") is not None else "N/A"
        c7d = f"{ch['tvl_change_7d_pct']:+.2f}%" if ch.get("tvl_change_7d_pct") is not None else "N/A"
        lines.append(f"| {ch.get('name')} | {_fmt_num(ch.get('tvl_usd'), prefix='$')} | {c24} | {c7d} |")

    top_fees = mod_c.get("top_protocol_fees_24h") or []
    if top_fees:
        lines.extend(["", "### 24h 協議費用排行 Top 8（DefiLlama）", ""])
        for p in top_fees[:8]:
            c1d = f"（1d `{p['change_1d_pct']:+.1f}%`）" if p.get("change_1d_pct") is not None else ""
            lines.append(f"- **{p.get('name')}**（{p.get('category')}）：`{_fmt_num(p.get('fees_24h_usd'), prefix='$')}`{c1d}")

    mp = mod_c.get("btc_onchain_mempool") or {}
    if mp:
        fees = mp.get("recommended_fees") or {}
        diff = mp.get("difficulty_adjustment") or {}
        diff_chg = safe_float(diff.get("difficultyChange"))
        diff_str = f"，下次難度預估 `{diff_chg:+.2f}%`（剩 `{diff.get('remainingBlocks')}` 塊）" if diff_chg is not None else ""
        lines.append(
            f"- **BTC 鏈上（mempool.space）**：高度 `{mp.get('tip_height')}`、推薦費率最快 `{fees.get('fastestFee')}` / 半小時 `{fees.get('halfHourFee')}` sat/vB{diff_str}"
        )
    eth_bs = mod_c.get("eth_onchain_blockscout") or {}
    if eth_bs:
        gas = eth_bs.get("gas_prices") or {}
        lines.append(
            f"- **ETH 鏈上（Blockscout）**：當日交易數 `{eth_bs.get('transactions_today')}`、平均 Gas `{gas.get('average')}` Gwei"
        )

    # 模組 D
    lines.extend(["", "## 模組 D：未來 48 小時美國關鍵總經事件（PipAtlas）", ""])
    us_events = mod_d.get("upcoming_us_macro_48h") or []
    if us_events:
        for ev in us_events:
            lines.append(
                f"- `{ev['time_taipei']} (台北)` [{ev['impact']}] **{ev['name']}**（預測：{ev.get('forecast') or '-'} / 前值：{ev.get('previous') or '-'}）"
            )
    else:
        lines.append("- 未來 48 小時無篩選到美國高／中衝擊排程事件（建議搭配網頁複查）。")

    lines.extend(
        [
            "",
            "## 需由 Gemini 網頁搜尋補強之缺口清單",
            "",
            "1. **模組 A**：現貨／合約 CVD 趨勢與背離、全網關鍵清算熱區價位（Coinalyze / CoinGlass）。",
            "2. **模組 B**：若上方 Farside ETF 標示部分發行商尚未公布（如 IBIT / ETHA），可選擇性複查 SoSoValue 補齊。",
            "3. **模組 C**：五大幣種交易所淨流入／流出、Lookonchain / Arkham 巨鯨與聰明錢大額異動。",
            "4. **模組 D**：近 24h 資安／黑天鵝、未來 7 日單次解鎖 >1.5% 代幣（Tokenomist）、監控標的催化與重大監管新聞。",
        ]
    )
    return _with_frontmatter(frontmatter, "\n".join(lines) + "\n")


def _build_equities_tw_digest(
    outputs: dict[str, SourceOutput],
    ts: RunTimestamp,
) -> dict[str, Any]:
    """建構台股精簡每日摘要。"""
    twse = outputs.get("twse")
    finmind = outputs.get("finmind")

    inst_summary: dict[str, Any] = {}
    if finmind and isinstance(finmind.data, dict):
        inst_ds = (finmind.data.get("datasets") or {}).get("TaiwanStockInstitutionalInvestorsBuySell") or {}
        for sid, rows in inst_ds.items():
            if not rows:
                continue
            latest_date = max((str(r.get("date", "")) for r in rows if isinstance(r, dict)), default="")
            day_rows = [r for r in rows if isinstance(r, dict) and r.get("date") == latest_date]
            net_by_investor: dict[str, int] = {}
            for r in day_rows:
                name = str(r.get("name", "unknown"))
                net = int(r.get("buy", 0) or 0) - int(r.get("sell", 0) or 0)
                net_by_investor[name] = net_by_investor.get(name, 0) + net
            inst_summary[sid] = {"date": latest_date, "net_shares_by_investor": net_by_investor}

    return {
        "schema_version": "1.1",
        "domain": "equities_tw",
        "date_taipei": ts.taipei_dt.strftime("%Y-%m-%d"),
        "generated_at_utc": ts.utc_iso,
        "generated_at_taipei": ts.taipei_iso,
        "twse_market_date": (twse.data or {}).get("market_date") if (twse and isinstance(twse.data, dict)) else None,
        "twse_watchlist": (twse.data or {}).get("stocks", []) if (twse and isinstance(twse.data, dict)) else [],
        "finmind_latest_institutional": inst_summary,
    }


def _render_equities_tw_markdown(digest: dict[str, Any]) -> str:
    """產出帶 YAML Frontmatter 的台股每日精簡數據卡 Markdown。"""
    stocks = digest.get("twse_watchlist") or []
    tsmc = next((s for s in stocks if s.get("code") == "2330"), {})

    frontmatter = {
        "schema_version": "1.1",
        "report_type": "daily_data_card",
        "domain": "equities_tw",
        "title": "台股每日重點標的與籌碼數據卡",
        "date": digest["date_taipei"],
        "twse_market_date": digest.get("twse_market_date"),
        "generated_at_taipei": digest["generated_at_taipei"],
        "generated_at_utc": digest["generated_at_utc"],
        "key_metrics": {
            "tracked_count": len(stocks),
            "tsmc_2330_close": tsmc.get("close"),
            "tsmc_2330_change": tsmc.get("change"),
        },
    }

    lines: list[str] = [
        f"# 台股每日重點標的與籌碼數據卡（{digest['date_taipei']}）",
        "",
        f"- **證交所資料交易日**：`{digest.get('twse_market_date') or 'N/A'}`｜**產出時間（台北）**：`{digest['generated_at_taipei']}`",
        "",
        "## TWSE 追蹤標的收盤與估值（STOCK_DAY_ALL + BWIBBU_ALL）",
        "",
        "| 代號 | 名稱 | 收盤價 | 漲跌 | 成交張數 | 本益比 (PE) | 股價淨值比 (PB) | 殖利率 (%) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    if stocks:
        for s in stocks:
            vol_lots = round((s.get("trade_volume") or 0) / 1000) if s.get("trade_volume") is not None else None
            chg = f"{s['change']:+.2f}" if s.get("change") is not None else "N/A"
            pe = f"{s['pe_ratio']:.2f}" if s.get("pe_ratio") is not None else "-"
            pb = f"{s['pb_ratio']:.2f}" if s.get("pb_ratio") is not None else "-"
            dy = f"{s['dividend_yield']:.2f}%" if s.get("dividend_yield") is not None else "-"
            close_s = f"{s['close']:.2f}" if s.get("close") is not None else "N/A"
            lots_s = f"{vol_lots:,}" if vol_lots is not None else "N/A"
            lines.append(f"| **{s.get('code')}** | {s.get('name')} | {close_s} | {chg} | {lots_s} | {pe} | {pb} | {dy} |")
    else:
        lines.append("| - | 尚無 TWSE 追蹤股資料 | - | - | - | - | - | - |")

    inst = digest.get("finmind_latest_institutional") or {}
    lines.extend(["", "## FinMind 三大法人最新買賣超（單位：張）", ""])
    if inst:
        lines.append("| 代號 | 日期 | 外資 (Foreign) | 投信 (Investment Trust) | 自營商合計 (Dealer) |")
        lines.append("|---|---|---:|---:|---:|")
        for sid, info in inst.items():
            net_map = info.get("net_shares_by_investor") or {}
            foreign = round((net_map.get("Foreign_Investor", 0) + net_map.get("Foreign_Dealer_Self", 0)) / 1000)
            trust = round(net_map.get("Investment_Trust", 0) / 1000)
            dealer = round((net_map.get("Dealer_self", 0) + net_map.get("Dealer_Hedging", 0)) / 1000)
            lines.append(f"| **{sid}** | {info.get('date')} | {foreign:+,} | {trust:+,} | {dealer:+,} |")
    else:
        lines.append("- 本次未包含 FinMind 三大法人籌碼資料。")

    return _with_frontmatter(frontmatter, "\n".join(lines) + "\n")


def _build_macro_us_fx_digest(
    outputs: dict[str, SourceOutput],
    ts: RunTimestamp,
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """建構美股衍生品、總經與外匯精簡每日摘要（支援來源欄位級增量合併，避免共用 pipatlas 洗掉其他欄位）。"""
    prev = existing or {}
    cboe = outputs.get("cboe")
    sec = outputs.get("sec_edgar")
    fx = outputs.get("frankfurter")
    wb = outputs.get("worldbank")
    cot = outputs.get("cftc_cot")
    duka = outputs.get("dukascopy")
    pip = outputs.get("pipatlas")

    if cboe and isinstance(cboe.data, dict):
        cboe_summary: dict[str, Any] = {}
        for sym, chain in (cboe.data.get("chains") or {}).items():
            if isinstance(chain, dict):
                cboe_summary[sym] = {
                    "quote_timestamp": chain.get("quote_timestamp"),
                    "current_price": chain.get("current_price"),
                    "iv30": chain.get("iv30"),
                    "full_chain_stats": chain.get("full_chain_stats"),
                }
    else:
        cboe_summary = prev.get("cboe_options_sentiment") or {}

    if wb and isinstance(wb.data, dict):
        wb_latest: dict[str, dict[str, Any]] = {}
        for country, ind_map in (wb.data.get("series") or {}).items():
            wb_latest[country] = {
                ind: {
                    "name": info.get("indicator_name"),
                    "latest": info.get("latest_valid"),
                }
                for ind, info in (ind_map or {}).items()
                if isinstance(info, dict)
            }
    else:
        wb_latest = prev.get("worldbank_latest") or {}

    sec_filings = (
        (sec.data or {}).get("companies", [])
        if (sec and isinstance(sec.data, dict))
        else (prev.get("sec_recent_filings") or [])
    )
    ecb_fx = (
        fx.data
        if (fx and isinstance(fx.data, dict))
        else prev.get("ecb_fx_rates")
    )
    duka_summary = (
        (duka.data or {}).get("hourly_tick_summaries")
        if (duka and isinstance(duka.data, dict))
        else prev.get("dukascopy_fx_latest_hour")
    )
    cot_reports = (
        (cot.data or {}).get("reports")
        if (cot and isinstance(cot.data, dict))
        else prev.get("cftc_cot_latest")
    )
    upcoming_global = (
        _extract_upcoming_events(pip, ts.utc_dt, hours_ahead=48, only_usd=False)
        if (pip and pip.status != "failed")
        else (prev.get("upcoming_global_macro_48h") or [])
    )

    return {
        "schema_version": "1.1",
        "domain": "macro_us_fx",
        "date_taipei": ts.taipei_dt.strftime("%Y-%m-%d"),
        "generated_at_utc": ts.utc_iso,
        "generated_at_taipei": ts.taipei_iso,
        "cboe_options_sentiment": cboe_summary,
        "sec_recent_filings": sec_filings,
        "ecb_fx_rates": ecb_fx,
        "dukascopy_fx_latest_hour": duka_summary,
        "cftc_cot_latest": cot_reports,
        "worldbank_latest": wb_latest,
        "upcoming_global_macro_48h": upcoming_global,
    }


def _render_macro_us_fx_markdown(digest: dict[str, Any]) -> str:
    """產出帶 YAML Frontmatter 的美股選擇權、總經與外匯每日數據卡 Markdown。"""
    spx = (digest.get("cboe_options_sentiment") or {}).get("_SPX") or {}
    spx_stats = spx.get("full_chain_stats") or {}
    fx = digest.get("ecb_fx_rates") or {}
    cross = fx.get("cross_rates") or {}

    frontmatter = {
        "schema_version": "1.1",
        "report_type": "daily_data_card",
        "domain": "macro_us_fx",
        "title": "美股衍生品、總經與外匯每日數據卡",
        "date": digest["date_taipei"],
        "generated_at_taipei": digest["generated_at_taipei"],
        "generated_at_utc": digest["generated_at_utc"],
        "key_metrics": {
            "spx_price": spx.get("current_price"),
            "spx_iv30": spx.get("iv30"),
            "spx_put_call_oi_ratio": spx_stats.get("put_call_oi_ratio"),
            "usd_jpy": cross.get("USD_JPY"),
            "usd_cny": cross.get("USD_CNY"),
        },
    }

    lines: list[str] = [
        f"# 美股衍生品、總經與外匯每日數據卡（{digest['date_taipei']}）",
        "",
        f"- **產出時間（台北）**：`{digest['generated_at_taipei']}`｜**UTC**：`{digest['generated_at_utc']}`",
        "",
        "## 1. CBOE 美股選擇權市場情緒",
        "",
    ]
    if spx:
        call_oi = spx_stats.get("total_call_oi")
        put_oi = spx_stats.get("total_put_oi")
        call_s = f"{call_oi:,}" if call_oi is not None else "N/A"
        put_s = f"{put_oi:,}" if put_oi is not None else "N/A"
        lines.append(
            f"- **S&P 500 (`_SPX`)**：現價 `{spx.get('current_price')}`｜IV30 `{spx.get('iv30')}`｜"
            f"Put/Call OI 比 `{spx_stats.get('put_call_oi_ratio')}`"
            f"（Call OI `{call_s}` / Put OI `{put_s}`）"
        )
    else:
        lines.append("- 本次未包含 CBOE 選擇權資料。")

    lines.extend(["", "## 2. 主要外匯匯率（ECB Frankfurter）", ""])
    if fx:
        rates = fx.get("rates") or {}
        lines.append(
            f"- **定價日期**：`{fx.get('date')}`（基準 `{fx.get('base')}`）｜"
            + "、".join(f"EUR/{k} `{v}`" for k, v in rates.items())
        )
        if cross:
            lines.append(
                "- **交叉換算**：" + "、".join(f"{k.replace('_', '/')} `{v}`" for k, v in cross.items())
            )
    else:
        lines.append("- 本次未包含匯率資料。")

    cot = digest.get("cftc_cot_latest") or {}
    lines.extend(["", "## 3. CFTC COT 大額投機者最新淨部位", ""])
    if cot:
        lines.append("| 追蹤市場 | 報告日 | 未平倉量 (OI) | 投機多單 | 投機空單 | 投機淨部位 |")
        lines.append("|---|---|---:|---:|---:|---:|")
        for kw, rows in cot.items():
            if not rows:
                continue
            r0 = rows[0]
            oi_s = f"{r0['open_interest_all']:,}" if r0.get("open_interest_all") is not None else "N/A"
            nl_s = f"{r0['noncomm_long']:,}" if r0.get("noncomm_long") is not None else "N/A"
            ns_s = f"{r0['noncomm_short']:,}" if r0.get("noncomm_short") is not None else "N/A"
            net_s = f"{r0['noncomm_net']:+,}" if r0.get("noncomm_net") is not None else "N/A"
            lines.append(f"| **{kw}** | {r0.get('report_date')} | {oi_s} | {nl_s} | {ns_s} | {net_s} |")
    else:
        lines.append("- 本次未包含 CFTC COT 資料。")

    sec_list = digest.get("sec_recent_filings") or []
    lines.extend(["", "## 4. 美股追蹤公司 SEC 最新申報", ""])
    if sec_list:
        for comp in sec_list:
            filings = comp.get("recent_filings") or []
            latest_f = filings[0] if filings else {}
            lines.append(
                f"- **{comp.get('ticker')}**（{comp.get('title')}）：最新申報 `{latest_f.get('form', '-')}`"
                f"（日期 `{latest_f.get('filing_date', '-')}`）"
            )
    else:
        lines.append("- 本次未包含 SEC 申報資料。")

    events = digest.get("upcoming_global_macro_48h") or []
    lines.extend(["", "## 5. 未來 48 小時全球關鍵總經事件（PipAtlas）", ""])
    if events:
        for ev in events:
            lines.append(
                f"- `{ev['time_taipei']} (台北)` [{ev['currency']} / {ev['impact']}] **{ev['name']}**"
                f"（預測：{ev.get('forecast') or '-'} / 前值：{ev.get('previous') or '-'}）"
            )
    else:
        lines.append("- 未來 48 小時無篩選到高／中衝擊事件。")

    return _with_frontmatter(frontmatter, "\n".join(lines) + "\n")


def _render_daily_overview_markdown(
    *,
    ts: RunTimestamp,
    crypto_digest: dict[str, Any],
    tw_digest: dict[str, Any],
    macro_digest: dict[str, Any],
) -> str:
    """產出跨領域儀表板首頁總覽 daily_overview.md（一頁看懂 Crypto + 美股總經 + 台股）。"""
    date_str = ts.taipei_dt.strftime("%Y-%m-%d")
    mod_a = crypto_digest["module_a_market_derivatives"]
    mod_b = crypto_digest["module_b_institutional_liquidity"]
    btc = mod_a["coins"].get("BTC") or {}
    eth = mod_a["coins"].get("ETH") or {}
    fng = (mod_b.get("fear_and_greed") or {}).get("latest") or {}
    etf = mod_b.get("us_spot_etf_flows") or {}
    btc_etf = ((etf.get("BTC") or {}).get("latest") or {}) if etf.get("status") == "available" else {}
    eth_etf = ((etf.get("ETH") or {}).get("latest") or {}) if etf.get("status") == "available" else {}

    spx = (macro_digest.get("cboe_options_sentiment") or {}).get("_SPX") or {}
    spx_stats = spx.get("full_chain_stats") or {}
    fx_cross = (macro_digest.get("ecb_fx_rates") or {}).get("cross_rates") or {}
    tw_stocks = tw_digest.get("twse_watchlist") or []
    tsmc = next((s for s in tw_stocks if s.get("code") == "2330"), {})

    frontmatter = {
        "schema_version": "1.1",
        "report_type": "daily_overview",
        "domain": "all",
        "title": "跨市場每日情報總覽儀表板",
        "date": date_str,
        "generated_at_taipei": ts.taipei_iso,
        "generated_at_utc": ts.utc_iso,
        "crypto_risk_level": crypto_digest["risk_level"],
        "cards": [
            "crypto_onchain_daily.md",
            "macro_us_fx_daily.md",
            "equities_tw_daily.md",
        ],
    }

    lines: list[str] = [
        f"# 跨市場每日情報總覽（{date_str}）",
        "",
        f"- **更新時間（台北）**：`{ts.taipei_iso}`｜**加密市場燈號**：{crypto_digest['risk_label']}",
        "",
        "## 一覽儀表板指標",
        "",
        "| 市場領域 | 核心指標 | 最新數值 | 備註／詳細數據卡 |",
        "|---|---|---:|---|",
        f"| **加密貨幣** | BTC 現貨 / 24h | `{_fmt_num(btc.get('spot_price_usd'), prefix='$')}` ({btc.get('change_24h_pct'):+.2f}%) | 恐懼貪婪 `{fng.get('value', 'N/A')}`｜見 `crypto_onchain_daily.md` |"
        if btc.get("change_24h_pct") is not None
        else f"| **加密貨幣** | BTC 現貨 | `{_fmt_num(btc.get('spot_price_usd'), prefix='$')}` | 見 `crypto_onchain_daily.md` |",
        f"| **加密貨幣** | ETH 現貨 / 24h | `{_fmt_num(eth.get('spot_price_usd'), prefix='$')}` ({eth.get('change_24h_pct'):+.2f}%) | BTC.D `{(mod_b.get('global_market') or {}).get('btc_dominance_pct')}%` |"
        if eth.get("change_24h_pct") is not None
        else f"| **加密貨幣** | ETH 現貨 | `{_fmt_num(eth.get('spot_price_usd'), prefix='$')}` | — |",
        f"| **美國現貨 ETF** | BTC / ETH 最新單日淨流 | `${btc_etf.get('total_net_flow_m', 'N/A')}M` / `${eth_etf.get('total_net_flow_m', 'N/A')}M` | 日期 `{btc_etf.get('date', 'N/A')}`（Farside） |",
        f"| **美股選擇權** | S&P 500 (`_SPX`) / IV30 | `{spx.get('current_price', 'N/A')}` / `{spx.get('iv30', 'N/A')}` | Put/Call OI 比 `{spx_stats.get('put_call_oi_ratio', 'N/A')}`｜見 `macro_us_fx_daily.md` |",
        f"| **外匯匯率** | USD/JPY｜USD/CNY | `{fx_cross.get('USD_JPY', 'N/A')}`｜`{fx_cross.get('USD_CNY', 'N/A')}` | ECB 每日定價 |",
        f"| **台灣股市** | 台積電 (2330) 收盤 / 漲跌 | `{tsmc.get('close', 'N/A')}` ({tsmc.get('change', 'N/A')}) | 交易日 `{tw_digest.get('twse_market_date', 'N/A')}`｜見 `equities_tw_daily.md` |",
        "",
        "## 各領域精簡檔案索引",
        "",
        "- **區塊鏈與衍生品**：`crypto_onchain_daily.md` / `crypto_onchain_daily.json`",
        "- **美股衍生品、總經與匯率**：`macro_us_fx_daily.md` / `macro_us_fx_daily.json`",
        "- **台灣股市與三大法人**：`equities_tw_daily.md` / `equities_tw_daily.json`",
    ]
    return _with_frontmatter(frontmatter, "\n".join(lines) + "\n")


def _cleanup_expired_digest_dirs(
    llm_daily_base: Path,
    *,
    retention_days: int,
    now_taipei: datetime,
    logger: logging.Logger | None = None,
) -> None:
    if retention_days <= 0:
        return
    cutoff = (now_taipei - timedelta(days=retention_days)).date()
    for root in (llm_daily_base / "archive", llm_daily_base):
        if not root.exists():
            continue
        for entry in root.iterdir():
            if not entry.is_dir() or not _DATE_DIR_RE.match(entry.name):
                continue
            try:
                d = datetime.strptime(entry.name, "%Y-%m-%d").date()
            except ValueError:
                continue
            if d < cutoff:
                try:
                    shutil.rmtree(entry)
                    if logger:
                        logger.info("已清理過期 LLM 精簡目錄：%s", entry)
                except OSError as exc:
                    if logger:
                        logger.warning("清理過期 LLM 精簡目錄失敗（%s）：%s", entry, exc)


_CRYPTO_CORE_SOURCES = {
    "binance_spot",
    "coingecko",
    "hyperliquid",
    "okx",
    "bybit",
    "kraken",
    "coinboss",
    "deribit",
    "coinpaprika",
    "defillama",
    "dexscreener",
    "geckoterminal",
    "mempool",
    "blockscout",
    "fear_greed",
}
_TW_SOURCES = {"twse", "finmind"}
_MACRO_SOURCES = {"cboe", "sec_edgar", "frankfurter", "worldbank", "cftc_cot", "dukascopy", "pipatlas"}


def _load_existing_json(day_dir: Path, latest_dir: Path, filename: str) -> dict[str, Any] | None:
    """增量合併用：若本次排程未執行某領域，優先保留當日或 latest 已存在的精簡資料避免覆寫成空。"""
    for folder in (day_dir, latest_dir):
        candidate = folder / filename
        if candidate.exists():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
    return None


def build_llm_daily_digests(
    outputs: dict[str, SourceOutput],
    *,
    ts: RunTimestamp,
    llm_daily_dir: str | Path,
    raw_dir: str | Path,
    raw_total_bytes: int,
    focus_crypto_coins: list[str],
    retention_days: int = 30,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """建構全領域每日 LLM 精簡與儀表板檔（.md + .json），支援分組執行時的增量合併保留。"""
    base_dir = Path(llm_daily_dir)
    date_str = ts.taipei_dt.strftime("%Y-%m-%d")
    day_dir = base_dir / "archive" / date_str
    latest_dir = base_dir / "latest"
    day_dir.mkdir(parents=True, exist_ok=True)
    latest_dir.mkdir(parents=True, exist_ok=True)

    prev_date, prev_crypto = _find_previous_crypto_digest(base_dir, date_str)
    ran_sources = set(outputs.keys())

    has_crypto_core = bool(ran_sources & _CRYPTO_CORE_SOURCES)
    has_etf_only = "farside_etf" in ran_sources and not has_crypto_core
    has_crypto = has_crypto_core or has_etf_only
    has_tw = bool(ran_sources & _TW_SOURCES)
    has_macro = bool(ran_sources & _MACRO_SOURCES)

    # 僅更新本次實際執行的領域，未執行的領域沿用既有最新快照（若僅跑共用來源則做欄位級局部合併）
    existing_crypto = _load_existing_json(day_dir, latest_dir, "crypto_onchain_daily.json")
    if has_crypto_core:
        crypto_digest = _build_crypto_onchain_digest(
            outputs, ts, focus_crypto_coins, prev_date, prev_crypto
        )
    elif has_etf_only and existing_crypto:
        crypto_digest = existing_crypto
        etf_out = outputs.get("farside_etf")
        if etf_out and etf_out.status != "failed" and isinstance(etf_out.data, dict):
            flows = etf_out.data.get("etf_flows") or {}
            crypto_digest.setdefault("module_b_institutional_liquidity", {})["us_spot_etf_flows"] = {
                "status": "available",
                "source": "farside_etf",
                "unit": "USD_millions",
                "BTC": flows.get("BTC"),
                "ETH": flows.get("ETH"),
            }
    else:
        crypto_digest = existing_crypto or _build_crypto_onchain_digest(
            outputs, ts, focus_crypto_coins, prev_date, prev_crypto
        )

    if has_tw:
        tw_digest = _build_equities_tw_digest(outputs, ts)
    else:
        tw_digest = _load_existing_json(day_dir, latest_dir, "equities_tw_daily.json") or _build_equities_tw_digest(
            outputs, ts
        )

    existing_macro = _load_existing_json(day_dir, latest_dir, "macro_us_fx_daily.json")
    if has_macro:
        macro_digest = _build_macro_us_fx_digest(outputs, ts, existing=existing_macro)
    else:
        macro_digest = existing_macro or _build_macro_us_fx_digest(outputs, ts)

    crypto_md = _render_crypto_markdown(crypto_digest)
    tw_md = _render_equities_tw_markdown(tw_digest)
    macro_md = _render_macro_us_fx_markdown(macro_digest)
    overview_md = _render_daily_overview_markdown(
        ts=ts,
        crypto_digest=crypto_digest,
        tw_digest=tw_digest,
        macro_digest=macro_digest,
    )

    written_files: dict[str, int] = {}

    def _save_both(filename: str, content: str) -> None:
        p_day = day_dir / filename
        p_latest = latest_dir / filename
        p_day.write_text(content, encoding="utf-8")
        p_latest.write_text(content, encoding="utf-8")
        written_files[filename] = p_day.stat().st_size

    _save_both("daily_overview.md", overview_md)
    _save_both("crypto_onchain_daily.json", json.dumps(crypto_digest, ensure_ascii=False, indent=2))
    _save_both("crypto_onchain_daily.md", crypto_md)
    _save_both("equities_tw_daily.json", json.dumps(tw_digest, ensure_ascii=False, indent=2))
    _save_both("equities_tw_daily.md", tw_md)
    _save_both("macro_us_fx_daily.json", json.dumps(macro_digest, ensure_ascii=False, indent=2))
    _save_both("macro_us_fx_daily.md", macro_md)

    # 合併既有 source_health，確保分時排程後 manifest 仍保有全領域健康狀態
    prev_manifest = _load_existing_json(day_dir, latest_dir, "manifest.json") or {}
    merged_health: dict[str, Any] = dict(prev_manifest.get("source_health") or {})
    for name, out in outputs.items():
        merged_health[name] = {
            "status": out.status,
            "http_status": out.http_status,
            "records": out.records,
            "updated_at_taipei": ts.taipei_iso,
        }

    digest_total_bytes = sum(written_files.values())
    compression_ratio = (
        round((1.0 - digest_total_bytes / raw_total_bytes) * 100.0, 1)
        if raw_total_bytes > 0
        else 0.0
    )

    manifest = {
        "schema_version": "1.1",
        "frontmatter_schema": "v1",
        "date_taipei": date_str,
        "generated_at_utc": ts.utc_iso,
        "generated_at_taipei": ts.taipei_iso,
        "raw_source_dir": str(raw_dir),
        "raw_total_bytes": raw_total_bytes,
        "raw_total_human": format_size(raw_total_bytes),
        "llm_daily_dir": str(day_dir),
        "llm_latest_dir": str(latest_dir),
        "llm_total_bytes": digest_total_bytes,
        "llm_total_human": format_size(digest_total_bytes),
        "size_reduction_pct": compression_ratio,
        "comparison_baseline_date": prev_date,
        "domains_updated_this_run": [
            d
            for d, flag in [
                ("crypto_onchain", has_crypto),
                ("equities_tw", has_tw),
                ("macro_us_fx", has_macro),
            ]
            if flag
        ],
        "overview_markdown": "daily_overview.md",
        "domains": {
            "crypto_onchain": {
                "json": "crypto_onchain_daily.json",
                "markdown": "crypto_onchain_daily.md",
                "risk_level": crypto_digest["risk_level"],
                "focus_coins": focus_crypto_coins,
            },
            "equities_tw": {
                "json": "equities_tw_daily.json",
                "markdown": "equities_tw_daily.md",
            },
            "macro_us_fx": {
                "json": "macro_us_fx_daily.json",
                "markdown": "macro_us_fx_daily.md",
            },
        },
        "source_health": merged_health,
        "files": {k: {"bytes": v, "human": format_size(v)} for k, v in written_files.items()},
    }
    _save_both("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    _cleanup_expired_digest_dirs(
        base_dir,
        retention_days=retention_days,
        now_taipei=ts.taipei_dt,
        logger=logger,
    )

    if logger:
        logger.info(
            "已產出 LLM 每日精簡與儀表板層：%s（共 %d 檔，%s；本次更新領域：%s）",
            day_dir,
            len(written_files),
            format_size(sum(written_files.values())),
            ",".join(manifest["domains_updated_this_run"]) or "none",
        )
    return manifest
