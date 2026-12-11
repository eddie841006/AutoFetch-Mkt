"""輸出 JSON Schema 與執行摘要資料模型。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from autofetch_mkt.utils import format_size

SourceStatus = Literal["success", "partial", "failed"]


class SourceOutput(BaseModel):
    """每個資料來源獨立輸出檔的標準 JSON Schema（符合指南 §5.7）。"""

    run_at_utc: str
    run_at_taipei: str
    source: str
    endpoint: str
    endpoints_called: list[str] = Field(default_factory=list)
    status: SourceStatus
    http_status: int | None = None
    duration_sec: float
    records: int = 0
    error: str | None = None
    warnings: list[str] = Field(default_factory=list)
    data: Any = None


class SourceExecutionRecord(BaseModel):
    """執行摘要內記錄單一來源的精簡結果。"""

    source: str
    status: SourceStatus
    http_status: int | None = None
    duration_sec: float
    records: int = 0
    output_file: str | None = None
    file_size_bytes: int = 0
    error: str | None = None
    warnings: list[str] = Field(default_factory=list)


class RunSummary(BaseModel):
    """單次完整排程執行的彙總結果。"""

    run_at_utc: str
    run_at_taipei: str
    summary_time: str
    output_dir: str
    log_file: str
    total_sources: int
    succeeded: int
    partial: int
    failed: int
    files_written: int
    total_size_bytes: int
    llm_daily_dir: str | None = None
    llm_daily_size_bytes: int = 0
    last_success_at_taipei: str | None = None
    results: list[SourceExecutionRecord] = Field(default_factory=list)

    def format_ball_summary(self) -> str:
        """產生給 ball 直接轉發回報的精簡單行中文摘要（符合指南 §5.9）。"""
        ok_count = self.succeeded + self.partial
        failed_items = [r for r in self.results if r.status == "failed"]

        if failed_items:
            fail_details = "、".join(
                f"{item.source} {item.error or f'HTTP {item.http_status}'}"
                for item in failed_items
            )
            fail_part = f"，{len(failed_items)} 個失敗（{fail_details}）"
        else:
            fail_part = ""

        if self.partial > 0:
            partial_names = "、".join(r.source for r in self.results if r.status == "partial")
            partial_part = f"（含 {self.partial} 個部分成功：{partial_names}）"
        else:
            partial_part = ""

        size_str = format_size(self.total_size_bytes)
        llm_part = (
            f"；LLM 精簡檔在 {self.llm_daily_dir}（約 {format_size(self.llm_daily_size_bytes)}）"
            if self.llm_daily_dir
            else ""
        )

        if ok_count == 0 and self.total_sources > 0:
            last_ok = self.last_success_at_taipei or "尚無紀錄"
            return (
                f"{self.summary_time} 執行失敗，{self.total_sources} 個來源全部失敗"
                f"（{', '.join(f'{i.source}: {i.error}' for i in failed_items)}），"
                f"最後一次成功時間：{last_ok}，詳細日誌：{self.log_file}"
            )

        return (
            f"{self.summary_time} 已跑完，{self.total_sources} 個來源中 {ok_count} 個成功"
            f"{partial_part}{fail_part}，Raw 輸出檔在 {self.output_dir}，"
            f"共 {self.files_written} 個檔，約 {size_str}{llm_part}。"
        )
