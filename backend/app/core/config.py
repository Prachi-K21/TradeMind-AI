"""Environment-driven application configuration for TradeMind AI."""

from functools import lru_cache
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Load backend/.env if present (kept out of version control via .gitignore)
BACKEND_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_ROOT / ".env")


def _parse_csv(value: str) -> List[str]:
    """Split a comma-separated environment string into trimmed non-empty origins."""
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseModel):
    """Typed application settings separated cleanly from route and service logic."""

    app_name: str = Field(default="TradeMind AI")
    app_version: str = Field(default="0.1.0")
    environment: str = Field(default="development")
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    database_url: str = Field(default="sqlite:///./trademind.db")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build and cache application settings from environment variables."""
    return Settings(
        app_name=os.getenv("APP_NAME", "TradeMind AI"),
        app_version=os.getenv("APP_VERSION", "0.1.0"),
        environment=os.getenv("ENVIRONMENT", "development"),
        cors_origins=_parse_csv(
            os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            )
        ),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./trademind.db"),
    )
