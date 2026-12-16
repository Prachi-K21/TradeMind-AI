"""FastAPI router for Module B8 ML Market Regime Detection Engine."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app.schemas.regimes import (
    RegimesClusterAnalysisResponse,
    RegimesHistoryResponse,
    RegimesModelMetricsResponse,
    RegimesOverviewResponse,
    RegimesStrategyPerformanceResponse,
    TrainRegimeRequest,
    TrainRegimeResponse,
)
from app.services.regime_service import (
    DEFAULT_REGIME_CSV,
    InvalidRegimeQueryError,
    MissingRegimeDatasetError,
    get_regime_store,
)
from ml.regime.persistence import DEFAULT_MODELS_DIR, RegimeModelNotFoundError

router = APIRouter(prefix="/api/regimes", tags=["ML Market Regimes (B8)"])


def get_regime_csv_path() -> Path:
    """Indirection hook enabling clean monkeypatching in tests."""
    return DEFAULT_REGIME_CSV


def get_regime_models_dir() -> Path:
    """Indirection hook enabling isolated artifact storage in tests."""
    return DEFAULT_MODELS_DIR


def _handle_errors(fn):
    try:
        return fn()
    except InvalidRegimeQueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RegimeModelNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MissingRegimeDatasetError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get(
    "/overview",
    response_model=RegimesOverviewResponse,
    summary="Current completed-candle ML regime classification and distribution",
)
def read_regimes_overview() -> RegimesOverviewResponse:
    return _handle_errors(
        lambda: RegimesOverviewResponse.model_validate(
            get_regime_store().get_overview(
                csv_path=get_regime_csv_path(),
                models_dir=get_regime_models_dir(),
            )
        )
    )


@router.get(
    "/history",
    response_model=RegimesHistoryResponse,
    summary="Historical ML regime timeline aligned to closed BTC candles",
)
def read_regimes_history(
    max_points: int = Query(default=500, ge=10, le=5000),
    split: str = Query(default="all", description="Filter timeline: all, train, or oos_test."),
) -> RegimesHistoryResponse:
    return _handle_errors(
        lambda: RegimesHistoryResponse.model_validate(
            get_regime_store().get_history(
                csv_path=get_regime_csv_path(),
                models_dir=get_regime_models_dir(),
                max_points=max_points,
                split_filter=split,
            )
        )
    )


@router.get(
    "/cluster-analysis",
    response_model=RegimesClusterAnalysisResponse,
    summary="Cluster feature profiles (centroids), interpretations, transition matrix, and B7 comparison",
)
def read_regimes_cluster_analysis() -> RegimesClusterAnalysisResponse:
    return _handle_errors(
        lambda: RegimesClusterAnalysisResponse.model_validate(
            get_regime_store().get_cluster_analysis(
                csv_path=get_regime_csv_path(),
                models_dir=get_regime_models_dir(),
            )
        )
    )


@router.get(
    "/strategy-performance",
    response_model=RegimesStrategyPerformanceResponse,
    summary="Authoritative B5 BUY/SELL/Combined strategy attribution by ML regime",
)
def read_regimes_strategy_performance(
    exit_profile: str = Query(default="scaled_33_33_34"),
) -> RegimesStrategyPerformanceResponse:
    return _handle_errors(
        lambda: RegimesStrategyPerformanceResponse.model_validate(
            get_regime_store().get_strategy_performance(
                csv_path=get_regime_csv_path(),
                models_dir=get_regime_models_dir(),
                exit_profile=exit_profile,
            )
        )
    )


@router.get(
    "/model-metrics",
    response_model=RegimesModelMetricsResponse,
    summary="Multi-K comparison (k=3,4,5), chronological validation, and B7 comparison metrics",
)
def read_regimes_model_metrics() -> RegimesModelMetricsResponse:
    return _handle_errors(
        lambda: RegimesModelMetricsResponse.model_validate(
            get_regime_store().get_model_metrics(
                csv_path=get_regime_csv_path(),
                models_dir=get_regime_models_dir(),
            )
        )
    )


@router.post(
    "/train",
    response_model=TrainRegimeResponse,
    summary="Explicitly train and persist K-Means ML regime model (chronological split only)",
)
def train_regimes_model(payload: TrainRegimeRequest = TrainRegimeRequest()) -> TrainRegimeResponse:
    return _handle_errors(
        lambda: TrainRegimeResponse.model_validate(
            get_regime_store().train_and_persist(
                csv_path=get_regime_csv_path(),
                models_dir=get_regime_models_dir(),
                n_clusters=payload.n_clusters,
                compare_k=payload.compare_k,
                train_ratio=payload.train_ratio,
                random_state=payload.random_state,
            )
        )
    )
