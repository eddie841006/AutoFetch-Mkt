#!/usr/bin/env python3
"""一鍵同步每日排程檔案至儀表板靜態資料區（支援本機 output/ 與 --from-gdrive 雙模式）。"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from autofetch_mkt.dashboard_builder import (  # noqa: E402
    backfill_missing_etf_flows,
    build_dashboard_data,
)
from autofetch_mkt.gdrive_sync import sync_from_gdrive  # noqa: E402
from autofetch_mkt.ideas_builder import build_ideas_data  # noqa: E402


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="將 AutoFetch-Mkt 每日排程產出（llm_daily + briefs）編譯為儀表板靜態 JSON",
    )
    parser.add_argument(
        "--from-gdrive",
        action="store_true",
        help="先從 Google Drive 唯讀拉取最新與歸檔檔案再編譯（需設定 GDRIVE_SERVICE_ACCOUNT_JSON）",
    )
    parser.add_argument(
        "--max-gdrive-days",
        type=int,
        default=30,
        help="--from-gdrive 模式下最多拉取最近幾天歸檔（預設 30）",
    )
    parser.add_argument(
        "--llm-dir",
        default=str(PROJECT_ROOT / "output" / "llm_daily"),
        help="本機 llm_daily 目錄路徑（預設：output/llm_daily）",
    )
    parser.add_argument(
        "--briefs-dir",
        default=str(PROJECT_ROOT / "output" / "briefs"),
        help="本機 briefs 目錄路徑（預設：output/briefs）",
    )
    parser.add_argument(
        "--ideas-dir",
        default=str(PROJECT_ROOT / "output" / "idea_money"),
        help="本機 idea_money 目錄路徑（預設：output/idea_money）",
    )
    parser.add_argument(
        "--out-dir",
        default=str(PROJECT_ROOT / "dashboard" / "public" / "data"),
        help="儀表板靜態 JSON 輸出目錄（預設：dashboard/public/data）",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="僅編譯特定日期（YYYY-MM-DD）；未指定則自動探索所有可用日期並增量合併",
    )
    parser.add_argument(
        "--retention-days",
        type=int,
        default=90,
        help="輸出目錄最多保留天數（預設 90，設 0 表示不清理）",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="清空現有 dates/ 目錄後重新建置",
    )
    parser.add_argument(
        "--backfill-etf",
        action="store_true",
        help="若最新日期缺少 BTC/ETH 現貨 ETF 數據，自動透過 Farside/TFTC 公開端點補齊（失敗時優雅略過）",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="以 JSON 格式輸出執行結果",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    load_dotenv(PROJECT_ROOT / ".env")
    args = build_parser().parse_args(argv)
    out_dir = Path(args.out_dir)

    try:
        gdrive_summary = None
        ideas_summary = None
        if args.from_gdrive:
            with tempfile.TemporaryDirectory(prefix="autofetch_gdrive_") as tmp:
                staging = Path(tmp)
                gdrive_summary = sync_from_gdrive(
                    staging,
                    max_archive_days=args.max_gdrive_days,
                )
                result = build_dashboard_data(
                    llm_daily_dir=Path(gdrive_summary["llm_daily_dir"]),
                    briefs_dir=Path(gdrive_summary["briefs_dir"]),
                    out_dir=out_dir,
                    only_date=args.date,
                    retention_days=args.retention_days,
                    clean=args.clean,
                )
                ideas_dir = Path(gdrive_summary["ideas_dir"])
                if ideas_dir.exists() and any(ideas_dir.iterdir()):
                    ideas_summary = build_ideas_data(
                        ideas_dir=ideas_dir,
                        out_path=out_dir / "ideas.json",
                        clean=args.clean,
                    )
        else:
            result = build_dashboard_data(
                llm_daily_dir=Path(args.llm_dir),
                briefs_dir=Path(args.briefs_dir),
                out_dir=out_dir,
                only_date=args.date,
                retention_days=args.retention_days,
                clean=args.clean,
            )
            local_ideas_dir = Path(args.ideas_dir)
            if local_ideas_dir.exists() and any(local_ideas_dir.iterdir()):
                ideas_summary = build_ideas_data(
                    ideas_dir=local_ideas_dir,
                    out_path=out_dir / "ideas.json",
                    clean=args.clean,
                )
    except Exception as exc:  # noqa: BLE001
        print(f"儀表板資料同步失敗：{exc}", file=sys.stderr)
        return 1

    if gdrive_summary is not None:
        result["gdrive_sync"] = gdrive_summary
    if ideas_summary is not None:
        result["ideas"] = ideas_summary

    if args.backfill_etf:
        result["etf_backfill"] = backfill_missing_etf_flows(out_dir)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        built_cnt = len(result["built_dates"])
        etf_note = ""
        if "etf_backfill" in result:
            bf = result["etf_backfill"]
            etf_note = f"；ETF 補齊：{bf.get('status')} ({','.join(bf.get('filled', [])) or '無'})"
        ideas_note = ""
        if ideas_summary is not None:
            ideas_note = f"；商機點子庫：共 {ideas_summary['total_ideas']} 筆（{ideas_summary['total_dates']} 天）"
        print(
            f"儀表板資料同步完成：本次建置 {built_cnt} 天，共收錄 {result['total_dates']} 天，"
            f"最新日期 {result['latest_date']}，輸出於 {result['out_dir']}{etf_note}{ideas_note}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
