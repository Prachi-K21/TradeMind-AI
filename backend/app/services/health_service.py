"""Service functions assembling root and health status responses."""

from datetime import datetime, timezone
import time

from app.core.config import Settings
from app.schemas.health import (
    DetailedHealthResponse,
    HealthStatusResponse,
    RootResponse,
)

# Monotonic process start timestamp used to compute accurate non-negative uptime.
_PROCESS_START_MONOTONIC = time.monotonic()


def get_root_info(settings: Settings) -> RootResponse:
    """Return top-level API identity metadata."""
    return RootResponse(
        application=settings.app_name,
        message="Trading Intelligence API is running",
        version=settings.app_version,
    )


def get_basic_health(settings: Settings) -> HealthStatusResponse:
    """Return concise health status for /api/health."""
    return HealthStatusResponse(
        status="healthy",
        application=settings.app_name,
        version=settings.app_version,
    )


def get_detailed_health(settings: Settings) -> DetailedHealthResponse:
    """Return runtime telemetry and honest module readiness states for /api/v1/health."""
    uptime = round(max(0.0, time.monotonic() - _PROCESS_START_MONOTONIC), 2)
    return DetailedHealthResponse(
        status="ok",
        service=f"{settings.app_name} API",
        version=settings.app_version,
        environment=settings.environment,
        timestamp_utc=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        uptime_seconds=uptime,
        modules={
            "market_data": "not_configured",
            "backtesting_engine": "planned",
            "ml_regime_analyzer": "planned",
            "ai_research_assistant": "planned",
        },
    )
