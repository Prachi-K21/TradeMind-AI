"""Pydantic v2 schemas for Module B8 ML Market Regime Detection API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TrainRegimeRequest(BaseModel):
    """Validated training request payload for POST /api/regimes/train."""

    n_clusters: Optional[int] = Field(
        default=None,
        ge=3,
        le=6,
        description="Optional explicit K override (3..6); omit or null for data-driven selection.",
    )
    compare_k: List[int] = Field(default_factory=lambda: [3, 4, 5], description="Candidate k values to compare.")
    train_ratio: float = Field(default=0.70, ge=0.50, le=0.85, description="Chronological training fraction.")
    random_state: int = Field(default=42, ge=0, le=100000)


class CurrentRegimeSnapshot(BaseModel):
    bar_index: int
    candle_time_utc: str
    close_price: float
    cluster_id: int
    cluster_code: str
    label: str
    trend_classification: str
    volatility_classification: str
    excessive_switching: bool = False
    confidence_tier: str
    confidence_score: float
    is_in_out_of_sample_window: bool
    b7_rule_trend_regime: str
    b7_rule_volatility_regime: str
    features: Dict[str, Optional[float]]


class RegimeDistributionRow(BaseModel):
    cluster_id: int
    cluster_code: str
    label: str
    trend_classification: str
    volatility_classification: str
    excessive_switching: bool = False
    train_bar_count: int
    train_share_pct: float
    test_bar_count: int
    test_share_pct: float
    full_bar_count: int
    full_share_pct: float
    confidence_tier: str
    confidence_score: float


class RegimesOverviewResponse(BaseModel):
    metadata: Dict[str, Any]
    current_completed_candle: Optional[CurrentRegimeSnapshot] = None
    distribution: List[RegimeDistributionRow]
    b7_comparison_summary: Dict[str, Any]
    limitations: List[str]


class RegimeHistoryPoint(BaseModel):
    bar_index: int
    time_utc: str
    close: float
    cluster_id: int
    label: str
    split: str  # "train" or "oos_test"
    b7_trend_regime: str
    b7_volatility_regime: str


class RegimesHistoryResponse(BaseModel):
    metadata: Dict[str, Any]
    total_valid_bars: int
    returned_points: int
    downsample_stride: int
    points: List[RegimeHistoryPoint]


class RegimesClusterAnalysisResponse(BaseModel):
    metadata: Dict[str, Any]
    feature_profile_disclaimer: str
    cluster_profiles: List[Dict[str, Any]]
    transition_train: Dict[str, Any]
    transition_test: Dict[str, Any]
    transition_full: Dict[str, Any]
    b7_comparison: Dict[str, Any]


class RegimesStrategyPerformanceResponse(BaseModel):
    metadata: Dict[str, Any]
    exit_profile: str
    accounting_note: str
    full_history_descriptive: Dict[str, Any]
    out_of_sample_test_window: Dict[str, Any]


class RegimesModelMetricsResponse(BaseModel):
    metadata: Dict[str, Any]
    k_selection_rationale: str
    multi_k_comparison: List[Dict[str, Any]]
    chronological_validation: Dict[str, Any]
    b7_comparison: Dict[str, Any]


class TrainRegimeResponse(BaseModel):
    status: str
    artifact_file: str
    meta_file: str
    metadata: Dict[str, Any]
    k_selection_rationale: str
    cluster_profiles: List[Dict[str, Any]]
    multi_k_comparison: List[Dict[str, Any]]
    chronological_validation_summary: Optional[Dict[str, Any]] = None
