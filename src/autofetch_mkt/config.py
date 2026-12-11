"""設定模型與 YAML / .env 載入器。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field


class GlobalConfig(BaseModel):
    """全域爬蟲與檔案管理參數。"""

    default_timeout_sec: float = Field(default=35.0, ge=30.0)
    max_retries: int = Field(default=2, ge=0, le=2)
    retry_delay_sec: float = Field(default=6.0, ge=1.0, le=30.0)
    rate_limit_backoff_sec: float = Field(default=60.0, ge=1.0)
    default_user_agent: str = "ball-crawler/1.0"
    output_dir: str = "output/raw"
    llm_daily_dir: str = "output/llm_daily"
    build_llm_digest: bool = True
    log_dir: str = "logs"
    use_run_subdir: bool = True
    retention_days: int = Field(default=30, ge=0)
    write_failed_source_json: bool = True
    focus_crypto_coins: list[str] = Field(
        default_factory=lambda: ["BTC", "ETH", "SOL", "ADA", "DOGE"]
    )


class SourceConfig(BaseModel):
    """單一資料來源的開關、群組與自訂參數。"""

    enabled: bool = True
    groups: list[str] = Field(default_factory=lambda: ["all"])
    params: dict[str, Any] = Field(default_factory=dict)


class AppConfig(BaseModel):
    """完整應用程式設定。"""

    global_config: GlobalConfig = Field(default_factory=GlobalConfig, alias="global")
    sources: dict[str, SourceConfig] = Field(default_factory=dict)

    model_config = {"populate_by_name": True}


def load_config(
    config_path: str | Path,
    *,
    env_file: str | Path | None = None,
    output_dir_override: str | None = None,
    log_dir_override: str | None = None,
) -> AppConfig:
    """載入 .env 與 YAML 設定檔，並套用環境變數或 CLI 覆寫。"""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        load_dotenv(override=False)

    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"找不到設定檔：{path}")

    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    cfg = AppConfig.model_validate(raw)

    env_output = os.getenv("AUTOFETCH_OUTPUT_DIR")
    if env_output:
        cfg.global_config.output_dir = env_output
    if output_dir_override:
        cfg.global_config.output_dir = output_dir_override

    env_log = os.getenv("AUTOFETCH_LOG_DIR")
    if env_log:
        cfg.global_config.log_dir = env_log
    if log_dir_override:
        cfg.global_config.log_dir = log_dir_override

    return cfg
