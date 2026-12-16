"""Read-only Historical Signal Inspector API router (Module B6)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app.schemas.signals import HistoricalSignalResponse, ParitySamplesResponse
from app.services.historical_signal_service import (
    DEFAULT_COINBASE_CSV,
    DEFAULT_PARITY_JSON,
    InvalidHistoricalQueryError,
    MissingHistoricalDatasetError,
    get_historical_signal,
    get_parity_samples,
)

router = APIRouter(prefix="/api/signals", tags=["Historical Signals"])


def get_historical_csv_path() -> Path:
    """Indirection hook allowing clean dependency override in tests."""
    return DEFAULT_COINBASE_CSV


def get_parity_sample_path() -> Path:
    """Indirection hook allowing clean dependency override in tests."""
    return DEFAULT_PARITY_JSON


@router.get(
    "/historical",
    response_model=HistoricalSignalResponse,
    summary="Lookup historical SmartTrend signal by exact UTC timestamp",
    description=(
        "Read-only exact-timestamp lookup against Python-replayed TradeMind SmartTrend v1.2 "
        "signals on Coinbase 15m BTC-USD data. Returns explicit NO_SIGNAL when no signal fired "
        "at the exact timestamp and never substitutes the nearest signal."
    ),
)
def read_historical_signal(
    symbol: str = Query(
        default="COINBASE:BTCUSD",
        description="Market feed symbol (currently supports COINBASE:BTCUSD).",
    ),
    timeframe: str = Query(
        default="15m",
        description="Entry candle timeframe (SmartTrend v1.2 supports 15m).",
    ),
    timestamp: str = Query(
        ...,
        description="Exact UTC ISO 8601 candle open timestamp (e.g. 2025-01-18T11:45:00Z).",
    ),
) -> HistoricalSignalResponse:
    try:
        return get_historical_signal(
            symbol=symbol,
            timeframe=timeframe,
            timestamp=timestamp,
            csv_path=get_historical_csv_path(),
        )
    except InvalidHistoricalQueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MissingHistoricalDatasetError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get(
    "/parity-samples",
    response_model=ParitySamplesResponse,
    summary="List stratified unverified parity sample timestamps and dataset bounds",
    description=(
        "Returns dataset coverage metadata and the 20 stratified Module B3 parity sample "
        "timestamps (all UNVERIFIED) for manual TradingView verification."
    ),
)
def read_parity_samples() -> ParitySamplesResponse:
    try:
        return get_parity_samples(
            csv_path=get_historical_csv_path(),
            parity_json_path=get_parity_sample_path(),
        )
    except MissingHistoricalDatasetError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
