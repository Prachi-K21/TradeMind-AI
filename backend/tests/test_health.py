"""Automated tests for TradeMind AI FastAPI backend foundation."""

from fastapi.testclient import TestClient

from app.main import create_app


client = TestClient(create_app())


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


def test_api_v1_detailed_health_remains_compatible() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "TradeMind AI API"
    assert payload["version"] == "0.1.0"
    assert payload["timestamp_utc"].endswith("Z")
    assert payload["uptime_seconds"] >= 0
    assert payload["modules"] == {
        "market_data": "not_configured",
        "backtesting_engine": "planned",
        "ml_regime_analyzer": "planned",
        "ai_research_assistant": "planned",
    }


def test_swagger_docs_and_openapi_available() -> None:
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "Swagger UI" in docs_res.text

    schema_res = client.get("/openapi.json")
    assert schema_res.status_code == 200
    assert schema_res.json()["info"]["title"] == "TradeMind AI API"


def test_cors_allows_localhost_and_loopback_vite_origins() -> None:
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        response = client.options(
            "/api/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == origin


def test_cors_rejects_unconfigured_origin() -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers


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
