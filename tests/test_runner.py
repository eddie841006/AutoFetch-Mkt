"""測試 CrawlerRunner 的錯誤隔離、檔案寫入、不覆寫保護與 ball 摘要輸出。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from autofetch_mkt.config import AppConfig, GlobalConfig, SourceConfig
from autofetch_mkt.http_client import BlockedRequestError, ResilientHttpClient
from autofetch_mkt.models import SourceOutput
from autofetch_mkt.runner import CrawlerRunner
from autofetch_mkt.sources.base import BaseSource, RunContext, SourceResult
from autofetch_mkt.utils import now_dual_tz


class _OkSource(BaseSource):
    name = "ok_src"
    default_endpoint = "https://example.test/ok"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        return SourceResult(
            endpoint=self.default_endpoint,
            records=2,
            data={"items": [1, 2]},
        )


class _BlockedSource(BaseSource):
    name = "blocked_src"
    default_endpoint = "https://example.test/blocked"

    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        raise BlockedRequestError("HTTP 403（來源拒絕）", status_code=403, url=self.default_endpoint)


def test_runner_isolates_failure_and_produces_ball_summary(tmp_path: Path) -> None:
    cfg = AppConfig(
        global_config=GlobalConfig(
            output_dir=str(tmp_path / "output"),
            llm_daily_dir=str(tmp_path / "llm_daily"),
            log_dir=str(tmp_path / "logs"),
            use_run_subdir=True,
            retention_days=30,
        ),
        sources={
            "ok_src": SourceConfig(enabled=True, groups=["all"]),
            "blocked_src": SourceConfig(enabled=True, groups=["all"]),
        },
    )
    ts = now_dual_tz(datetime(2026, 12, 11, 0, 0, 0, tzinfo=timezone.utc))
    registry = {"ok_src": _OkSource, "blocked_src": _BlockedSource}

    runner = CrawlerRunner(cfg, registry=registry, timestamp=ts)
    summary = runner.run()

    assert summary.total_sources == 2
    assert summary.succeeded == 1
    assert summary.failed == 1
    assert summary.files_written == 2
    assert summary.last_success_at_taipei == "2026-12-11T08:00:00+08:00"

    ok_file = tmp_path / "output" / "2026-12-11_0800" / "2026-12-11_0800_ok_src.json"
    assert ok_file.exists()
    parsed = SourceOutput.model_validate(json.loads(ok_file.read_text(encoding="utf-8")))
    assert parsed.run_at_utc == "2026-12-11T00:00:00Z"
    assert parsed.run_at_taipei == "2026-12-11T08:00:00+08:00"
    assert parsed.records == 2

    line = summary.format_ball_summary()
    assert "2026-12-11 08:00 已跑完" in line
    assert "2 個來源中 1 個成功" in line
    assert "1 個失敗（blocked_src" in line

    # 同一分鐘內再跑一次不應覆寫舊檔
    runner.run()
    assert (tmp_path / "output" / "2026-12-11_0800" / "2026-12-11_0800_ok_src_1.json").exists()
