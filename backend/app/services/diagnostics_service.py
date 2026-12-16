"""Thread-safe cached service powering Module B7 /api/diagnostics/* endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import pandas as pd

from app.services.single_flight import SingleFlightCache
from backtesting.diagnostics import FullDiagnosticsBundle, run_full_diagnostics
from backtesting.engine import EXIT_PROFILE_WEIGHTS

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DIAGNOSTICS_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


class InvalidDiagnosticsQueryError(ValueError):
    """Raised when an invalid exit_profile or query parameter is supplied."""


class MissingDiagnosticsDatasetError(FileNotFoundError):
    """Raised when the local historical OHLCV dataset is missing."""


class DiagnosticsStore:
    """Thread-safe single-flight cache for B7 diagnostic bundles per (csv_path, exit_profile)."""

    def __init__(self) -> None:
        self._cache: SingleFlightCache[
            Tuple[str, str],
            Tuple[int, int],
            FullDiagnosticsBundle,
        ] = SingleFlightCache()

    def clear(self) -> None:
        self._cache.clear()

    def get_bundle(
        self,
        *,
        csv_path: Path = DEFAULT_DIAGNOSTICS_CSV,
        exit_profile: str = "scaled_33_33_34",
    ) -> FullDiagnosticsBundle:
        profile = (exit_profile or "").strip()
        if profile not in EXIT_PROFILE_WEIGHTS:
            allowed = ", ".join(sorted(EXIT_PROFILE_WEIGHTS.keys()))
            raise InvalidDiagnosticsQueryError(
                f"Unsupported exit_profile '{exit_profile}'. Allowed values: {allowed}."
            )

        if not csv_path.exists():
            raise MissingDiagnosticsDatasetError(
                f"Historical dataset CSV not found at '{csv_path}'. "
                "Run Module B1 downloader to populate Coinbase 15m BTC-USD history."
            )

        stat = csv_path.stat()
        key = (str(csv_path.resolve()), profile)
        signature = (stat.st_mtime_ns, stat.st_size)

        def _compute() -> FullDiagnosticsBundle:
            df = pd.read_csv(csv_path)
            return run_full_diagnostics(
                df,
                exit_profile=profile,
                dataset_path=csv_path.name,
            )

        return self._cache.get_or_compute(key, signature, _compute)


_STORE = DiagnosticsStore()


def clear_diagnostics_cache() -> None:
    """Clear in-memory diagnostics cache (used in tests)."""
    _STORE.clear()


def get_diagnostics_bundle(
    *,
    csv_path: Path = DEFAULT_DIAGNOSTICS_CSV,
    exit_profile: str = "scaled_33_33_34",
) -> FullDiagnosticsBundle:
    """Return cached or freshly computed B7 diagnostic bundle."""
    return _STORE.get_bundle(csv_path=csv_path, exit_profile=exit_profile)
