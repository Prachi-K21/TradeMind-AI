"""Deterministic tests for Stage 4.6 Gemini API rate limiting & quota protection.

Uses an injected controllable FakeClock and threading.Barrier (zero time.sleep delays)
to verify:
1. Default settings (10 requests / 60s) and requests within configured limits succeed.
2. Exceeding the limit returns HTTP 429 with a clear message and accurate Retry-After header.
3. Rejected requests never invoke Gemini and never create SQLite conversation messages.
4. Requests succeed again once the sliding window expires.
5. Different client IPs (Request.client.host) have independent limits; X-Forwarded-For is ignored.
6. Concurrent requests cannot bypass the limit due to race conditions.
7. Validation-rejected requests (422 / 404 / 503) do not consume chat quota slots.
8. Health, conversation history, overview, journal, and signal endpoints are unaffected.
9. Existing Gemini provider errors (502) and upstream Gemini quota errors (429) are preserved.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from threading import Barrier
from types import SimpleNamespace
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.main import app
import app.routes.assistant as assistant_route
import app.routes.research as research_route
from assistant.gemini_client import GeminiResearchClient
from assistant.rate_limiter import SlidingWindowRateLimiter


class _FakeClock:
    """Deterministic monotonic clock controllable by tests without sleeps."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)


class _SpyInteractionsAPI:
    def __init__(self, handler=None) -> None:
        self._handler = handler
        self.calls: List[Dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._handler is not None:
            return await self._handler(**kwargs)
        return SimpleNamespace(output_text="Grounded historical research response.")


def _make_fake_sdk(handler=None) -> Any:
    interactions = _SpyInteractionsAPI(handler=handler)
    models = SimpleNamespace()
    return SimpleNamespace(aio=SimpleNamespace(interactions=interactions, models=models))


def _setup_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    limit: int = 3,
    window_seconds: int = 60,
    fake_sdk: Any = None,
    api_key: str | None = "fake-secret-key-never-exposed",
    clock: _FakeClock | None = None,
):
    db_file = tmp_path / "rate_limit_test.db"
    monkeypatch.setattr(research_route, "get_research_db_path", lambda: db_file)

    fake_clock = clock or _FakeClock()
    limiter = SlidingWindowRateLimiter(clock=fake_clock)
    monkeypatch.setattr(assistant_route, "get_chat_rate_limiter", lambda: limiter)

    test_settings = Settings(
        gemini_api_key=api_key,
        gemini_model="gemini-3.5-flash-lite",
        gemini_timeout_seconds=5.0,
        assistant_rate_limit_requests=limit,
        assistant_rate_limit_window_seconds=window_seconds,
    )
    monkeypatch.setattr(assistant_route, "get_assistant_settings", lambda: test_settings)

    sdk = fake_sdk if fake_sdk is not None else _make_fake_sdk()
    if api_key is None and fake_sdk is None:
        monkeypatch.setattr(assistant_route, "get_gemini_client", lambda s: GeminiResearchClient(s))
    else:
        monkeypatch.setattr(
            assistant_route,
            "get_gemini_client",
            lambda s: GeminiResearchClient(s, sdk_client=sdk),
        )

    return fake_clock, limiter, sdk


def _create_conv(client: TestClient, title: str = "Rate Limit Test") -> int:
    res = client.post("/api/research/conversations", json={"title": title})
    assert res.status_code == 201
    return int(res.json()["id"])


def test_default_rate_limit_settings_match_10_per_minute() -> None:
    defaults = Settings()
    assert defaults.assistant_rate_limit_requests == 10
    assert defaults.assistant_rate_limit_window_seconds == 60


def test_requests_within_limit_succeed_and_excess_returns_429_without_calling_gemini_or_persisting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock, _, sdk = _setup_env(tmp_path, monkeypatch, limit=3, window_seconds=60)
    client = TestClient(app, client=("198.51.100.10", 50000))
    conv_id = _create_conv(client)

    # First 3 requests within the 60s sliding window succeed
    for i in range(3):
        clock.advance(5.0 if i > 0 else 0.0)
        res = client.post(
            "/api/assistant/chat",
            json={"conversation_id": conv_id, "message": f"Research question #{i + 1}"},
        )
        assert res.status_code == 200

    assert len(sdk.aio.interactions.calls) == 3

    # Advance 12 more seconds (total elapsed since req #1 = 22s -> 38s remaining)
    clock.advance(12.0)
    rejected = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "4th question should be rate limited"},
    )
    assert rejected.status_code == 429
    assert "Retry-After" in rejected.headers
    assert int(rejected.headers["Retry-After"]) == 38
    assert "too quickly" in rejected.json()["detail"].lower()
    assert "fake-secret-key-never-exposed" not in rejected.text

    # Gemini must NOT have been called and no extra messages persisted in SQLite
    assert len(sdk.aio.interactions.calls) == 3
    detail = client.get(f"/api/research/conversations/{conv_id}").json()
    assert len(detail["messages"]) == 6  # 3 user + 3 assistant messages only

    # Advance past the 60s window for req #1 (+39s -> 61s since req #1) -> slot opens
    clock.advance(39.0)
    recovered = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "Question after window expiry"},
    )
    assert recovered.status_code == 200
    assert len(sdk.aio.interactions.calls) == 4


def test_client_ips_are_isolated_and_x_forwarded_for_is_not_trusted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, sdk = _setup_env(tmp_path, monkeypatch, limit=2, window_seconds=60)
    client_a = TestClient(app, client=("203.0.113.1", 50001))
    client_b = TestClient(app, client=("203.0.113.2", 50002))
    conv_id = _create_conv(client_a)

    # Exhaust IP A's 2-request limit
    assert client_a.post("/api/assistant/chat", json={"conversation_id": conv_id, "message": "A1"}).status_code == 200
    assert client_a.post("/api/assistant/chat", json={"conversation_id": conv_id, "message": "A2"}).status_code == 200

    # Spoofing X-Forwarded-For from IP A must NOT bypass IP A's limit
    spoofed = client_a.post(
        "/api/assistant/chat",
        headers={"X-Forwarded-For": "10.99.99.99"},
        json={"conversation_id": conv_id, "message": "A3 spoofed header"},
    )
    assert spoofed.status_code == 429
    assert len(sdk.aio.interactions.calls) == 2

    # Different actual peer IP B still has its own independent quota
    resp_b = client_b.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "B1 independent IP"},
    )
    assert resp_b.status_code == 200
    assert len(sdk.aio.interactions.calls) == 3


def test_concurrent_requests_cannot_bypass_rate_limit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Direct multi-threaded SlidingWindowRateLimiter atomicity stress test
    clock = _FakeClock(500.0)
    limiter = SlidingWindowRateLimiter(clock=clock)
    barrier = Barrier(12, timeout=5.0)

    def _hammer():
        barrier.wait()
        return limiter.check_and_consume("192.0.2.50", max_requests=4, window_seconds=60)

    with ThreadPoolExecutor(max_workers=12) as pool:
        decisions = [f.result(timeout=5.0) for f in [pool.submit(_hammer) for _ in range(12)]]

    allowed = [d for d in decisions if d.allowed]
    denied = [d for d in decisions if not d.allowed]
    assert len(allowed) == 4
    assert len(denied) == 8
    assert all(d.retry_after_seconds == 60 for d in denied)

    # 2. End-to-end concurrent HTTP POST /api/assistant/chat test
    _, _, sdk = _setup_env(tmp_path, monkeypatch, limit=3, window_seconds=60)
    seed_client = TestClient(app, client=("192.0.2.77", 50000))
    conv_id = _create_conv(seed_client)

    http_barrier = Barrier(7, timeout=10.0)

    def _post_chat(idx: int):
        local_client = TestClient(app, client=("192.0.2.77", 50000 + idx))
        http_barrier.wait()
        return local_client.post(
            "/api/assistant/chat",
            json={"conversation_id": conv_id, "message": f"Concurrent Q{idx}"},
        )

    with ThreadPoolExecutor(max_workers=7) as pool:
        responses = [f.result(timeout=20.0) for f in [pool.submit(_post_chat, i) for i in range(7)]]

    statuses = [r.status_code for r in responses]
    assert statuses.count(200) == 3
    assert statuses.count(429) == 4
    assert len(sdk.aio.interactions.calls) == 3
    for r in responses:
        if r.status_code == 429:
            assert int(r.headers["Retry-After"]) >= 1


def test_validation_errors_not_counted_and_non_chat_endpoints_unaffected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, sdk = _setup_env(tmp_path, monkeypatch, limit=1, window_seconds=60)
    client = TestClient(app, client=("198.51.100.44", 51000))
    conv_id = _create_conv(client)

    # Validation failures (422 empty, 422 oversized, 404 bad conversation_id) must NOT consume quota
    assert client.post("/api/assistant/chat", json={"conversation_id": conv_id, "message": ""}).status_code == 422
    assert client.post("/api/assistant/chat", json={"conversation_id": conv_id, "message": "   "}).status_code == 422
    assert client.post("/api/assistant/chat", json={"conversation_id": 999999, "message": "Hi"}).status_code == 404
    assert len(sdk.aio.interactions.calls) == 0

    # Valid chat #1 succeeds and consumes the 1-request limit
    assert client.post("/api/assistant/chat", json={"conversation_id": conv_id, "message": "Valid #1"}).status_code == 200
    # Valid chat #2 is rate-limited
    assert client.post("/api/assistant/chat", json={"conversation_id": conv_id, "message": "Valid #2"}).status_code == 429

    # Non-chat endpoints remain completely unaffected while chat is rate-limited
    assert client.get("/api/assistant/health").status_code == 200
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/research/conversations").status_code == 200
    assert client.get(f"/api/research/conversations/{conv_id}").status_code == 200
    assert client.get("/api/research/overview").status_code == 200
    assert client.get("/api/research/journal").status_code == 200
    assert client.get("/api/research/signals?limit=5").status_code == 200


def test_upstream_gemini_provider_and_quota_errors_retain_existing_behavior(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Upstream provider failure -> HTTP 502 (not masked by rate limiter)
    async def _fail_provider(**kwargs):
        raise RuntimeError("Upstream provider crash")

    _setup_env(tmp_path, monkeypatch, limit=5, window_seconds=60, fake_sdk=_make_fake_sdk(_fail_provider))
    client = TestClient(app, client=("198.51.100.88", 52000))
    conv_id = _create_conv(client)
    r_502 = client.post("/api/assistant/chat", json={"conversation_id": conv_id, "message": "Trigger 502"})
    assert r_502.status_code == 502
    assert "Retry-After" not in r_502.headers

    # 2. Upstream Gemini quota error -> HTTP 429 with existing Gemini quota message
    class _UpstreamQuotaErr(Exception):
        code = 429

    async def _fail_quota(**kwargs):
        raise _UpstreamQuotaErr("RESOURCE_EXHAUSTED")

    _setup_env(tmp_path, monkeypatch, limit=5, window_seconds=60, fake_sdk=_make_fake_sdk(_fail_quota))
    conv_id_2 = _create_conv(client, "Upstream Quota Thread")
    r_429 = client.post("/api/assistant/chat", json={"conversation_id": conv_id_2, "message": "Trigger quota"})
    assert r_429.status_code == 429
    assert "quota" in r_429.json()["detail"].lower()
