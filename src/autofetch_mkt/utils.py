"""雙時區、民國年轉換與檔案大小格式化等共用工具。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

TAIPEI_TZ = ZoneInfo("Asia/Taipei")
UTC_TZ = timezone.utc


@dataclass(frozen=True)
class RunTimestamp:
    """單次執行的雙時區時間戳資訊。"""

    utc_dt: datetime
    taipei_dt: datetime

    @property
    def utc_iso(self) -> str:
        return self.utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    @property
    def taipei_iso(self) -> str:
        return self.taipei_dt.isoformat(timespec="seconds")

    @property
    def file_prefix(self) -> str:
        """檔名與批次目錄前綴，例如 2026-12-11_0800。"""
        return self.taipei_dt.strftime("%Y-%m-%d_%H%M")

    @property
    def summary_time(self) -> str:
        """摘要顯示時間，例如 2026-12-11 08:00。"""
        return self.taipei_dt.strftime("%Y-%m-%d %H:%M")


def now_dual_tz(now_utc: datetime | None = None) -> RunTimestamp:
    """取得當下的 UTC 與台北時間（Asia/Taipei）。"""
    if now_utc is None:
        utc_dt = datetime.now(UTC_TZ)
    else:
        utc_dt = now_utc.astimezone(UTC_TZ) if now_utc.tzinfo else now_utc.replace(tzinfo=UTC_TZ)
    taipei_dt = utc_dt.astimezone(TAIPEI_TZ)
    return RunTimestamp(utc_dt=utc_dt, taipei_dt=taipei_dt)


def roc_to_ad_date(raw: str | int | None) -> str | None:
    """將民國年日期字串轉換為西元 YYYY-MM-DD。

    支援格式：
    - 7 碼無分隔：1151210 -> 2026-12-10
    - 6 碼無分隔：991210 -> 2010-12-10
    - 斜線或連字號分隔：115/12/10、115-12-10 -> 2026-12-10
    - 已為西元日期：20261210、2026-12-10 -> 2026-12-10
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None

    # 已為標準西元 YYYY-MM-DD 或 YYYY/MM/DD
    ad_sep = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", text)
    if ad_sep:
        year, month, day = (int(ad_sep.group(1)), int(ad_sep.group(2)), int(ad_sep.group(3)))
        return f"{year:04d}-{month:02d}-{day:02d}"

    # 8 碼純數字西元 YYYYMMDD
    if re.fullmatch(r"\d{8}", text):
        year, month, day = int(text[:4]), int(text[4:6]), int(text[6:8])
        return f"{year:04d}-{month:02d}-{day:02d}"

    # 分隔符民國年 YYY/MM/DD 或 YYY-MM-DD
    roc_sep = re.fullmatch(r"(\d{2,3})[/-](\d{1,2})[/-](\d{1,2})", text)
    if roc_sep:
        year = int(roc_sep.group(1)) + 1911
        month, day = int(roc_sep.group(2)), int(roc_sep.group(3))
        return f"{year:04d}-{month:02d}-{day:02d}"

    # 6 或 7 碼純數字民國年（例如 991210 或 1151210）
    if re.fullmatch(r"\d{6,7}", text):
        roc_year = int(text[:-4])
        month = int(text[-4:-2])
        day = int(text[-2:])
        return f"{roc_year + 1911:04d}-{month:02d}-{day:02d}"

    return text


def format_size(num_bytes: int) -> str:
    """將位元組數轉為適合摘要回報的易讀大小字串。"""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def safe_float(value: object) -> float | None:
    """安全轉換數值字串（含千分位逗號與空白），失敗時回傳 None。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "--", "N/A", "null", "None"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def safe_int(value: object) -> int | None:
    """安全轉換整數字串，失敗時回傳 None。"""
    num = safe_float(value)
    if num is None:
        return None
    return int(round(num))
