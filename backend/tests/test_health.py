"""Automated tests for TradeMind AI FastAPI health & subsystem readiness endpoints."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, _parse_cors_origins, get_settings
from app.main import create_app
import app.services.health_service as health_svc
from ml.regime.persistence import LATEST_META_FILENAME, LATEST_MODEL_FILENAME
from research.database import ResearchDatabase

client = TestClient(create_app())


def _create_valid_health_fixtures(tmp_path: Path):
    """Build isolated valid CSV, B5 JSON, B8.1 model+meta, and migrated SQLite DB."""
    csv_path = tmp_path / "COINBASE_BTCUSD_15m.csv"
    csv_path.write_text(
        "time,open,high,low,close,volume,source\n"
        "2026-12-04T05:30:00Z,51400,51500,51300,51410,12.5,COINBASE:BTC-USD\n"
        "2026-12-04T05:45:00Z,51410,51480,51390,51420.03,10.2,COINBASE:BTC-USD\n",
        encoding="utf-8",
    )

    b5_dir = tmp_path / "b5_corrected"
    b5_dir.mkdir()
    (b5_dir / "smarttrend_backtest_scaled_33_33_34.json").write_text(
        json.dumps(
            {
                "layer2_execution_independent_accounts": {
                    "COMBINED_ACCOUNT": {"trades_executed": 552}
                }
            }
        ),
        encoding="utf-8",
    )

    models_dir = tmp_path / "models_v8_1"
    models_dir.mkdir()
    (models_dir / LATEST_MODEL_FILENAME).write_bytes(b"fake-b81-joblib-binary")
    (models_dir / LATEST_META_FILENAME).write_text(
        json.dumps({"metadata": {"model_version": "B8.1", "n_clusters": 3}}),
        encoding="utf-8",
    )

    db_path = tmp_path / "research_test.db"
    ResearchDatabase(db_path=db_path)

    return csv_path, b5_dir, models_dir, db_path


def test_root_endpoint_returns_expected_metadata() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "application": "TradeMind AI",
        "message": "Trading Intelligence API is running",
        "version": "0.1.0",
    }


def test_api_health_endpoint_returns_healthy() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "TradeMind AI",
        "version": "0.1.0",
    }


def test_api_v1_detailed_health_positive_all_subsystems_verified(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path, b5_dir, models_dir, db_path = _create_valid_health_fixtures(tmp_path)
    fake_secret = "AIzaSy-TEST-SECRET-SHOULD-NEVER-APPEAR-IN-HEALTH"

    app = create_app()
    test_settings = Settings(
        gemini_api_key=fake_secret,
        gemini_model="gemini-3.5-flash-lite",
        database_url=f"sqlite:///{db_path.as_posix()}",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr(health_svc, "get_health_csv_path", lambda: csv_path)
    monkeypatch.setattr(health_svc, "get_health_b5_dir", lambda: b5_dir)
    monkeypatch.setattr(health_svc, "get_health_models_dir", lambda: models_dir)
    monkeypatch.setattr(health_svc, "get_health_db_path", lambda _s: db_path)
    monkeypatch.setattr(health_svc, "is_genai_sdk_available", lambda: True)

    local_client = TestClient(app)
    response = local_client.get("/api/v1/health")
    assert response.status_code == 200
    assert fake_secret not in response.text

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "TradeMind AI API"
    assert payload["version"] == "0.1.0"
    assert payload["timestamp_utc"].endswith("Z")
    assert payload["uptime_seconds"] >= 0

    # Market data must be explicitly distinguished as historical_only (never live)
    assert payload["modules"] == {
        "market_data": "historical_only",
        "backtesting_engine": "ready",
        "ml_regime_analyzer": "ready",
        "ai_research_assistant": "ready",
        "database": "ready",
    }

    subs = payload["subsystems"]
    assert subs["market_data"]["is_live_feed"] is False
    assert "2026-12-04T05:45:00Z" in subs["market_data"]["detail"]
    assert "not configured" in subs["market_data"]["detail"].lower()
    assert "B8.1" in subs["ml_regime_analyzer"]["detail"]
    assert "K=3" in subs["ml_regime_analyzer"]["detail"]
    assert "gemini-3.5-flash-lite" in subs["ai_research_assistant"]["detail"]
    assert "store=False" in subs["ai_research_assistant"]["detail"]
    assert "ready" in subs["database"]["detail"].lower()


def test_api_v1_detailed_health_negative_unconfigured_and_degraded_states(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path, b5_dir, models_dir, _ = _create_valid_health_fixtures(tmp_path)

    # Legacy B8 version in metadata must NOT be reported as ready
    (models_dir / LATEST_META_FILENAME).write_text(
        json.dumps({"metadata": {"model_version": "B8.0", "n_clusters": 4}}),
        encoding="utf-8",
    )

    # SQLite file exists but has no migrated research tables yet
    unmigrated_db = tmp_path / "empty_sqlite.db"
    sqlite3.connect(str(unmigrated_db)).close()

    app = create_app()
    test_settings = Settings(
        gemini_api_key=None,
        gemini_model="gemini-3.5-flash-lite",
        database_url=f"sqlite:///{unmigrated_db.as_posix()}",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr(health_svc, "get_health_csv_path", lambda: csv_path)
    monkeypatch.setattr(health_svc, "get_health_b5_dir", lambda: b5_dir)
    monkeypatch.setattr(health_svc, "get_health_models_dir", lambda: models_dir)
    monkeypatch.setattr(health_svc, "get_health_db_path", lambda _s: unmigrated_db)
    monkeypatch.setattr(health_svc, "is_genai_sdk_available", lambda: True)

    local_client = TestClient(app)
    response = local_client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()

    assert payload["modules"]["market_data"] == "historical_only"
    assert payload["modules"]["backtesting_engine"] == "ready"
    assert payload["modules"]["ml_regime_analyzer"] == "degraded"
    assert payload["modules"]["ai_research_assistant"] == "not_configured"
    assert payload["modules"]["database"] == "degraded"

    assert "B8.1" in payload["subsystems"]["ml_regime_analyzer"]["detail"]
    assert "GEMINI_API_KEY" in payload["subsystems"]["ai_research_assistant"]["detail"]
    assert "not yet migrated" in payload["subsystems"]["database"]["detail"]


def test_api_v1_detailed_health_unavailable_subsystems(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_csv = tmp_path / "missing.csv"
    missing_b5 = tmp_path / "missing_b5"
    missing_models = tmp_path / "missing_models"

    app = create_app()
    test_settings = Settings(
        gemini_api_key="AIzaSy-IGNORED-WHEN-SDK-MISSING",
        database_url="postgresql://unsupported/db",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr(health_svc, "get_health_csv_path", lambda: missing_csv)
    monkeypatch.setattr(health_svc, "get_health_b5_dir", lambda: missing_b5)
    monkeypatch.setattr(health_svc, "get_health_models_dir", lambda: missing_models)
    monkeypatch.setattr(health_svc, "is_genai_sdk_available", lambda: False)

    local_client = TestClient(app)
    response = local_client.get("/api/v1/health")
    assert response.status_code == 200
    assert "AIzaSy-IGNORED-WHEN-SDK-MISSING" not in response.text

    payload = response.json()
    assert payload["modules"] == {
        "market_data": "unavailable",
        "backtesting_engine": "unavailable",
        "ml_regime_analyzer": "unavailable",
        "ai_research_assistant": "unavailable",
        "database": "unavailable",
    }
    assert payload["subsystems"]["market_data"]["is_live_feed"] is False


def test_api_v1_detailed_health_real_local_environment() -> None:
    """Verify /api/v1/health returns valid, non-stale states against actual local workspace."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()

    assert payload["status"] == "ok"
    assert set(payload["modules"].keys()) == {
        "market_data",
        "backtesting_engine",
        "ml_regime_analyzer",
        "ai_research_assistant",
        "database",
    }
    # Never return stale 'planned' statuses for implemented subsystems
    assert "planned" not in payload["modules"].values()
    assert payload["subsystems"]["market_data"]["is_live_feed"] is False


def test_swagger_docs_and_openapi_available() -> None:
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "Swagger UI" in docs_res.text

    schema_res = client.get("/openapi.json")
    assert schema_res.status_code == 200
    assert schema_res.json()["info"]["title"] == "TradeMind AI API"


def test_cors_allows_localhost_and_loopback_vite_origins() -> None:
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        for method in ("GET", "POST", "PUT", "DELETE"):
            response = client.options(
                "/api/health",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": method,
                    "Access-Control-Request-Headers": "content-type, accept",
                },
            )
            assert response.status_code == 200
            assert response.headers.get("access-control-allow-origin") == origin
            assert response.headers.get("access-control-allow-credentials") != "true"


def test_cors_rejects_unconfigured_origin() -> None:
    preflight = client.options(
        "/api/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in preflight.headers

    actual = client.get(
        "/api/health",
        headers={"Origin": "https://untrusted.example.com"},
    )
    assert actual.status_code == 200
    assert "access-control-allow-origin" not in actual.headers


def test_cors_rejects_wildcard_origin_configuration() -> None:
    with pytest.raises(ValueError, match="Wildcard origins"):
        _parse_cors_origins("*", environment="development")

    with pytest.raises(ValueError, match="Wildcard origins"):
        _parse_cors_origins("http://localhost:5173,*", environment="production")

    with pytest.raises(ValueError, match="Wildcard origins"):
        Settings(cors_origins=["*"])


def test_cors_production_fails_closed_when_origins_unset_and_allows_explicit() -> None:
    # Unset CORS_ORIGINS in production fails closed (empty list, never wildcard or localhost)
    assert _parse_cors_origins(None, environment="production") == []
    prod_closed_app = create_app(
        Settings(environment="production", cors_origins=[])
    )
    prod_closed_client = TestClient(prod_closed_app)
    res_closed = prod_closed_client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in res_closed.headers

    # Explicit production origin allows only that exact origin (trailing slash normalized)
    parsed = _parse_cors_origins("https://app.example.invalid/", environment="production")
    assert parsed == ["https://app.example.invalid"]
    prod_explicit_app = create_app(
        Settings(environment="production", cors_origins=parsed)
    )
    prod_explicit_client = TestClient(prod_explicit_app)
    allowed = prod_explicit_client.options(
        "/api/health",
        headers={
            "Origin": "https://app.example.invalid",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "https://app.example.invalid"

    blocked = prod_explicit_client.options(
        "/api/health",
        headers={
            "Origin": "https://other.example.invalid",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in blocked.headers


def test_cors_exposes_retry_after_on_429_rate_limit_responses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.routes import assistant as assistant_route
    from app.routes import research as research_route
    from assistant.rate_limiter import SlidingWindowRateLimiter

    db_path = tmp_path / "cors_429_test.db"
    ResearchDatabase(db_path=db_path)
    monkeypatch.setattr(research_route, "get_research_db_path", lambda: db_path)

    test_app = create_app()
    local_client = TestClient(test_app)
    conv = local_client.post(
        "/api/research/conversations", json={"title": "CORS 429 check"}
    )
    assert conv.status_code == 201
    conversation_id = conv.json()["id"]

    limiter = SlidingWindowRateLimiter(clock=lambda: 1000.0)
    # Consume the single allowed slot so the next chat request hits HTTP 429 cleanly
    decision = limiter.check_and_consume(
        "testclient", max_requests=1, window_seconds=60
    )
    assert decision.allowed is True

    monkeypatch.setattr(assistant_route, "get_chat_rate_limiter", lambda: limiter)
    monkeypatch.setattr(
        assistant_route,
        "get_assistant_settings",
        lambda: Settings(
            gemini_api_key="test-fake-key-never-called",
            assistant_rate_limit_requests=1,
            assistant_rate_limit_window_seconds=60,
        ),
    )

    res = local_client.post(
        "/api/assistant/chat",
        json={"conversation_id": conversation_id, "message": "Hello"},
        headers={"Origin": "http://127.0.0.1:5173"},
    )

    assert res.status_code == 429
    assert res.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    assert "Retry-After" in (res.headers.get("access-control-expose-headers") or "")
    assert int(res.headers["Retry-After"]) == 60


def test_unknown_route_uses_structured_error_handler() -> None:
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    payload = response.json()
    assert payload["error"] == "HTTP 404"
    assert payload["path"] == "/api/does-not-exist"


def test_core_scientific_and_orm_libraries_importable() -> None:
    import numpy as np
    import pandas as pd
    import sqlalchemy

    assert np.__version__
    assert pd.__version__
    assert sqlalchemy.__version__
