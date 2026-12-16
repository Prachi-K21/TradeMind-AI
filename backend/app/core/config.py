"""Environment-driven application configuration for TradeMind AI."""

from functools import lru_cache
import os
from pathlib import Path
from typing import List, Optional

from dotenv import dotenv_values, load_dotenv
from pydantic import BaseModel, Field, field_validator

# Load backend/.env if present (kept out of version control via .gitignore)
BACKEND_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ENV_PATH = BACKEND_ROOT / ".env"
load_dotenv(BACKEND_ENV_PATH)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_DEV_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
_DEV_ENVIRONMENTS = {"development", "dev", "local", "test"}


def _normalize_and_validate_cors_origins(origins: List[str]) -> List[str]:
    """Normalize explicit origins and reject wildcard entries."""
    normalized: List[str] = []
    seen = set()
    for raw in origins:
        origin = raw.strip().rstrip("/")
        if not origin:
            continue
        if "*" in origin:
            raise ValueError(
                "Wildcard origins ('*') are not allowed in CORS_ORIGINS; "
                "specify explicit origins instead."
            )
        if origin not in seen:
            seen.add(origin)
            normalized.append(origin)
    return normalized


def _parse_cors_origins(raw_value: Optional[str], *, environment: str) -> List[str]:
    """Parse comma-separated CORS origins with fail-closed behavior outside dev."""
    if raw_value is None:
        if environment.strip().lower() in _DEV_ENVIRONMENTS:
            return list(DEFAULT_DEV_CORS_ORIGINS)
        # Non-development environments fail closed until explicit origins are configured.
        return []
    return _normalize_and_validate_cors_origins(raw_value.split(","))


def _parse_float(value: Optional[str], default: float, *, low: float, high: float) -> float:
    try:
        parsed = float(value) if value is not None and value.strip() != "" else default
    except ValueError:
        return default
    return max(low, min(high, parsed))


def _parse_int(value: Optional[str], default: int, *, low: int, high: int) -> int:
    try:
        parsed = int(value) if value is not None and value.strip() != "" else default
    except ValueError:
        return default
    return max(low, min(high, parsed))


def _load_gemini_key_from_backend_env(env_path: Path = BACKEND_ENV_PATH) -> Optional[str]:
    """Load GEMINI_API_KEY strictly from backend/.env (never hardcoded or exposed)."""
    if not env_path.exists():
        return None
    values = dotenv_values(env_path)
    raw = (values.get("GEMINI_API_KEY") or "").strip()
    return raw or None


class Settings(BaseModel):
    """Typed application settings separated cleanly from route and service logic."""

    app_name: str = Field(default="TradeMind AI")
    app_version: str = Field(default="0.1.0")
    environment: str = Field(default="development")
    cors_origins: List[str] = Field(
        default_factory=lambda: list(DEFAULT_DEV_CORS_ORIGINS)
    )
    cors_allow_credentials: bool = Field(default=False)
    database_url: str = Field(default="sqlite:///./trademind.db")

    @field_validator("cors_origins")
    @classmethod
    def _validate_cors_origins(cls, value: List[str]) -> List[str]:
        return _normalize_and_validate_cors_origins(value)

    # Module B9.2 Gemini Research Assistant settings (API key NEVER logged or serialized to clients)
    gemini_api_key: Optional[str] = Field(default=None, repr=False)
    gemini_model: str = Field(default=DEFAULT_GEMINI_MODEL)
    gemini_timeout_seconds: float = Field(default=30.0)
    assistant_max_history_messages: int = Field(default=12)
    assistant_max_message_chars: int = Field(default=4000)
    assistant_rate_limit_requests: int = Field(default=10)
    assistant_rate_limit_window_seconds: int = Field(default=60)

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build and cache application settings from backend/.env and environment variables."""
    load_dotenv(BACKEND_ENV_PATH, override=False)
    env_file_vals = dotenv_values(BACKEND_ENV_PATH) if BACKEND_ENV_PATH.exists() else {}

    raw_key = _load_gemini_key_from_backend_env(BACKEND_ENV_PATH)
    raw_model = (
        os.getenv("GEMINI_MODEL")
        or env_file_vals.get("GEMINI_MODEL")
        or DEFAULT_GEMINI_MODEL
    ).strip() or DEFAULT_GEMINI_MODEL

    environment = os.getenv("ENVIRONMENT", "development")
    raw_cors = os.getenv("CORS_ORIGINS")
    if raw_cors is None and "CORS_ORIGINS" in env_file_vals:
        raw_cors = env_file_vals.get("CORS_ORIGINS")

    return Settings(
        app_name=os.getenv("APP_NAME", "TradeMind AI"),
        app_version=os.getenv("APP_VERSION", "0.1.0"),
        environment=environment,
        cors_origins=_parse_cors_origins(raw_cors, environment=environment),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./trademind.db"),
        gemini_api_key=raw_key,
        gemini_model=raw_model,
        gemini_timeout_seconds=_parse_float(
            os.getenv("GEMINI_TIMEOUT_SECONDS") or env_file_vals.get("GEMINI_TIMEOUT_SECONDS"),
            30.0,
            low=5.0,
            high=120.0,
        ),
        assistant_max_history_messages=_parse_int(
            os.getenv("ASSISTANT_MAX_HISTORY_MESSAGES") or env_file_vals.get("ASSISTANT_MAX_HISTORY_MESSAGES"),
            12,
            low=2,
            high=40,
        ),
        assistant_max_message_chars=_parse_int(
            os.getenv("ASSISTANT_MAX_MESSAGE_CHARS") or env_file_vals.get("ASSISTANT_MAX_MESSAGE_CHARS"),
            4000,
            low=200,
            high=16000,
        ),
        assistant_rate_limit_requests=_parse_int(
            os.getenv("ASSISTANT_RATE_LIMIT_REQUESTS") or env_file_vals.get("ASSISTANT_RATE_LIMIT_REQUESTS"),
            10,
            low=1,
            high=1000,
        ),
        assistant_rate_limit_window_seconds=_parse_int(
            os.getenv("ASSISTANT_RATE_LIMIT_WINDOW_SECONDS")
            or env_file_vals.get("ASSISTANT_RATE_LIMIT_WINDOW_SECONDS"),
            60,
            low=1,
            high=3600,
        ),
    )
