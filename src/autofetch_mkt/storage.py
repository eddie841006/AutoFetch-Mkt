"""JSON 輸出寫入、執行日誌管理與過期檔案清理。"""

from __future__ import annotations

import json
import logging
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from autofetch_mkt.models import RunSummary, SourceOutput
from autofetch_mkt.utils import TAIPEI_TZ, RunTimestamp

_TIMESTAMP_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{4})(?:_.*)?$")


class JsonStorage:
    """負責寫入每來源獨立 JSON 檔、保留歷史檔與自動清理過期檔。"""

    def __init__(
        self,
        *,
        output_dir: str | Path,
        log_dir: str | Path,
        use_run_subdir: bool = True,
        retention_days: int = 30,
    ) -> None:
        self.output_base_dir = Path(output_dir)
        self.log_dir = Path(log_dir)
        self.use_run_subdir = use_run_subdir
        self.retention_days = retention_days

    def prepare_run_dirs(self, ts: RunTimestamp) -> tuple[Path, Path]:
        """建立本次執行的輸出目錄與日誌檔路徑。"""
        self.output_base_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        run_output_dir = (
            self.output_base_dir / ts.file_prefix if self.use_run_subdir else self.output_base_dir
        )
        run_output_dir.mkdir(parents=True, exist_ok=True)
        log_file = self.log_dir / f"{ts.file_prefix}_run.log"
        return run_output_dir, log_file

    def write_source_output(
        self,
        run_output_dir: Path,
        ts: RunTimestamp,
        payload: SourceOutput,
    ) -> tuple[Path, int]:
        """將單一來源輸出寫入不覆寫舊檔的帶時間戳 JSON 檔，回傳（路徑, 大小 bytes）。"""
        filename = f"{ts.file_prefix}_{payload.source}.json"
        target = run_output_dir / filename

        # 防呆：若同一分鐘內重複跑，附加序號避免覆寫舊檔
        counter = 1
        while target.exists():
            target = run_output_dir / f"{ts.file_prefix}_{payload.source}_{counter}.json"
            counter += 1

        content = json.dumps(
            payload.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
        target.write_text(content, encoding="utf-8")
        return target, target.stat().st_size

    def read_last_success_time(self) -> str | None:
        """讀取前一次成功執行的台北時間（若本次全失敗可供 ball 回報）。"""
        summary_path = self.log_dir / "latest_summary.json"
        if not summary_path.exists():
            return None
        try:
            raw = json.loads(summary_path.read_text(encoding="utf-8"))
            value = raw.get("last_success_at_taipei")
            return str(value) if value else None
        except (OSError, ValueError):
            return None

    def write_summary(self, summary: RunSummary) -> Path:
        """寫入最新執行彙總 JSON（logs/latest_summary.json）。"""
        self.log_dir.mkdir(parents=True, exist_ok=True)
        summary_path = self.log_dir / "latest_summary.json"
        summary_path.write_text(
            json.dumps(summary.model_dump(mode="json"), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return summary_path

    def cleanup_expired_outputs(
        self,
        *,
        now_taipei: datetime | None = None,
        logger: logging.Logger | None = None,
    ) -> list[Path]:
        """清理早於 retention_days 的歷史輸出檔或批次資料夾。"""
        if self.retention_days <= 0 or not self.output_base_dir.exists():
            return []

        ref_dt = now_taipei or datetime.now(TAIPEI_TZ)
        cutoff = ref_dt - timedelta(days=self.retention_days)
        removed: list[Path] = []

        for entry in self.output_base_dir.iterdir():
            match = _TIMESTAMP_PREFIX_RE.match(entry.name)
            if not match:
                continue
            date_part, time_part = match.group(1), match.group(2)
            try:
                entry_dt = datetime.strptime(
                    f"{date_part}_{time_part}",
                    "%Y-%m-%d_%H%M",
                ).replace(tzinfo=TAIPEI_TZ)
            except ValueError:
                continue

            if entry_dt < cutoff:
                try:
                    if entry.is_dir():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
                    removed.append(entry)
                except OSError as exc:
                    if logger:
                        logger.warning("清理過期輸出失敗（%s）：%s", entry, exc)

        if removed and logger:
            logger.info("已清理 %d 個超過 %d 天的過期輸出項目", len(removed), self.retention_days)
        return removed
