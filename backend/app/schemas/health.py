"""Pydantic response schemas for root, health, and error endpoints."""

from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, Field


ModuleState = Literal[
    "ready",
    "historical_only",
    "degraded",
    "not_configured",
    "unavailable",
    "planned",
]


class RootResponse(BaseModel):
    """Metadata returned by the API root endpoint."""

    application: str = Field(examples=["TradeMind AI"])
    message: str = Field(examples=["Trading Intelligence API is running"])
    version: str = Field(examples=["0.1.0"])


class HealthStatusResponse(BaseModel):
    """Primary health-check response returned by GET /api/health."""

    status: Literal["healthy"] = Field(examples=["healthy"])
    application: str = Field(examples=["TradeMind AI"])
    version: str = Field(examples=["0.1.0"])


class SubsystemReadiness(BaseModel):
    """Human-readable readiness details for one backend subsystem (never includes secrets)."""

    status: ModuleState = Field(description="Verified readiness state of the subsystem.")
    label: str = Field(description="User-friendly display name for the subsystem.")
    detail: str = Field(description="Factual explanation of the verified readiness check.")
    is_live_feed: Optional[bool] = Field(
        default=None,
        description="Explicitly distinguishes historical snapshots (False) from live market feeds (True).",
    )


class DetailedHealthResponse(BaseModel):
    """Extended runtime telemetry returned by GET /api/v1/health."""

    status: Literal["ok"] = Field(description="Overall API process health status.")
    service: str = Field(description="Service display name.")
    version: str = Field(description="Application semantic version.")
    environment: str = Field(description="Runtime environment label.")
    timestamp_utc: str = Field(description="ISO-8601 UTC timestamp of the health check.")
    uptime_seconds: float = Field(ge=0.0, description="Seconds since FastAPI process startup.")
    modules: Dict[str, ModuleState] = Field(
        description="Honest readiness state of each core TradeMind AI subsystem."
    )
    subsystems: Dict[str, SubsystemReadiness] = Field(
        default_factory=dict,
        description="Detailed, secret-free readiness checks and descriptions per subsystem.",
    )


class ErrorResponse(BaseModel):
    """Consistent error envelope returned by global exception handlers."""

    error: str
    detail: Any
    path: Optional[str] = None
