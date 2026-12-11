#!/usr/bin/env python3
"""AutoFetch-Mkt 統一 CLI 入口（專為 Muse / ball 定期排程設計，單次跑完即結束）。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 確保在 Muse 環境未安裝套件本體、僅執行 pip install -r requirements.txt 時仍可直接執行
PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from autofetch_mkt.config import load_config  # noqa: E402
from autofetch_mkt.runner import CrawlerRunner  # noqa: E402


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AutoFetch-Mkt：批次抓取免費市場數據並輸出標準 JSON 檔案",
    )
    parser.add_argument(
        "--config",
        default=str(PROJECT_ROOT / "config" / "sources.yaml"),
        help="YAML 設定檔路徑（預設：config/sources.yaml）",
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="選填 .env 檔案路徑（預設自動搜尋專案根目錄 .env）",
    )
    parser.add_argument(
        "--group",
        default=None,
        help="僅執行指定排程群組，例如 crypto_fast、defi_hourly、tw_daily、macro_daily",
    )
    parser.add_argument(
        "--sources",
        default=None,
        help="以逗號分隔指定來源名稱，例如 binance_spot,twse,okx（會覆寫 --group）",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="覆寫輸出目錄路徑",
    )
    parser.add_argument(
        "--log-dir",
        default=None,
        help="覆寫日誌目錄路徑",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="僅檢查設定檔與預計執行的來源清單，不發送外部請求",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="嚴格模式：任一來源失敗即回傳 exit code 1（預設為全部失敗才回傳 1）",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="同步將詳細日誌輸出至 stderr（預設僅寫檔，stdout 僅印單行摘要給 ball）",
    )
    parser.add_argument(
        "--no-digest",
        action="store_true",
        help="僅產出 Raw Data，不建立 LLM 每日精簡層",
    )
    parser.add_argument(
        "--json-summary",
        action="store_true",
        help="改以 JSON 格式輸出執行摘要（便於其他自動化程式解析）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    source_names = (
        [s.strip() for s in args.sources.split(",") if s.strip()]
        if args.sources
        else None
    )

    try:
        cfg = load_config(
            args.config,
            env_file=args.env_file,
            output_dir_override=args.output_dir,
            log_dir_override=args.log_dir,
        )
        runner = CrawlerRunner(cfg)
        selected = runner.select_sources(group=args.group, source_names=source_names)
    except Exception as exc:  # noqa: BLE001
        print(f"AutoFetch-Mkt 啟動失敗：{exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        info = {
            "mode": "dry_run",
            "config": str(Path(args.config).resolve()),
            "output_dir": cfg.global_config.output_dir,
            "log_dir": cfg.global_config.log_dir,
            "retention_days": cfg.global_config.retention_days,
            "selected_count": len(selected),
            "selected_sources": selected,
        }
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0

    if not selected:
        print("未選取任何啟用的資料來源，請檢查 config/sources.yaml 或 --group / --sources 參數。")
        return 1

    summary = runner.run(
        group=args.group,
        source_names=source_names,
        verbose=args.verbose,
        build_digest=False if args.no_digest else None,
    )

    if args.json_summary:
        print(json.dumps(summary.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(summary.format_ball_summary())

    if args.strict:
        return 0 if summary.failed == 0 else 1

    ok_count = summary.succeeded + summary.partial
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
