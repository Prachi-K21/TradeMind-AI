"""Health-check router exposing /api/health and /api/v1/health."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.health import DetailedHealthResponse, HealthStatusResponse
from app.services.health_service import get_basic_health, get_detailed_health

router = APIRouter(prefix="/api", tags=["Health"])


@router.get(
    "/health",
    response_model=HealthStatusResponse,
    summary="Check API health",
    description="Verify that the TradeMind AI FastAPI service is running and responsive.",
)
def health_check(settings: Settings = Depends(get_settings)) -> HealthStatusResponse:
    """Return primary health status."""
    return get_basic_health(settings)


@router.get(
    "/v1/health",
    response_model=DetailedHealthResponse,
    summary="Detailed API health telemetry",
    description="Return uptime, UTC timestamp, environment, and subsystem readiness states.",
)
def detailed_health_check(
    settings: Settings = Depends(get_settings),
) -> DetailedHealthResponse:
    """Return detailed runtime health telemetry used by the dashboard health card."""
    return get_detailed_health(settings)
