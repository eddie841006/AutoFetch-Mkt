"""測試共用工具函式與過期檔案清理邏輯。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from autofetch_mkt.storage import JsonStorage
from autofetch_mkt.utils import TAIPEI_TZ, format_size, now_dual_tz, roc_to_ad_date, safe_float


def test_roc_to_ad_date_formats() -> None:
    assert roc_to_ad_date("1151210") == "2026-12-10"
    assert roc_to_ad_date("115/12/10") == "2026-12-10"
    assert roc_to_ad_date("115-01-05") == "2026-01-05"
    assert roc_to_ad_date("991231") == "2010-12-31"
    assert roc_to_ad_date("20261210") == "2026-12-10"
    assert roc_to_ad_date("2026-12-10") == "2026-12-10"
    assert roc_to_ad_date("") is None
    assert roc_to_ad_date(None) is None


def test_now_dual_tz_conversion() -> None:
    utc_dt = datetime(2026, 12, 11, 0, 0, 5, tzinfo=timezone.utc)
    ts = now_dual_tz(utc_dt)
    assert ts.utc_iso == "2026-12-11T00:00:05Z"
    assert ts.taipei_iso == "2026-12-11T08:00:05+08:00"
    assert ts.file_prefix == "2026-12-11_0800"
    assert ts.summary_time == "2026-12-11 08:00"


def test_format_size_and_safe_float() -> None:
    assert format_size(512) == "512 B"
    assert format_size(2048) == "2.0 KB"
    assert format_size(2 * 1024 * 1024) == "2.00 MB"
    assert safe_float("1,234.56") == 1234.56
    assert safe_float("--") is None


def test_cleanup_expired_outputs(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    log_dir = tmp_path / "logs"
    out_dir.mkdir()

    old_dir = out_dir / "2026-10-01_0800"
    old_dir.mkdir()
    (old_dir / "2026-10-01_0800_twse.json").write_text("{}", encoding="utf-8")

    recent_dir = out_dir / "2026-12-01_0800"
    recent_dir.mkdir()
    (recent_dir / "2026-12-01_0800_twse.json").write_text("{}", encoding="utf-8")

    unrelated = out_dir / "keep_me.txt"
    unrelated.write_text("do not delete", encoding="utf-8")

    storage = JsonStorage(output_dir=out_dir, log_dir=log_dir, retention_days=30)
    removed = storage.cleanup_expired_outputs(
        now_taipei=datetime(2026, 12, 11, 8, 0, tzinfo=TAIPEI_TZ)
    )

    assert old_dir in removed
    assert not old_dir.exists()
    assert recent_dir.exists()
    assert unrelated.exists()
