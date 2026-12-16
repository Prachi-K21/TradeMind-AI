"""FastAPI router for Module B9.2 Stage 1 Gemini Research Assistant (/api/assistant/*).

Reuses existing Module B9.1 conversation creation & history endpoints under
``/api/research/conversations`` without duplicating them.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import Settings, get_settings
import app.routes.research as research_route
from app.services.historical_signal_service import InvalidHistoricalQueryError
from assistant.gemini_client import (
    GeminiConfigurationError,
    GeminiProviderError,
    GeminiQuotaError,
    GeminiResearchClient,
    GeminiTimeoutError,
)
from assistant.rate_limiter import AssistantRateLimitError, SlidingWindowRateLimiter
from assistant.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantHealthResponse,
)
from assistant.service import AssistantService
from research.data_service import get_research_service
from research.journal_repository import ResearchRecordNotFoundError
from research.performance_repository import InvalidPerformanceQueryError

router = APIRouter(prefix="/api/assistant", tags=["Gemini Research Assistant (B9.2)"])

_CHAT_RATE_LIMITER = SlidingWindowRateLimiter()


def get_chat_rate_limiter() -> SlidingWindowRateLimiter:
    """Indirection hook enabling deterministic clock-injected rate-limit tests."""
    return _CHAT_RATE_LIMITER


def reset_chat_rate_limiter() -> None:
    """Clear in-memory chat rate-limit buckets (used in isolated tests)."""
    get_chat_rate_limiter().reset()


def get_assistant_settings() -> Settings:
    """Indirection hook enabling isolated settings in tests."""
    return get_settings()


def get_gemini_client(settings: Settings) -> GeminiResearchClient:
    """Indirection hook enabling clean mocked Gemini injection in tests."""
    return GeminiResearchClient(settings)


def build_assistant_service() -> AssistantService:
    settings = get_assistant_settings()
    research_service = get_research_service(
        csv_path=research_route.get_research_csv_path(),
        b5_dir=research_route.get_research_b5_dir(),
        models_dir=research_route.get_research_models_dir(),
        db_path=research_route.get_research_db_path(),
    )
    return AssistantService(
        research_service=research_service,
        settings=settings,
        gemini_client=get_gemini_client(settings),
    )


def _extract_client_ip(request: Request) -> str:
    """Identify the caller strictly from the actual TCP peer address (ignore X-Forwarded-For)."""
    if request.client and request.client.host:
        return str(request.client.host)
    return "unknown"


@router.get(
    "/health",
    response_model=AssistantHealthResponse,
    summary="Check Gemini Research Assistant configuration and B9.1 data readiness",
)
def read_assistant_health() -> AssistantHealthResponse:
    return build_assistant_service().get_health()


@router.post(
    "/chat",
    response_model=AssistantChatResponse,
    summary="Send a grounded research question to Gemini and persist the turn in SQLite",
)
async def assistant_chat(
    request: Request,
    payload: AssistantChatRequest,
) -> AssistantChatResponse:
    service = build_assistant_service()
    settings = service.settings
    limiter = get_chat_rate_limiter()
    client_ip = _extract_client_ip(request)

    def _enforce_rate_limit() -> None:
        decision = limiter.check_and_consume(
            client_ip,
            max_requests=settings.assistant_rate_limit_requests,
            window_seconds=settings.assistant_rate_limit_window_seconds,
        )
        if not decision.allowed:
            raise AssistantRateLimitError(
                retry_after_seconds=decision.retry_after_seconds,
                limit=decision.limit,
                window_seconds=decision.window_seconds,
            )

    try:
        return await service.chat(payload, before_gemini=_enforce_rate_limit)
    except AssistantRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except (InvalidHistoricalQueryError, InvalidPerformanceQueryError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ResearchRecordNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except GeminiQuotaError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except GeminiTimeoutError as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc)) from exc
    except GeminiProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
