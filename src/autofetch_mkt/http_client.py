"""具備逾時、重試、429 退避、403/451 不重試與節流保護的 HTTP 請求引擎。"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx


def sanitize_no_proxy_env() -> None:
    """清理 NO_PROXY / no_proxy 中帶中括號的 IPv6 項目（如 [::1]、[fd8b:...]）。

    httpx 0.29 在建立 Client（trust_env=True）解析 NO_PROXY 時，會將 `[::1]` 誤判為
    無效 port `':1]'` 而拋出 `httpx.InvalidURL`。此函式僅剔除以 `[` 開頭的中括號項目，
    保留其餘直連規則（如 localhost、127.0.0.1、::1）與 HTTP_PROXY / HTTPS_PROXY 設定。
    """
    for key in ("NO_PROXY", "no_proxy"):
        val = os.environ.get(key)
        if not val:
            continue
        cleaned_parts = [
            part.strip()
            for part in val.split(",")
            if part.strip() and not part.strip().startswith("[")
        ]
        cleaned = ",".join(cleaned_parts)
        if cleaned != val:
            os.environ[key] = cleaned


class HttpFetchError(Exception):
    """HTTP 請求失敗基礎例外。"""

    def __init__(self, message: str, *, status_code: int | None = None, url: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.url = url


class BlockedRequestError(HttpFetchError):
    """遇到 403 / 451（地區或機器被擋），依規範不重試直接跳過。"""


class RateLimitError(HttpFetchError):
    """遇到 429 且退避重試一次後仍被限流。"""


@dataclass(frozen=True)
class HttpResponse:
    """標準化 HTTP 回應結果。"""

    url: str
    status_code: int
    data: Any
    elapsed_sec: float


class ResilientHttpClient:
    """封裝 httpx.Client，實作指南 §5.2、§5.3、§5.5 所有防封與重試規則。"""

    BLOCKED_STATUS_CODES = {403, 451}
    RETRYABLE_STATUS_CODES = {408, 500, 502, 503, 504}

    def __init__(
        self,
        *,
        timeout_sec: float = 35.0,
        max_retries: int = 2,
        retry_delay_sec: float = 6.0,
        rate_limit_backoff_sec: float = 60.0,
        default_user_agent: str = "ball-crawler/1.0",
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
        client: httpx.Client | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.timeout_sec = max(timeout_sec, 30.0)
        self.max_retries = min(max(max_retries, 0), 2)
        self.retry_delay_sec = retry_delay_sec
        self.rate_limit_backoff_sec = rate_limit_backoff_sec
        self.default_user_agent = default_user_agent
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._logger = logger or logging.getLogger("autofetch_mkt.http")
        self._last_request_at: dict[str, float] = {}
        self._owns_client = client is None
        if client is None:
            sanitize_no_proxy_env()
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(self.timeout_sec),
            follow_redirects=True,
            headers={"User-Agent": self.default_user_agent, "Accept": "application/json"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> ResilientHttpClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _apply_throttle(self, url: str, min_interval_sec: float, throttle_key: str | None) -> None:
        if min_interval_sec <= 0:
            return
        key = throttle_key or urlparse(url).netloc
        now = self._clock()
        last = self._last_request_at.get(key)
        if last is not None:
            wait = min_interval_sec - (now - last)
            if wait > 0:
                self._sleep(wait)
        self._last_request_at[key] = self._clock()

    def _request_raw(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any | None = None,
        headers: dict[str, str] | None = None,
        timeout_sec: float | None = None,
        min_interval_sec: float = 0.0,
        throttle_key: str | None = None,
        default_accept: str = "application/json",
    ) -> tuple[httpx.Response, float]:
        """共用底層請求：自動處理節流、逾時、重試、429 60s 退避與 403/451 不重試。"""
        merged_headers = {"User-Agent": self.default_user_agent, "Accept": default_accept}
        if headers:
            merged_headers.update(headers)

        req_timeout = max(timeout_sec, 30.0) if timeout_sec is not None else self.timeout_sec

        general_retries = 0
        rate_limit_retried = False

        while True:
            self._apply_throttle(url, min_interval_sec, throttle_key)
            started = self._clock()
            try:
                resp = self._client.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    json=json_body,
                    headers=merged_headers,
                    timeout=req_timeout,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if general_retries < self.max_retries:
                    general_retries += 1
                    self._logger.warning(
                        "請求異常（%s），%s 秒後進行第 %d/%d 次重試：%s",
                        type(exc).__name__,
                        self.retry_delay_sec,
                        general_retries,
                        self.max_retries,
                        url,
                    )
                    self._sleep(self.retry_delay_sec)
                    continue
                raise HttpFetchError(
                    f"連線或逾時失敗（{type(exc).__name__}: {exc}）",
                    status_code=None,
                    url=url,
                ) from exc

            elapsed = self._clock() - started
            status = resp.status_code

            if status in self.BLOCKED_STATUS_CODES:
                raise BlockedRequestError(
                    f"HTTP {status}（來源拒絕或地區受限，依規範不重試）",
                    status_code=status,
                    url=str(resp.url),
                )

            if status == 429:
                if not rate_limit_retried:
                    rate_limit_retried = True
                    self._logger.warning(
                        "收到 HTTP 429，依規範退避 %s 秒後重試 1 次：%s",
                        self.rate_limit_backoff_sec,
                        resp.url,
                    )
                    self._sleep(self.rate_limit_backoff_sec)
                    continue
                raise RateLimitError(
                    "HTTP 429（退避重試後仍限流，已跳過）",
                    status_code=429,
                    url=str(resp.url),
                )

            if status in self.RETRYABLE_STATUS_CODES:
                if general_retries < self.max_retries:
                    general_retries += 1
                    self._logger.warning(
                        "收到 HTTP %d，%s 秒後進行第 %d/%d 次重試：%s",
                        status,
                        self.retry_delay_sec,
                        general_retries,
                        self.max_retries,
                        resp.url,
                    )
                    self._sleep(self.retry_delay_sec)
                    continue
                raise HttpFetchError(
                    f"HTTP {status}（重試 {self.max_retries} 次後仍失敗）",
                    status_code=status,
                    url=str(resp.url),
                )

            if status < 200 or status >= 300:
                snippet = resp.text[:200].replace("\n", " ").strip()
                raise HttpFetchError(
                    f"HTTP {status}：{snippet or '非預期回應'}",
                    status_code=status,
                    url=str(resp.url),
                )

            return resp, elapsed

    def request_json(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any | None = None,
        headers: dict[str, str] | None = None,
        timeout_sec: float | None = None,
        min_interval_sec: float = 0.0,
        throttle_key: str | None = None,
    ) -> HttpResponse:
        """發送 HTTP 請求並解析 JSON，自動處理節流、逾時、重試與 429/403/451。"""
        resp, elapsed = self._request_raw(
            method,
            url,
            params=params,
            json_body=json_body,
            headers=headers,
            timeout_sec=timeout_sec,
            min_interval_sec=min_interval_sec,
            throttle_key=throttle_key,
            default_accept="application/json",
        )
        try:
            payload = resp.json()
        except ValueError as exc:
            raise HttpFetchError(
                f"JSON 解析失敗（HTTP {resp.status_code}）：{exc}",
                status_code=resp.status_code,
                url=str(resp.url),
            ) from exc

        return HttpResponse(
            url=str(resp.url),
            status_code=resp.status_code,
            data=payload,
            elapsed_sec=round(elapsed, 3),
        )

    def get_text(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout_sec: float | None = None,
        min_interval_sec: float = 0.0,
        throttle_key: str | None = None,
    ) -> HttpResponse:
        """發送 GET 請求並回傳純文字內容。"""
        resp, elapsed = self._request_raw(
            "GET",
            url,
            params=params,
            headers=headers,
            timeout_sec=timeout_sec,
            min_interval_sec=min_interval_sec,
            throttle_key=throttle_key,
            default_accept="text/plain, */*",
        )
        return HttpResponse(
            url=str(resp.url),
            status_code=resp.status_code,
            data=resp.text,
            elapsed_sec=round(elapsed, 3),
        )

    def get_bytes(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout_sec: float | None = None,
        min_interval_sec: float = 0.0,
        throttle_key: str | None = None,
    ) -> HttpResponse:
        """發送 GET 請求並回傳原始位元組（例如 Dukascopy .bi5 壓縮檔）。"""
        resp, elapsed = self._request_raw(
            "GET",
            url,
            params=params,
            headers=headers,
            timeout_sec=timeout_sec,
            min_interval_sec=min_interval_sec,
            throttle_key=throttle_key,
            default_accept="application/octet-stream, */*",
        )
        return HttpResponse(
            url=str(resp.url),
            status_code=resp.status_code,
            data=resp.content,
            elapsed_sec=round(elapsed, 3),
        )

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout_sec: float | None = None,
        min_interval_sec: float = 0.0,
        throttle_key: str | None = None,
    ) -> HttpResponse:
        return self.request_json(
            "GET",
            url,
            params=params,
            headers=headers,
            timeout_sec=timeout_sec,
            min_interval_sec=min_interval_sec,
            throttle_key=throttle_key,
        )

    def post_json(
        self,
        url: str,
        *,
        json_body: Any,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout_sec: float | None = None,
        min_interval_sec: float = 0.0,
        throttle_key: str | None = None,
    ) -> HttpResponse:
        return self.request_json(
            "POST",
            url,
            params=params,
            json_body=json_body,
            headers=headers,
            timeout_sec=timeout_sec,
            min_interval_sec=min_interval_sec,
            throttle_key=throttle_key,
        )
