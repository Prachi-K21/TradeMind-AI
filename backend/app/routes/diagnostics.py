"""Read-only FastAPI router for Module B7 Strategy Robustness & Diagnostics Lab."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app.schemas.diagnostics import (
    DiagnosticsCostSensitivityResponse,
    DiagnosticsMarketRegimesResponse,
    DiagnosticsMonthlyResponse,
    DiagnosticsOverviewResponse,
    DiagnosticsStabilityResponse,
    DiagnosticsTradeConcentrationResponse,
)
from app.services.diagnostics_service import (
    DEFAULT_DIAGNOSTICS_CSV,
    InvalidDiagnosticsQueryError,
    MissingDiagnosticsDatasetError,
    get_diagnostics_bundle,
)

router = APIRouter(prefix="/api/diagnostics", tags=["Strategy Diagnostics (B7)"])


def get_diagnostics_csv_path() -> Path:
    """Indirection hook enabling clean dependency monkeypatching in tests."""
    return DEFAULT_DIAGNOSTICS_CSV


def _load_bundle(exit_profile: str):
    try:
        return get_diagnostics_bundle(
            csv_path=get_diagnostics_csv_path(),
            exit_profile=exit_profile,
        )
    except InvalidDiagnosticsQueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MissingDiagnosticsDatasetError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get(
    "/overview",
    response_model=DiagnosticsOverviewResponse,
    summary="Independent BUY, SELL, and Combined B5 performance breakdown",
)
def read_diagnostics_overview(
    exit_profile: str = Query(
        default="scaled_33_33_34",
        description="Layer 2 exit profile: scaled_33_33_34 (authoritative B5 baseline), t1_full, or t2_full.",
    ),
) -> DiagnosticsOverviewResponse:
    bundle = _load_bundle(exit_profile)
    return DiagnosticsOverviewResponse.model_validate(bundle.overview)


@router.get(
    "/monthly",
    response_model=DiagnosticsMonthlyResponse,
    summary="Calendar-complete monthly and yearly performance analysis",
)
def read_diagnostics_monthly(
    exit_profile: str = Query(default="scaled_33_33_34"),
) -> DiagnosticsMonthlyResponse:
    bundle = _load_bundle(exit_profile)
    return DiagnosticsMonthlyResponse.model_validate(bundle.monthly)


@router.get(
    "/cost-sensitivity",
    response_model=DiagnosticsCostSensitivityResponse,
    summary="Fee and slippage sensitivity across 6 execution-cost scenarios",
)
def read_diagnostics_cost_sensitivity(
    exit_profile: str = Query(default="scaled_33_33_34"),
) -> DiagnosticsCostSensitivityResponse:
    bundle = _load_bundle(exit_profile)
    return DiagnosticsCostSensitivityResponse.model_validate(bundle.cost_sensitivity)


@router.get(
    "/market-regimes",
    response_model=DiagnosticsMarketRegimesResponse,
    summary="Strictly causal trend and volatility regime performance breakdown",
)
def read_diagnostics_market_regimes(
    exit_profile: str = Query(default="scaled_33_33_34"),
) -> DiagnosticsMarketRegimesResponse:
    bundle = _load_bundle(exit_profile)
    return DiagnosticsMarketRegimesResponse.model_validate(bundle.market_regimes)


@router.get(
    "/trade-concentration",
    response_model=DiagnosticsTradeConcentrationResponse,
    summary="Top winners, largest losers, concentration shares, and diagnostic-only outlier removal",
)
def read_diagnostics_trade_concentration(
    exit_profile: str = Query(default="scaled_33_33_34"),
) -> DiagnosticsTradeConcentrationResponse:
    bundle = _load_bundle(exit_profile)
    return DiagnosticsTradeConcentrationResponse.model_validate(bundle.trade_concentration)


@router.get(
    "/stability",
    response_model=DiagnosticsStabilityResponse,
    summary="Chronological stability evaluation for fixed-rule SmartTrend v1.2",
)
def read_diagnostics_stability(
    exit_profile: str = Query(default="scaled_33_33_34"),
) -> DiagnosticsStabilityResponse:
    bundle = _load_bundle(exit_profile)
    return DiagnosticsStabilityResponse.model_validate(bundle.stability)
