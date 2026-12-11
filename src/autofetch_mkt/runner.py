"""統一爬蟲執行器：逐來源隔離錯誤、寫檔、記錄日誌並產出 ball 單行摘要。"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from pathlib import Path

from autofetch_mkt.config import AppConfig
from autofetch_mkt.digest import build_llm_daily_digests
from autofetch_mkt.http_client import HttpFetchError, ResilientHttpClient
from autofetch_mkt.models import RunSummary, SourceExecutionRecord, SourceOutput
from autofetch_mkt.sources import SOURCE_REGISTRY
from autofetch_mkt.sources.base import BaseSource, RunContext
from autofetch_mkt.storage import JsonStorage
from autofetch_mkt.utils import RunTimestamp, now_dual_tz


def _build_run_logger(log_file: Path, *, verbose: bool = False) -> logging.Logger:
    logger = logging.getLogger(f"autofetch_mkt.run.{log_file.stem}.{id(log_file)}")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if verbose:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    return logger


def _close_logger(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


class CrawlerRunner:
    """協調設定、來源註冊表、HTTP 客戶端與儲存層的執行器。"""

    def __init__(
        self,
        config: AppConfig,
        *,
        registry: Mapping[str, type[BaseSource]] | None = None,
        http_client: ResilientHttpClient | None = None,
        timestamp: RunTimestamp | None = None,
    ) -> None:
        self.config = config
        self.registry = registry or SOURCE_REGISTRY
        self._external_client = http_client
        self._fixed_timestamp = timestamp

    def select_sources(
        self,
        *,
        group: str | None = None,
        source_names: list[str] | None = None,
    ) -> list[str]:
        """依據 enabled、--group 與 --sources 篩選本次執行的來源順序。"""
        if source_names:
            unknown = [name for name in source_names if name not in self.registry]
            if unknown:
                raise ValueError(f"未知的來源名稱：{', '.join(unknown)}")
            return list(dict.fromkeys(source_names))

        selected: list[str] = []
        for name, src_cfg in self.config.sources.items():
            if not src_cfg.enabled:
                continue
            if name not in self.registry:
                continue
            if group and group not in src_cfg.groups:
                continue
            selected.append(name)
        return selected

    def run(
        self,
        *,
        group: str | None = None,
        source_names: list[str] | None = None,
        verbose: bool = False,
        build_digest: bool | None = None,
    ) -> RunSummary:
        """執行所有選中的資料來源並產出 RunSummary。"""
        ts = self._fixed_timestamp or now_dual_tz()
        gcfg = self.config.global_config
        storage = JsonStorage(
            output_dir=gcfg.output_dir,
            log_dir=gcfg.log_dir,
            use_run_subdir=gcfg.use_run_subdir,
            retention_days=gcfg.retention_days,
        )
        run_output_dir, log_file = storage.prepare_run_dirs(ts)
        logger = _build_run_logger(log_file, verbose=verbose)

        selected = self.select_sources(group=group, source_names=source_names)
        logger.info(
            "開始執行 AutoFetch-Mkt（UTC=%s, Taipei=%s），共 %d 個來源：%s",
            ts.utc_iso,
            ts.taipei_iso,
            len(selected),
            ", ".join(selected),
        )

        prev_last_success = storage.read_last_success_time()
        records: list[SourceExecutionRecord] = []
        source_outputs: dict[str, SourceOutput] = {}
        files_written = 0
        total_size_bytes = 0

        client = self._external_client or ResilientHttpClient(
            timeout_sec=gcfg.default_timeout_sec,
            max_retries=gcfg.max_retries,
            retry_delay_sec=gcfg.retry_delay_sec,
            rate_limit_backoff_sec=gcfg.rate_limit_backoff_sec,
            default_user_agent=gcfg.default_user_agent,
            logger=logger,
        )

        try:
            for name in selected:
                src_cfg = self.config.sources.get(name)
                params = src_cfg.params if src_cfg else {}
                source_cls = self.registry[name]
                source_inst = source_cls(params=params)
                ctx = RunContext(timestamp=ts, logger=logger)

                started = time.monotonic()
                try:
                    result = source_inst.fetch(client, ctx)
                    duration = round(time.monotonic() - started, 3)
                    payload = SourceOutput(
                        run_at_utc=ts.utc_iso,
                        run_at_taipei=ts.taipei_iso,
                        source=name,
                        endpoint=result.endpoint,
                        endpoints_called=result.endpoints_called or [result.endpoint],
                        status=result.status,
                        http_status=result.http_status,
                        duration_sec=duration,
                        records=result.records,
                        error=result.error,
                        warnings=result.warnings,
                        data=result.data,
                    )
                    out_path, size_bytes = storage.write_source_output(run_output_dir, ts, payload)
                    source_outputs[name] = payload
                    files_written += 1
                    total_size_bytes += size_bytes

                    logger.info(
                        "[%s] %s | HTTP=%s | records=%d | %.2fs | %s (%d bytes)",
                        name,
                        payload.status.upper(),
                        payload.http_status,
                        payload.records,
                        duration,
                        out_path,
                        size_bytes,
                    )
                    records.append(
                        SourceExecutionRecord(
                            source=name,
                            status=payload.status,
                            http_status=payload.http_status,
                            duration_sec=duration,
                            records=payload.records,
                            output_file=str(out_path),
                            file_size_bytes=size_bytes,
                            error=payload.error,
                            warnings=payload.warnings,
                        )
                    )
                except HttpFetchError as exc:
                    duration = round(time.monotonic() - started, 3)
                    err_msg = str(exc)
                    out_file_str: str | None = None
                    size_bytes = 0

                    if gcfg.write_failed_source_json:
                        payload = SourceOutput(
                            run_at_utc=ts.utc_iso,
                            run_at_taipei=ts.taipei_iso,
                            source=name,
                            endpoint=exc.url or source_inst.default_endpoint,
                            endpoints_called=[exc.url] if exc.url else [],
                            status="failed",
                            http_status=exc.status_code,
                            duration_sec=duration,
                            records=0,
                            error=err_msg,
                            data=None,
                        )
                        out_path, size_bytes = storage.write_source_output(
                            run_output_dir, ts, payload
                        )
                        files_written += 1
                        total_size_bytes += size_bytes
                        out_file_str = str(out_path)

                    logger.error(
                        "[%s] FAILED | HTTP=%s | %.2fs | %s",
                        name,
                        exc.status_code,
                        duration,
                        err_msg,
                    )
                    records.append(
                        SourceExecutionRecord(
                            source=name,
                            status="failed",
                            http_status=exc.status_code,
                            duration_sec=duration,
                            records=0,
                            output_file=out_file_str,
                            file_size_bytes=size_bytes,
                            error=err_msg,
                        )
                    )
                except Exception as exc:  # noqa: BLE001 — 單一來源不可中斷整體排程
                    duration = round(time.monotonic() - started, 3)
                    err_msg = f"{type(exc).__name__}: {exc}"
                    out_file_str = None
                    size_bytes = 0

                    if gcfg.write_failed_source_json:
                        payload = SourceOutput(
                            run_at_utc=ts.utc_iso,
                            run_at_taipei=ts.taipei_iso,
                            source=name,
                            endpoint=source_inst.default_endpoint,
                            status="failed",
                            http_status=None,
                            duration_sec=duration,
                            records=0,
                            error=err_msg,
                            data=None,
                        )
                        out_path, size_bytes = storage.write_source_output(
                            run_output_dir, ts, payload
                        )
                        files_written += 1
                        total_size_bytes += size_bytes
                        out_file_str = str(out_path)

                    logger.exception("[%s] UNEXPECTED ERROR | %.2fs | %s", name, duration, err_msg)
                    records.append(
                        SourceExecutionRecord(
                            source=name,
                            status="failed",
                            http_status=None,
                            duration_sec=duration,
                            records=0,
                            output_file=out_file_str,
                            file_size_bytes=size_bytes,
                            error=err_msg,
                        )
                    )

            storage.cleanup_expired_outputs(now_taipei=ts.taipei_dt, logger=logger)

            succeeded = sum(1 for r in records if r.status == "success")
            partial = sum(1 for r in records if r.status == "partial")
            failed = sum(1 for r in records if r.status == "failed")
            last_success = ts.taipei_iso if (succeeded + partial) > 0 else prev_last_success

            should_build_digest = gcfg.build_llm_digest if build_digest is None else build_digest
            llm_dir_str: str | None = None
            llm_size_bytes = 0
            if should_build_digest and source_outputs:
                manifest = build_llm_daily_digests(
                    source_outputs,
                    ts=ts,
                    llm_daily_dir=gcfg.llm_daily_dir,
                    raw_dir=run_output_dir,
                    raw_total_bytes=total_size_bytes,
                    focus_crypto_coins=gcfg.focus_crypto_coins,
                    retention_days=gcfg.retention_days,
                    logger=logger,
                )
                llm_dir_str = str(manifest["llm_latest_dir"])
                llm_size_bytes = int(manifest["llm_total_bytes"])

            summary = RunSummary(
                run_at_utc=ts.utc_iso,
                run_at_taipei=ts.taipei_iso,
                summary_time=ts.summary_time,
                output_dir=str(run_output_dir),
                log_file=str(log_file),
                total_sources=len(selected),
                succeeded=succeeded,
                partial=partial,
                failed=failed,
                files_written=files_written,
                total_size_bytes=total_size_bytes,
                llm_daily_dir=llm_dir_str,
                llm_daily_size_bytes=llm_size_bytes,
                last_success_at_taipei=last_success,
                results=records,
            )
            storage.write_summary(summary)
            logger.info("執行結束：%s", summary.format_ball_summary())
            return summary
        finally:
            if self._external_client is None:
                client.close()
            _close_logger(logger)
