"""FastAPI application entrypoint for TradeMind AI."""

import logging
from typing import Optional

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import Settings, get_settings
from app.routes.assistant import router as assistant_router
from app.routes.diagnostics import router as diagnostics_router
from app.routes.health import router as health_router
from app.routes.regimes import router as regimes_router
from app.routes.research import router as research_router
from app.routes.signals import router as signals_router
from app.schemas.health import ErrorResponse, RootResponse
from app.services.health_service import get_root_info

logger = logging.getLogger("trademind.api")


def register_exception_handlers(app: FastAPI) -> None:
    """Attach structured JSON error handlers for HTTP, validation, and server errors."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        payload = ErrorResponse(
            error=f"HTTP {exc.status_code}",
            detail=exc.detail,
            path=request.url.path,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="Validation Error",
            detail=exc.errors(),
            path=request.url.path,
        )
        return JSONResponse(status_code=422, content=jsonable_encoder(payload.model_dump()))

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled error on %s", request.url.path, exc_info=exc)
        payload = ErrorResponse(
            error="Internal Server Error",
            detail="An unexpected server error occurred.",
            path=request.url.path,
        )
        return JSONResponse(status_code=500, content=payload.model_dump())


def create_app(app_settings: Optional[Settings] = None) -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = app_settings or get_settings()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description=(
            "Backend research API for TradeMind AI — Multi-Asset Trading Intelligence "
            "& Strategy Research Platform."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "Authorization"],
        expose_headers=["Retry-After"],
    )

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(signals_router)
    app.include_router(diagnostics_router)
    app.include_router(regimes_router)
    app.include_router(research_router)
    app.include_router(assistant_router)

    @app.get(
        "/",
        response_model=RootResponse,
        tags=["Root"],
        summary="API root status",
    )
    def read_root(app_settings: Settings = Depends(get_settings)) -> RootResponse:
        return get_root_info(app_settings)

    return app


app = create_app()
