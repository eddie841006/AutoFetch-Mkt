"""Google Drive v3 唯讀同步器（供 GitHub Actions 或本機拉取每日排程檔案）。

僅需唯讀權限（`drive.readonly`）之 Service Account JSON 即可從 Google Drive
下載 `01_muse_data/llm_daily/` 與 `02_gemini_briefs/` 的最新與歸檔檔案。
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"
DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
GOOGLE_DOC_MIME = "application/vnd.google-apps.document"
GOOGLE_FOLDER_MIME = "application/vnd.google-apps.folder"
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# 預設對應 prompts/README.md 規範之 AI_Daily_Financial_Analysis 目錄 ID 與 idea_money 點子庫 ID
DEFAULT_GDRIVE_FOLDERS = {
    "llm_latest": "18jeuAIUR9w13dnTHIvv9906mdE-JS1-8",
    "llm_archive": "1DhrxbUCVUTSaDTKsJu2SsSLJ0QuvZO9E",
    "briefs_latest": "14mkGsWWllVupVeN0pE7k7AKJ1GsxP_du",
    "briefs_archive": "1vY7CJRyTLlqY9AI2iFcHB8ZYT4ch4ziR",
    "ideas": "1czNcgsnV82rz19jyGuC9i_0o8Sstsk8j",
}


@dataclass(frozen=True)
class GDriveFolderConfig:
    llm_latest_id: str
    llm_archive_id: str
    briefs_latest_id: str
    briefs_archive_id: str
    ideas_folder_id: str = DEFAULT_GDRIVE_FOLDERS["ideas"]

    @classmethod
    def from_env(cls) -> GDriveFolderConfig:
        return cls(
            llm_latest_id=os.getenv("GDRIVE_LLM_LATEST_ID") or DEFAULT_GDRIVE_FOLDERS["llm_latest"],
            llm_archive_id=os.getenv("GDRIVE_LLM_ARCHIVE_ID")
            or DEFAULT_GDRIVE_FOLDERS["llm_archive"],
            briefs_latest_id=os.getenv("GDRIVE_BRIEFS_LATEST_ID")
            or DEFAULT_GDRIVE_FOLDERS["briefs_latest"],
            briefs_archive_id=os.getenv("GDRIVE_BRIEFS_ARCHIVE_ID")
            or DEFAULT_GDRIVE_FOLDERS["briefs_archive"],
            ideas_folder_id=os.getenv("GDRIVE_IDEAS_FOLDER_ID") or DEFAULT_GDRIVE_FOLDERS["ideas"],
        )


def load_service_account_info() -> dict[str, Any]:
    """從環境變數載入 Google Service Account JSON 內容。"""
    raw_json = os.getenv("GDRIVE_SERVICE_ACCOUNT_JSON", "").strip()
    if raw_json:
        info = json.loads(raw_json)
        if not isinstance(info, dict):
            raise ValueError("GDRIVE_SERVICE_ACCOUNT_JSON 必須為 JSON 物件")
        return info

    file_path = os.getenv("GDRIVE_SERVICE_ACCOUNT_FILE", "").strip()
    if file_path:
        p = Path(file_path)
        if not p.exists():
            raise FileNotFoundError(f"找不到 Service Account 檔案：{p}")
        info = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(info, dict):
            raise ValueError("Service Account 檔案內容必須為 JSON 物件")
        return info

    raise RuntimeError(
        "尚未設定 Google Drive 憑證：請提供環境變數 GDRIVE_SERVICE_ACCOUNT_JSON "
        "或 GDRIVE_SERVICE_ACCOUNT_FILE"
    )


def mint_readonly_access_token(service_account_info: dict[str, Any]) -> str:
    """使用 google-auth 取得唯讀 Google Drive Access Token。"""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
    except ImportError as exc:
        raise RuntimeError(
            f"缺少 Google Drive 驗證依賴（{exc}），請執行 `uv sync --extra gdrive`"
        ) from exc

    creds = service_account.Credentials.from_service_account_info(
        service_account_info,
        scopes=[DRIVE_READONLY_SCOPE],
    )
    creds.refresh(Request())
    if not creds.token:
        raise RuntimeError("無法取得 Google Drive Access Token")
    return str(creds.token)


class GoogleDriveReadonlyClient:
    """輕量級 Google Drive v3 唯讀下載用戶端（基於 httpx，方便單元測試）。"""

    def __init__(self, access_token: str, timeout: float = 35.0) -> None:
        self._client = httpx.Client(
            base_url=DRIVE_API_BASE,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=timeout,
            follow_redirects=True,
        )

    def __enter__(self) -> GoogleDriveReadonlyClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _get_with_retry(self, url: str, *, params: dict[str, str]) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = self._client.get(url, params=params)
                if resp.status_code >= 500 and attempt < 2:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                return resp
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    def list_children(self, folder_id: str) -> list[dict[str, Any]]:
        """列出指定資料夾底下的直接子項目（自動分頁與瞬斷重試）。"""
        items: list[dict[str, Any]] = []
        page_token: str | None = None
        while True:
            params: dict[str, str] = {
                "q": f"'{folder_id}' in parents and trashed = false",
                "fields": "nextPageToken,files(id,name,mimeType,modifiedTime)",
                "pageSize": "100",
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            }
            if page_token:
                params["pageToken"] = page_token
            resp = self._get_with_retry("/files", params=params)
            resp.raise_for_status()
            payload = resp.json()
            items.extend(payload.get("files", []))
            page_token = payload.get("nextPageToken")
            if not page_token:
                break
        return items

    def download_file_bytes(
        self,
        file_id: str,
        mime_type: str,
        *,
        prefer_markdown: bool = False,
    ) -> bytes:
        """下載一般檔案，或將 Google Docs 匯出為純文字／Markdown。"""
        if mime_type == GOOGLE_DOC_MIME:
            primary = "text/markdown" if prefer_markdown else "text/plain"
            secondary = "text/plain" if prefer_markdown else "text/markdown"
            resp = self._get_with_retry(
                f"/files/{file_id}/export",
                params={"mimeType": primary},
            )
            if resp.status_code >= 400:
                resp = self._get_with_retry(
                    f"/files/{file_id}/export",
                    params={"mimeType": secondary},
                )
            resp.raise_for_status()
            return resp.content

        resp = self._get_with_retry(
            f"/files/{file_id}",
            params={"alt": "media", "supportsAllDrives": "true"},
        )
        resp.raise_for_status()
        return resp.content


def _normalize_target_filename(name: str, mime_type: str) -> str | None:
    lower = name.lower()
    if lower.endswith((".json", ".md")):
        return name
    if mime_type == GOOGLE_DOC_MIME:
        return f"{name}.md"
    return None


def _download_folder_files(
    client: GoogleDriveReadonlyClient,
    folder_id: str,
    target_dir: Path,
    *,
    prefer_markdown: bool = False,
) -> int:
    if not folder_id:
        return 0
    target_dir.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    for item in client.list_children(folder_id):
        mime = str(item.get("mimeType", ""))
        if mime == GOOGLE_FOLDER_MIME:
            continue
        filename = _normalize_target_filename(str(item.get("name", "")), mime)
        if not filename:
            continue
        content = client.download_file_bytes(
            str(item["id"]),
            mime,
            prefer_markdown=prefer_markdown,
        )
        (target_dir / filename).write_bytes(content)
        downloaded += 1
    return downloaded


def _download_archive_dates(
    client: GoogleDriveReadonlyClient,
    archive_folder_id: str,
    target_root: Path,
    max_days: int,
) -> tuple[int, list[str]]:
    if not archive_folder_id:
        return 0, []
    children = client.list_children(archive_folder_id)
    date_folders = [
        item
        for item in children
        if item.get("mimeType") == GOOGLE_FOLDER_MIME and _DATE_RE.match(str(item.get("name", "")))
    ]
    date_folders.sort(key=lambda item: str(item["name"]), reverse=True)
    selected = date_folders[:max_days] if max_days > 0 else date_folders

    total_files = 0
    synced_dates: list[str] = []
    for folder in selected:
        date_str = str(folder["name"])
        count = _download_folder_files(client, str(folder["id"]), target_root / date_str)
        if count > 0:
            synced_dates.append(date_str)
            total_files += count
    return total_files, synced_dates


def sync_from_gdrive(
    staging_dir: Path,
    *,
    folder_config: GDriveFolderConfig | None = None,
    access_token: str | None = None,
    max_archive_days: int = 30,
) -> dict[str, Any]:
    """從 Google Drive 同步 llm_daily 與 briefs 至本機暫存目錄。"""
    cfg = folder_config or GDriveFolderConfig.from_env()
    token = access_token or mint_readonly_access_token(load_service_account_info())

    llm_root = staging_dir / "llm_daily"
    briefs_root = staging_dir / "briefs"
    ideas_root = staging_dir / "idea_money"
    ideas_cnt = 0
    ideas_warning: str | None = None

    with GoogleDriveReadonlyClient(token) as client:
        llm_latest_cnt = _download_folder_files(client, cfg.llm_latest_id, llm_root / "latest")
        llm_arch_cnt, llm_dates = _download_archive_dates(
            client, cfg.llm_archive_id, llm_root / "archive", max_archive_days
        )
        briefs_latest_cnt = _download_folder_files(
            client, cfg.briefs_latest_id, briefs_root / "latest"
        )
        briefs_arch_cnt, briefs_dates = _download_archive_dates(
            client, cfg.briefs_archive_id, briefs_root / "archive", max_archive_days
        )
        # idea_money 採獨立容錯下載（以 text/markdown 匯出保留所有官方連結；若尚未分享資料夾不中斷主站同步）
        if cfg.ideas_folder_id:
            try:
                ideas_cnt = _download_folder_files(
                    client,
                    cfg.ideas_folder_id,
                    ideas_root,
                    prefer_markdown=True,
                )
            except Exception as exc:  # noqa: BLE001
                ideas_warning = str(exc)

    return {
        "llm_daily_dir": str(llm_root),
        "briefs_dir": str(briefs_root),
        "ideas_dir": str(ideas_root),
        "files_downloaded": llm_latest_cnt + llm_arch_cnt + briefs_latest_cnt + briefs_arch_cnt + ideas_cnt,
        "ideas_files_downloaded": ideas_cnt,
        "ideas_warning": ideas_warning,
        "llm_archive_dates": llm_dates,
        "briefs_archive_dates": briefs_dates,
    }
