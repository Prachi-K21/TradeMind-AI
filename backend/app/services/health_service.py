"""Service functions assembling root and live subsystem readiness responses.

Every readiness probe in ``get_detailed_health`` performs a lightweight, meaningful
verification against actual persisted local artifacts, SQLite connectivity, and
runtime configuration — never hardcoding stale statuses and never exposing secrets.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time
from typing import Dict, Optional, Tuple

from app.core.config import Settings
from app.schemas.health import (
    DetailedHealthResponse,
    HealthStatusResponse,
    ModuleState,
    RootResponse,
    SubsystemReadiness,
)
from app.services.diagnostics_service import DEFAULT_DIAGNOSTICS_CSV
from assistant.gemini_client import is_genai_sdk_available
from ml.regime.persistence import (
    DEFAULT_MODELS_DIR,
    LATEST_META_FILENAME,
    LATEST_MODEL_FILENAME,
)
from research.database import resolve_sqlite_db_path
from research.performance_repository import DEFAULT_B5_DIR

# Monotonic process start timestamp used to compute accurate non-negative uptime.
_PROCESS_START_MONOTONIC = time.monotonic()

_REQUIRED_CSV_COLUMNS = ("time", "open", "high", "low", "close")
_B5_BASELINE_FILENAME = "smarttrend_backtest_scaled_33_33_34.json"
_B5_OPTIONAL_FILENAMES = (
    "smarttrend_backtest_t1_full.json",
    "smarttrend_backtest_t2_full.json",
)
_REQUIRED_SQLITE_TABLES = frozenset(
    {"journal_entries", "conversations", "conversation_messages"}
)


# ---------------------------------------------------------------------------
# Path indirection hooks (enable isolated deterministic testing without global mutation)
# ---------------------------------------------------------------------------


def get_health_csv_path() -> Path:
    """Return path to the local historical Coinbase BTC-USD 15m CSV."""
    return DEFAULT_DIAGNOSTICS_CSV


def get_health_b5_dir() -> Path:
    """Return directory containing persisted Module B5 corrected backtest artifacts."""
    return DEFAULT_B5_DIR


def get_health_models_dir() -> Path:
    """Return directory containing the versioned Module B8.1 regime model artifact."""
    return DEFAULT_MODELS_DIR


def get_health_db_path(settings: Settings) -> Path:
    """Resolve the configured SQLite database file path."""
    return resolve_sqlite_db_path(settings.database_url)


# ---------------------------------------------------------------------------
# Lightweight real subsystem readiness checks
# ---------------------------------------------------------------------------


def _inspect_csv_header_and_tail(csv_path: Path) -> Tuple[bool, Optional[str], Optional[str]]:
    """Fast O(1) CSV header + last-candle check without loading full history into RAM."""
    try:
        with csv_path.open("rb") as fh:
            first_line = fh.readline().decode("utf-8", errors="replace").strip()
            if not first_line:
                return False, None, "Historical dataset file is empty."

            cols = [c.strip().lower() for c in first_line.split(",")]
            missing = [c for c in _REQUIRED_CSV_COLUMNS if c not in cols]
            if missing:
                return (
                    False,
                    None,
                    f"Historical CSV is missing required OHLCV columns: {', '.join(missing)}.",
                )

            time_idx = cols.index("time")
            fh.seek(0, 2)
            file_size = fh.tell()
            tail_window = min(file_size, 4096)
            fh.seek(max(0, file_size - tail_window))
            tail_lines = [
                ln.strip()
                for ln in fh.read().decode("utf-8", errors="replace").splitlines()
                if ln.strip()
            ]

        if len(tail_lines) == 0 or (len(tail_lines) == 1 and tail_lines[0] == first_line):
            return False, None, "Historical CSV contains a header but no candle rows."

        last_fields = tail_lines[-1].split(",")
        latest_ts = last_fields[time_idx].strip() if time_idx < len(last_fields) else None
        return True, latest_ts or None, None
    except OSError as exc:
        return False, None, f"Unable to read historical dataset file ({exc.__class__.__name__})."


def _check_market_data(csv_path: Path) -> SubsystemReadiness:
    """Verify historical Coinbase dataset availability (strictly distinguished from live feeds)."""
    if not csv_path.exists() or not csv_path.is_file():
        return SubsystemReadiness(
            status="unavailable",
            label="Market Data (Historical)",
            detail=(
                "Historical Coinbase BTC-USD 15m dataset was not found on disk. "
                "Live exchange streaming is not configured."
            ),
            is_live_feed=False,
        )

    ok, latest_ts, err_msg = _inspect_csv_header_and_tail(csv_path)
    if not ok:
        return SubsystemReadiness(
            status="unavailable",
            label="Market Data (Historical)",
            detail=f"{err_msg} Live exchange streaming is not configured.",
            is_live_feed=False,
        )

    ts_note = f" (latest closed candle: {latest_ts})" if latest_ts else ""
    return SubsystemReadiness(
        status="historical_only",
        label="Market Data (Historical)",
        detail=(
            f"Coinbase BTC-USD 15m static historical snapshot available{ts_note}. "
            "Live market data streaming is not configured."
        ),
        is_live_feed=False,
    )


def _check_backtesting(b5_dir: Path, market_data_ok: bool) -> SubsystemReadiness:
    """Verify authoritative persisted B5 backtest artifacts and diagnostics readiness."""
    baseline_path = b5_dir / _B5_BASELINE_FILENAME
    if not baseline_path.exists() or not baseline_path.is_file():
        return SubsystemReadiness(
            status="unavailable",
            label="Backtesting & Diagnostics",
            detail="Authoritative Module B5 baseline backtest artifact was not found.",
        )

    try:
        raw = json.loads(baseline_path.read_text(encoding="utf-8"))
        accounts = raw.get("layer2_execution_independent_accounts")
        if not isinstance(accounts, dict) or "COMBINED_ACCOUNT" not in accounts:
            return SubsystemReadiness(
                status="degraded",
                label="Backtesting & Diagnostics",
                detail="Persisted B5 baseline artifact is missing required independent-account fields.",
            )
    except (OSError, ValueError, TypeError):
        return SubsystemReadiness(
            status="unavailable",
            label="Backtesting & Diagnostics",
            detail="Persisted B5 baseline backtest artifact could not be parsed.",
        )

    profile_count = 1 + sum(1 for name in _B5_OPTIONAL_FILENAMES if (b5_dir / name).is_file())
    if not market_data_ok:
        return SubsystemReadiness(
            status="degraded",
            label="Backtesting & Diagnostics",
            detail=(
                f"Persisted B5 baseline summary is readable ({profile_count} exit profiles), "
                "but the historical CSV required for B7 diagnostics is unavailable."
            ),
        )

    return SubsystemReadiness(
        status="ready",
        label="Backtesting & Diagnostics",
        detail=(
            f"Authoritative Module B5 independent-account results ({profile_count} exit profiles) "
            "and Module B7 diagnostics engine are ready."
        ),
    )


def _check_ml_regime(models_dir: Path, market_data_ok: bool) -> SubsystemReadiness:
    """Verify persisted B8.1 regime model artifact and metadata (strictly no B8 fallback)."""
    artifact_path = models_dir / LATEST_MODEL_FILENAME
    meta_path = models_dir / LATEST_META_FILENAME

    if not artifact_path.exists() or not artifact_path.is_file() or artifact_path.stat().st_size == 0:
        return SubsystemReadiness(
            status="unavailable",
            label="ML Regime Analyzer (B8.1)",
            detail=(
                "Persisted Module B8.1 regime model artifact is missing. "
                "Legacy B8 fallback is disabled."
            ),
        )

    if not meta_path.exists() or not meta_path.is_file():
        return SubsystemReadiness(
            status="degraded",
            label="ML Regime Analyzer (B8.1)",
            detail="Model binary exists, but companion B8.1 metadata JSON is missing.",
        )

    try:
        meta_doc = json.loads(meta_path.read_text(encoding="utf-8"))
        model_meta = meta_doc.get("metadata", {})
        version = model_meta.get("model_version")
        n_clusters = model_meta.get("n_clusters")
    except (OSError, ValueError, TypeError):
        return SubsystemReadiness(
            status="degraded",
            label="ML Regime Analyzer (B8.1)",
            detail="Persisted B8.1 model metadata JSON could not be parsed.",
        )

    if version != "B8.1":
        return SubsystemReadiness(
            status="degraded",
            label="ML Regime Analyzer (B8.1)",
            detail=(
                f"Persisted model reports version '{version}' instead of required 'B8.1'. "
                "Legacy B8 fallback is disabled."
            ),
        )

    if not market_data_ok:
        return SubsystemReadiness(
            status="degraded",
            label="ML Regime Analyzer (B8.1)",
            detail=(
                f"Persisted B8.1 K-Means model (K={n_clusters}) is present, "
                "but the historical CSV required for regime inference is unavailable."
            ),
        )

    return SubsystemReadiness(
        status="ready",
        label="ML Regime Analyzer (B8.1)",
        detail=(
            f"Persisted B8.1 K-Means model (K={n_clusters}) verified for descriptive "
            "completed-candle historical regime classification."
        ),
    )


def _check_ai_assistant(settings: Settings) -> SubsystemReadiness:
    """Verify Gemini SDK availability and backend configuration without exposing secrets."""
    sdk_ok = is_genai_sdk_available()
    if not sdk_ok:
        return SubsystemReadiness(
            status="unavailable",
            label="AI Research Assistant",
            detail="Google Gen AI Python SDK (google-genai) is not installed in the backend environment.",
        )

    if not settings.is_gemini_configured:
        return SubsystemReadiness(
            status="not_configured",
            label="AI Research Assistant",
            detail=(
                "GEMINI_API_KEY is not set in backend/.env. Add your key and restart FastAPI "
                "to enable Gemini research chat."
            ),
        )

    return SubsystemReadiness(
        status="ready",
        label="AI Research Assistant",
        detail=(
            f"Configured with {settings.gemini_model} (stateless store=False) via backend/.env; "
            "provider reachability is verified on chat requests."
        ),
    )


def _check_database(settings: Settings) -> SubsystemReadiness:
    """Verify SQLite database file connectivity and core research tables (read-only probe)."""
    try:
        db_path = get_health_db_path(settings)
    except ValueError as exc:
        return SubsystemReadiness(
            status="unavailable",
            label="Research Database (SQLite)",
            detail=f"Invalid SQLite database configuration: {exc}",
        )

    if not db_path.exists():
        return SubsystemReadiness(
            status="degraded",
            label="Research Database (SQLite)",
            detail=(
                f"SQLite file '{db_path.name}' has not been initialized yet; "
                "tables will be created automatically on first research journal or chat request."
            ),
        )

    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0)
        probe = conn.execute("SELECT 1;").fetchone()
        if not probe or probe[0] != 1:
            return SubsystemReadiness(
                status="unavailable",
                label="Research Database (SQLite)",
                detail="SQLite connectivity probe returned an unexpected result.",
            )

        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table';"
        ).fetchall()
        existing_tables = {str(r[0]) for r in rows}
        missing_tables = sorted(_REQUIRED_SQLITE_TABLES - existing_tables)
        if missing_tables:
            return SubsystemReadiness(
                status="degraded",
                label="Research Database (SQLite)",
                detail=(
                    f"SQLite connected ({db_path.name}), but required tables are not yet migrated: "
                    f"{', '.join(missing_tables)}."
                ),
            )

        return SubsystemReadiness(
            status="ready",
            label="Research Database (SQLite)",
            detail=(
                f"SQLite connected ({db_path.name}) with journal and conversation tables ready."
            ),
        )
    except sqlite3.Error as exc:
        return SubsystemReadiness(
            status="unavailable",
            label="Research Database (SQLite)",
            detail=f"SQLite connectivity check failed ({exc.__class__.__name__}).",
        )
    finally:
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# Public health response builders
# ---------------------------------------------------------------------------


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
    """Return runtime telemetry and verified subsystem readiness for /api/v1/health."""
    uptime = round(max(0.0, time.monotonic() - _PROCESS_START_MONOTONIC), 2)

    csv_path = get_health_csv_path()
    b5_dir = get_health_b5_dir()
    models_dir = get_health_models_dir()

    market_data = _check_market_data(csv_path)
    market_data_ok = market_data.status == "historical_only"
    backtesting = _check_backtesting(b5_dir, market_data_ok)
    ml_regime = _check_ml_regime(models_dir, market_data_ok)
    ai_assistant = _check_ai_assistant(settings)
    database = _check_database(settings)

    subsystems: Dict[str, SubsystemReadiness] = {
        "market_data": market_data,
        "backtesting_engine": backtesting,
        "ml_regime_analyzer": ml_regime,
        "ai_research_assistant": ai_assistant,
        "database": database,
    }
    modules: Dict[str, ModuleState] = {
        key: item.status for key, item in subsystems.items()
    }

    return DetailedHealthResponse(
        status="ok",
        service=f"{settings.app_name} API",
        version=settings.app_version,
        environment=settings.environment,
        timestamp_utc=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        uptime_seconds=uptime,
        modules=modules,
        subsystems=subsystems,
    )
