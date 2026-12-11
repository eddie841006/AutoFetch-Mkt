"""資料來源抽象基底類別與回傳資料結構。"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from autofetch_mkt.http_client import ResilientHttpClient
from autofetch_mkt.models import SourceStatus
from autofetch_mkt.utils import RunTimestamp


@dataclass(frozen=True)
class RunContext:
    """傳遞給每個來源的單次執行上下文。"""

    timestamp: RunTimestamp
    logger: logging.Logger


@dataclass
class SourceResult:
    """單一資料來源抓取後的標準回傳物件。"""

    endpoint: str
    data: Any
    records: int
    http_status: int | None = 200
    status: SourceStatus = "success"
    endpoints_called: list[str] = field(default_factory=list)
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


class BaseSource(ABC):
    """所有市場數據爬蟲來源的統一介面。"""

    name: str = ""
    default_endpoint: str = ""

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        self.params: dict[str, Any] = params or {}

    @abstractmethod
    def fetch(self, client: ResilientHttpClient, ctx: RunContext) -> SourceResult:
        """執行資料抓取並回傳結構化 SourceResult。"""
