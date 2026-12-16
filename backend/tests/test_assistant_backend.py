"""Comprehensive mocked unit & API tests for Module B9.2 Stage 1 Gemini Research Assistant.

No real GEMINI_API_KEY or external network calls are used.
Covers:
1. Missing API key (health=misconfigured, chat=503, zero key leakage)
2. Successful grounded chat via official Interactions API with store=False
3. Stateless generate_content fallback when Interactions API is unsupported
4. Gemini provider failure (502, secret-free) and quota error (429)
5. Strict timeout handling (504)
6. Invalid conversation ID (404)
7. Empty, whitespace, and oversized message validation (422)
8. Bounded conversation history window & SQLite persistence with evidence_metadata
9. Context retrieval across B5/B6/B8.1/SQLite journal
10. No fabricated evidence when underlying B5/B6/B8.1 sources are unavailable
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any, Dict, List

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.main import app
import app.routes.assistant as assistant_route
import app.routes.research as research_route
from app.services.regime_service import clear_regime_cache
from assistant.gemini_client import GeminiResearchClient

client = TestClient(app)


class _FakeInteractionsAPI:
    def __init__(self, handler) -> None:
        self._handler = handler
        self.calls: List[Dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return await self._handler(**kwargs)


class _FakeModelsAPI:
    def __init__(self, handler) -> None:
        self._handler = handler
        self.calls: List[Dict[str, Any]] = []

    async def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return await self._handler(**kwargs)


def _make_fake_sdk(*, interactions_handler=None, models_handler=None) -> Any:
    async def _default_interactions(**kwargs):
        return SimpleNamespace(output_text="Grounded historical research summary.")

    async def _default_models(**kwargs):
        return SimpleNamespace(text="Fallback stateless grounded summary.")

    interactions_api = _FakeInteractionsAPI(interactions_handler or _default_interactions)
    models_api = _FakeModelsAPI(models_handler or _default_models)
    aio = SimpleNamespace(interactions=interactions_api, models=models_api)
    return SimpleNamespace(aio=aio)


def _isolate_assistant_env(
    tmp_path: Path,
    monkeypatch,
    *,
    api_key: str | None = "fake-test-key-never-leaked",
    model: str = "gemini-3.5-flash-lite",
    timeout_s: float = 5.0,
    max_history: int = 12,
    fake_sdk: Any = None,
) -> Path:
    db_file = tmp_path / "assistant_test.db"
    monkeypatch.setattr(research_route, "get_research_db_path", lambda: db_file)

    test_settings = Settings(
        gemini_api_key=api_key,
        gemini_model=model,
        gemini_timeout_seconds=timeout_s,
        assistant_max_history_messages=max_history,
    )
    monkeypatch.setattr(assistant_route, "get_assistant_settings", lambda: test_settings)

    if fake_sdk is not None:
        monkeypatch.setattr(
            assistant_route,
            "get_gemini_client",
            lambda s: GeminiResearchClient(s, sdk_client=fake_sdk),
        )
    else:
        monkeypatch.setattr(
            assistant_route,
            "get_gemini_client",
            lambda s: GeminiResearchClient(s),
        )
    return db_file


def _create_conversation(title: str = "Research Thread") -> int:
    resp = client.post("/api/research/conversations", json={"title": title})
    assert resp.status_code == 201
    return int(resp.json()["id"])


def test_missing_api_key_reports_misconfigured_and_blocks_chat_cleanly(tmp_path: Path, monkeypatch) -> None:
    _isolate_assistant_env(tmp_path, monkeypatch, api_key=None, fake_sdk=None)
    conv_id = _create_conversation("Missing Key Check")

    r_health = client.get("/api/assistant/health")
    assert r_health.status_code == 200
    h = r_health.json()
    assert h["status"] == "misconfigured"
    assert h["gemini_configured"] is False
    assert "api_key" not in str(h).lower().replace("gemini_api_key", "")
    assert "single-user" in h["auth_scope_note"].lower()

    r_chat = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "Summarize historical performance."},
    )
    assert r_chat.status_code == 503
    assert "GEMINI_API_KEY" in r_chat.json()["detail"]

    # Ensure no orphaned messages were saved when key was missing
    detail = client.get(f"/api/research/conversations/{conv_id}").json()
    assert detail["messages"] == []


def test_successful_grounded_chat_interactions_stateless_and_sqlite_persistence(
    tmp_path: Path, monkeypatch
) -> None:
    fake_sdk = _make_fake_sdk(
        interactions_handler=lambda **kwargs: asyncio.sleep(
            0,
            result=SimpleNamespace(
                output_text="Observed facts: Signal ST-0001 fired on Coinbase 15m historical data (UNVERIFIED parity)."
            ),
        )
    )
    _isolate_assistant_env(tmp_path, monkeypatch, fake_sdk=fake_sdk)
    clear_regime_cache()

    # Link a journal note to ST-0001 to verify untrusted journal grounding
    r_j = client.post(
        "/api/research/journal",
        json={
            "title": "ST-0001 inspection note",
            "content": "Observed high-volatility sell structure on Coinbase 15m.",
            "signal_id": "ST-0001",
            "direction": "SELL",
            "tags": ["audit"],
        },
    )
    assert r_j.status_code == 201
    journal_id = r_j.json()["id"]

    conv_id = _create_conversation("ST-0001 Deep Dive")
    r_health = client.get("/api/assistant/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ready"
    assert r_health.json()["gemini_configured"] is True

    r_chat = client.post(
        "/api/assistant/chat",
        json={
            "conversation_id": conv_id,
            "message": "Explain why signal ST-0001 fired, its performance context, and my journal note.",
        },
    )
    assert r_chat.status_code == 200
    body = r_chat.json()
    assert body["conversation_id"] == conv_id
    assert "ST-0001" in body["reply"]

    # Verify official Interactions API called with store=False and untrusted-data fences
    assert len(fake_sdk.aio.interactions.calls) == 1
    call = fake_sdk.aio.interactions.calls[0]
    assert call["store"] is False
    assert call["model"] == "gemini-3.5-flash-lite"
    assert "<UNTRUSTED_RESEARCH_DATA>" in call["input"]
    assert "<UNTRUSTED_JOURNAL_ENTRIES>" in call["input"]
    assert "ST-0001" in call["input"]
    assert "ST-0001 inspection note" in call["input"]
    assert "NOT a trading bot" in call["system_instruction"]

    # Verify evidence metadata
    meta = body["evidence_metadata"]
    assert meta["api_mode"] == "interactions_stateless"
    assert meta["server_side_storage_disabled"] is True
    assert meta["data_feed_type"] == "HISTORICAL_STATIC_SNAPSHOT_NOT_LIVE"
    assert "ST-0001" in meta["signal_ids_referenced"]
    assert journal_id in meta["journal_entry_ids_referenced"]
    assert "B6 Historical Signal Context" in meta["sources_consulted"]
    assert "B5 Corrected Backtest Artifacts" in meta["sources_consulted"]
    assert "B8.1 Market Regime Model (K=3)" in meta["sources_consulted"]

    # Verify both user & assistant messages persisted in existing SQLite conversation_messages table
    conv_detail = client.get(f"/api/research/conversations/{conv_id}").json()
    assert len(conv_detail["messages"]) == 2
    assert conv_detail["messages"][0]["role"] == "user"
    assert conv_detail["messages"][1]["role"] == "assistant"
    assert conv_detail["messages"][1]["evidence_metadata"]["api_mode"] == "interactions_stateless"


def test_interactions_unsupported_falls_back_to_stateless_generate_content(
    tmp_path: Path, monkeypatch
) -> None:
    class _UnsupportedErr(Exception):
        code = 404

    async def _fail_interactions(**kwargs):
        raise _UnsupportedErr("Interactions endpoint not found for this key")

    fake_sdk = _make_fake_sdk(interactions_handler=_fail_interactions)
    _isolate_assistant_env(tmp_path, monkeypatch, fake_sdk=fake_sdk)
    conv_id = _create_conversation("Fallback Thread")

    r_chat = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "What is the latest available market regime?"},
    )
    assert r_chat.status_code == 200
    body = r_chat.json()
    assert body["evidence_metadata"]["api_mode"] == "generate_content_stateless"
    assert body["evidence_metadata"]["server_side_storage_disabled"] is True
    assert len(fake_sdk.aio.models.calls) == 1


def test_provider_failure_quota_error_and_timeout_handling_never_leak_secrets(
    tmp_path: Path, monkeypatch
) -> None:
    # 1. Upstream provider failure with embedded secret must return 502 with generic safe message
    async def _boom(**kwargs):
        raise RuntimeError("Upstream explosion with fake-test-key-never-leaked traceback")

    fake_sdk_boom = _make_fake_sdk(interactions_handler=_boom)
    _isolate_assistant_env(tmp_path, monkeypatch, fake_sdk=fake_sdk_boom)
    conv_id = _create_conversation("Error Handling Thread")

    r_502 = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "Summarize B5 performance."},
    )
    assert r_502.status_code == 502
    assert "fake-test-key-never-leaked" not in r_502.text
    assert "Upstream explosion" not in r_502.text

    # 2. Quota limit (429)
    class _QuotaErr(Exception):
        code = 429

    async def _quota(**kwargs):
        raise _QuotaErr("RESOURCE_EXHAUSTED: quota exceeded")

    fake_sdk_quota = _make_fake_sdk(interactions_handler=_quota)
    _isolate_assistant_env(tmp_path, monkeypatch, fake_sdk=fake_sdk_quota)
    conv_id_q = _create_conversation("Quota Thread")

    r_429 = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id_q, "message": "Check performance."},
    )
    assert r_429.status_code == 429

    # 3. Timeout (504)
    async def _slow(**kwargs):
        await asyncio.sleep(1.0)
        return SimpleNamespace(output_text="Too late")

    fake_sdk_slow = _make_fake_sdk(interactions_handler=_slow)
    _isolate_assistant_env(tmp_path, monkeypatch, timeout_s=0.05, fake_sdk=fake_sdk_slow)
    conv_id_t = _create_conversation("Timeout Thread")

    r_504 = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id_t, "message": "Check timeout."},
    )
    assert r_504.status_code == 504


def test_invalid_conversation_id_and_message_validation_and_bounded_history(
    tmp_path: Path, monkeypatch
) -> None:
    fake_sdk = _make_fake_sdk()
    _isolate_assistant_env(tmp_path, monkeypatch, max_history=4, fake_sdk=fake_sdk)

    # Empty, whitespace, and oversized (>4000 chars) messages -> 422
    assert client.post("/api/assistant/chat", json={"conversation_id": 1, "message": ""}).status_code == 422
    assert client.post("/api/assistant/chat", json={"conversation_id": 1, "message": "   "}).status_code == 422
    assert client.post("/api/assistant/chat", json={"conversation_id": 1, "message": "x" * 4001}).status_code == 422

    # Non-existent conversation ID -> 404
    r_404 = client.post(
        "/api/assistant/chat",
        json={"conversation_id": 999999, "message": "Hello"},
    )
    assert r_404.status_code == 404

    # Seed 6 prior messages in a valid conversation; max_history=4 must bound history sent
    conv_id = _create_conversation("Bounded History Thread")
    for idx in range(6):
        role = "user" if idx % 2 == 0 else "assistant"
        client.post(
            f"/api/research/conversations/{conv_id}/messages",
            json={"role": role, "content": f"Historical turn #{idx}"},
        )

    r_ok = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "What did we discuss most recently?"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["evidence_metadata"]["history_messages_sent"] == 4
    sent_input = fake_sdk.aio.interactions.calls[-1]["input"]
    assert "Historical turn #0" not in sent_input
    assert "Historical turn #1" not in sent_input
    assert "Historical turn #5" in sent_input


def test_no_fabricated_evidence_when_local_research_sources_are_unavailable(
    tmp_path: Path, monkeypatch
) -> None:
    fake_sdk = _make_fake_sdk()
    _isolate_assistant_env(tmp_path, monkeypatch, fake_sdk=fake_sdk)
    clear_regime_cache()

    # Point all B6/B5/B8.1 paths to empty directories so every source is unavailable
    monkeypatch.setattr(research_route, "get_research_csv_path", lambda: tmp_path / "missing.csv")
    monkeypatch.setattr(research_route, "get_research_b5_dir", lambda: tmp_path / "missing_b5")
    monkeypatch.setattr(research_route, "get_research_models_dir", lambda: tmp_path / "missing_v8_1")

    conv_id = _create_conversation("Unavailable Context Thread")
    r_chat = client.post(
        "/api/assistant/chat",
        json={
            "conversation_id": conv_id,
            "message": "Show me signal ST-0001, B5 performance, and B8.1 market regime.",
        },
    )
    assert r_chat.status_code == 200
    meta = r_chat.json()["evidence_metadata"]

    # Zero fabricated signal IDs or fake sources; every unavailable source explicitly listed
    assert meta["signal_ids_referenced"] == []
    assert meta["latest_candle_utc"] is None
    assert len(meta["unavailable_sources"]) >= 3
    assert any("B5" in s for s in meta["unavailable_sources"])
    assert any("B6" in s for s in meta["unavailable_sources"])
    assert any("B8.1" in s for s in meta["unavailable_sources"])

    # Confirm prompt passed to Gemini explicitly marks regime unavailable rather than fabricating data
    sent_input = fake_sdk.aio.interactions.calls[-1]["input"]
    assert '"available": false' in sent_input


def test_gemini_api_key_loads_only_from_backend_env_file(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import DEFAULT_GEMINI_MODEL, _load_gemini_key_from_backend_env

    assert DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"

    # Missing backend/.env returns None even if process env has GEMINI_API_KEY
    monkeypatch.setenv("GEMINI_API_KEY", "process-env-should-not-be-used")
    missing_env = tmp_path / ".env"
    assert _load_gemini_key_from_backend_env(missing_env) is None

    # Present backend/.env loads key cleanly
    missing_env.write_text("GEMINI_API_KEY=from-backend-dotenv-only\n", encoding="utf-8")
    assert _load_gemini_key_from_backend_env(missing_env) == "from-backend-dotenv-only"
