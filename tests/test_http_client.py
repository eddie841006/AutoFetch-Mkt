"""測試 ResilientHttpClient 的重試、429 60s 退避、403/451 不重試與標頭策略。"""

from __future__ import annotations

import httpx
import pytest
import respx

from autofetch_mkt.http_client import (
    BlockedRequestError,
    HttpFetchError,
    RateLimitError,
    ResilientHttpClient,
)


@respx.mock
def test_403_and_451_do_not_retry() -> None:
    sleeps: list[float] = []
    route_403 = respx.get("https://example.test/bybit").mock(return_value=httpx.Response(403))
    route_451 = respx.get("https://example.test/fapi").mock(return_value=httpx.Response(451))

    with ResilientHttpClient(sleep_fn=sleeps.append) as client:
        with pytest.raises(BlockedRequestError) as exc403:
            client.get_json("https://example.test/bybit")
        assert exc403.value.status_code == 403

        with pytest.raises(BlockedRequestError) as exc451:
            client.get_json("https://example.test/fapi")
        assert exc451.value.status_code == 451

    assert route_403.call_count == 1
    assert route_451.call_count == 1
    assert sleeps == []


@respx.mock
def test_429_backs_off_60s_once_then_skips() -> None:
    sleeps: list[float] = []
    route = respx.get("https://example.test/rate").mock(return_value=httpx.Response(429))

    with ResilientHttpClient(rate_limit_backoff_sec=60.0, sleep_fn=sleeps.append) as client:
        with pytest.raises(RateLimitError) as exc:
            client.get_json("https://example.test/rate")
        assert exc.value.status_code == 429

    assert route.call_count == 2
    assert sleeps == [60.0]


@respx.mock
def test_429_recovers_after_single_backoff() -> None:
    sleeps: list[float] = []
    route = respx.get("https://example.test/rate-ok").mock(
        side_effect=[
            httpx.Response(429),
            httpx.Response(200, json={"ok": True}),
        ]
    )

    with ResilientHttpClient(rate_limit_backoff_sec=60.0, sleep_fn=sleeps.append) as client:
        resp = client.get_json("https://example.test/rate-ok")

    assert resp.status_code == 200
    assert resp.data == {"ok": True}
    assert route.call_count == 2
    assert sleeps == [60.0]


@respx.mock
def test_5xx_and_timeout_retry_max_2_times() -> None:
    sleeps: list[float] = []
    route_503 = respx.get("https://example.test/err").mock(return_value=httpx.Response(503))

    with ResilientHttpClient(max_retries=2, retry_delay_sec=6.0, sleep_fn=sleeps.append) as client:
        with pytest.raises(HttpFetchError) as exc:
            client.get_json("https://example.test/err")
        assert exc.value.status_code == 503

    assert route_503.call_count == 3  # 1 次初始 + 最多 2 次重試
    assert sleeps == [6.0, 6.0]


@respx.mock
def test_default_and_custom_headers() -> None:
    captured_ua: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_ua.append(request.headers.get("user-agent", ""))
        return httpx.Response(200, json={"status": "ok"})

    respx.get("https://example.test/ua").mock(side_effect=_handler)

    with ResilientHttpClient(default_user_agent="ball-crawler/1.0") as client:
        client.get_json("https://example.test/ua")
        client.get_json(
            "https://example.test/ua",
            headers={"User-Agent": "AutoFetchMkt/1.0 (dev@test.tw)"},
        )

    assert captured_ua == ["ball-crawler/1.0", "AutoFetchMkt/1.0 (dev@test.tw)"]


def test_sanitize_no_proxy_with_bracketed_ipv6(monkeypatch: pytest.MonkeyPatch) -> None:
    """驗證 NO_PROXY 含 [::1] 等中括號 IPv6 時，ResilientHttpClient 建立不會拋 InvalidURL。"""
    import os

    raw = "localhost,127.0.0.1,::1,[::1],198.19.0.1,[fd8b:4f84:7d32:99::1]"
    monkeypatch.setenv("NO_PROXY", raw)
    monkeypatch.setenv("no_proxy", raw)

    with ResilientHttpClient() as client:
        assert client is not None

    assert os.environ["NO_PROXY"] == "localhost,127.0.0.1,::1,198.19.0.1"
    assert os.environ["no_proxy"] == "localhost,127.0.0.1,::1,198.19.0.1"
