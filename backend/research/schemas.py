"""Pydantic v2 schemas for Module B9.1 Research Data Layer and /api/research/* API."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class DataProvenance(BaseModel):
    """Explicit data provenance, verification status, and scope disclosure."""

    source_module: str
    source_label: str
    symbol: str
    timeframe: str
    dataset_file: Optional[str] = None
    artifact_file: Optional[str] = None
    is_exact_tradingview_crypto_btcusd: bool = False
    verification_status: str = "UNVERIFIED"
    notes: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# A. Historical Signals (reusing Module B6)
# ---------------------------------------------------------------------------


class ResearchSignalRecord(BaseModel):
    signal_id: str
    setup_id: Optional[int] = None
    bar_index: Optional[int] = None
    timestamp_utc: str
    candle_close_utc: Optional[str] = None
    symbol: str
    data_source: str
    timeframe: str
    direction: Literal["BUY", "SELL", "NO_SIGNAL"]
    entry: Optional[float] = None
    stop_loss: Optional[float] = None
    t1: Optional[float] = None
    t2: Optional[float] = None
    t3: Optional[float] = None
    risk_dist: Optional[float] = None
    rsi_14: Optional[float] = None
    macd_line: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None
    macd_status: Optional[str] = None
    atr_14: Optional[float] = None
    trend_15m: str = "Unknown"
    trend_1h: str = "Unknown"
    trend_4h: str = "Unknown"
    verification_status: str = "UNVERIFIED"
    provenance: DataProvenance


class SignalListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    symbol: str
    timeframe: str
    direction_filter: Optional[str] = None
    items: List[ResearchSignalRecord]
    provenance: DataProvenance


# ---------------------------------------------------------------------------
# B. Performance & Diagnostics (reusing Module B5, B7, B8.1 attribution)
# ---------------------------------------------------------------------------


class CostAssumptions(BaseModel):
    initial_capital: float
    risk_per_trade_pct: float
    max_position_notional_pct: float
    entry_mode: str
    fee_rate_per_side: float
    slippage_bps: float
    sl_extra_slippage_bps: float
    ambiguous_policy: str
    exit_profile: str


class AccountPerformanceSummary(BaseModel):
    scope: Literal["BUY_ONLY", "SELL_ONLY", "COMBINED"]
    accounting_mode: str
    cost_regime: Literal["baseline_cost_adjusted", "zero_cost"]
    evaluation_scope: Literal["full_history", "out_of_sample_descriptive_attribution"]
    initial_capital: float
    final_equity: float
    net_pnl_usd: float
    net_return_pct: float
    gross_pnl_usd: float
    total_fees_usd: float
    total_slippage_usd: float
    profit_factor: Optional[float] = None
    max_drawdown_usd: float
    max_drawdown_pct: float
    average_r_multiple: float
    gross_average_r_multiple: float
    trades_executed: int
    winning_trades: int
    losing_trades: int
    breakeven_trades: int
    win_rate_pct: float
    avg_actual_risk_pct: float
    cap_bound_trades: int
    avg_bars_held: float
    cost_assumptions: CostAssumptions


class PerformanceAccountSuite(BaseModel):
    cost_regime: Literal["baseline_cost_adjusted", "zero_cost"]
    evaluation_scope: Literal["full_history"] = "full_history"
    artifact_file: str
    evaluated_bars: int
    first_ready_time_utc: Optional[str] = None
    last_bar_time_utc: Optional[str] = None
    buy_only: AccountPerformanceSummary
    sell_only: AccountPerformanceSummary
    combined: AccountPerformanceSummary


class ResearchPerformanceResponse(BaseModel):
    exit_profile: str
    symbol: str
    data_source: str
    timeframe: str
    baseline_cost_adjusted: PerformanceAccountSuite
    zero_cost: Optional[PerformanceAccountSuite] = None
    zero_cost_availability_note: Optional[str] = None
    diagnostics_highlights: Optional[Dict[str, Any]] = None
    b8_1_regime_attribution: Optional[Dict[str, Any]] = None
    provenance: DataProvenance
    limitations: List[str]


# ---------------------------------------------------------------------------
# C. Market Regime Retrieval (strictly Module B8.1 — zero fallback to B8)
# ---------------------------------------------------------------------------


class ResearchRegimeSnapshot(BaseModel):
    available: bool
    unavailability_reason: Optional[str] = None
    model_version: Optional[str] = None
    feature_set_version: Optional[str] = None
    n_clusters: Optional[int] = None
    selection_mode: Optional[str] = None
    trained_at_utc: Optional[str] = None
    symbol: str = "COINBASE:BTCUSD"
    data_source: str = "COINBASE:BTC-USD"
    timeframe: str = "15m"
    candle_time_utc: Optional[str] = None
    bar_index: Optional[int] = None
    close_price: Optional[float] = None
    cluster_id: Optional[int] = None
    cluster_code: Optional[str] = None
    label: Optional[str] = None
    trend_classification: Optional[str] = None
    volatility_classification: Optional[str] = None
    excessive_switching: Optional[bool] = None
    confidence_tier: Optional[str] = None
    confidence_score: Optional[float] = None
    is_in_out_of_sample_window: Optional[bool] = None
    b7_rule_trend_regime: Optional[str] = None
    b7_rule_volatility_regime: Optional[str] = None
    training_metadata: Optional[Dict[str, Any]] = None
    predictive_disclaimer: str = (
        "Unsupervised K-Means clustering describes contemporaneous completed-candle market state only. "
        "It is NOT a predictive BUY/SELL signal and does NOT forecast future Bitcoin prices."
    )
    provenance: Optional[DataProvenance] = None


# ---------------------------------------------------------------------------
# D. SQLite Research Journal & Conversations
# ---------------------------------------------------------------------------


def _clean_tags(raw: List[str]) -> List[str]:
    seen = set()
    cleaned: List[str] = []
    for item in raw:
        t = str(item).strip()
        if not t:
            continue
        if len(t) > 40:
            raise ValueError("Each tag must be at most 40 characters.")
        low = t.lower()
        if low not in seen:
            seen.add(low)
            cleaned.append(t)
    if len(cleaned) > 15:
        raise ValueError("At most 15 tags are allowed per journal entry.")
    return cleaned


class JournalEntryCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=20000)
    signal_id: Optional[str] = Field(default=None, max_length=64)
    symbol: str = Field(default="COINBASE:BTCUSD", min_length=1, max_length=64)
    direction: Literal["BUY", "SELL", "NEUTRAL", "OBSERVATION"] = Field(default="OBSERVATION")
    tags: List[str] = Field(default_factory=list)

    @field_validator("title", "content", "symbol")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be blank.")
        return s

    @field_validator("signal_id")
    @classmethod
    def _strip_optional_signal_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @field_validator("tags")
    @classmethod
    def _validate_tags(cls, v: List[str]) -> List[str]:
        return _clean_tags(v)


class JournalEntryUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, min_length=1, max_length=20000)
    signal_id: Optional[str] = Field(default=None, max_length=64)
    symbol: Optional[str] = Field(default=None, min_length=1, max_length=64)
    direction: Optional[Literal["BUY", "SELL", "NEUTRAL", "OBSERVATION"]] = Field(default=None)
    tags: Optional[List[str]] = Field(default=None)

    @field_validator("title", "content", "symbol")
    @classmethod
    def _strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be blank.")
        return s

    @field_validator("signal_id")
    @classmethod
    def _strip_optional_signal_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @field_validator("tags")
    @classmethod
    def _validate_tags(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        return _clean_tags(v)


class JournalEntryResponse(BaseModel):
    id: int
    title: str
    content: str
    signal_id: Optional[str] = None
    symbol: str
    direction: str
    tags: List[str]
    created_at: str
    updated_at: str


class JournalListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[JournalEntryResponse]


class JournalDeleteResponse(BaseModel):
    deleted: bool
    id: int


class ConversationMessageCreate(BaseModel):
    role: Literal["user", "assistant", "system"] = "user"
    content: str = Field(..., min_length=1, max_length=32000)
    evidence_metadata: Optional[Dict[str, Any]] = None

    @field_validator("content")
    @classmethod
    def _strip_content(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Message content cannot be blank.")
        return s


class ConversationCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    initial_message: Optional[ConversationMessageCreate] = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Conversation title cannot be blank.")
        return s


class ConversationMessageResponse(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    created_at: str
    evidence_metadata: Optional[Dict[str, Any]] = None


class ConversationSummaryResponse(BaseModel):
    id: int
    title: str
    message_count: int
    created_at: str
    updated_at: str


class ConversationListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[ConversationSummaryResponse]


class ConversationDetailResponse(BaseModel):
    id: int
    title: str
    created_at: str
    updated_at: str
    messages: List[ConversationMessageResponse]


# ---------------------------------------------------------------------------
# E. Unified Context Builder & Research Overview
# ---------------------------------------------------------------------------


class ResearchContextResponse(BaseModel):
    context_version: str = "b9_1_context_v1"
    built_at_utc: str
    signal_id: str
    symbol: str
    data_source: str
    timeframe: str
    cross_source_alignment_verified: bool
    cross_source_alignment_notes: List[str]
    signal: ResearchSignalRecord
    indicators: Dict[str, Any]
    associated_market_regime: ResearchRegimeSnapshot
    backtest_evidence: Dict[str, Any]
    related_journal_entries: List[JournalEntryResponse]
    provenance: List[DataProvenance]
    limitations: List[str]
    gemini_context_ready: bool = True


class DataSourceStatus(BaseModel):
    module: str
    name: str
    available: bool
    source_path: Optional[str] = None
    detail: str


class ResearchOverviewResponse(BaseModel):
    module_version: str = "B9.1"
    generated_at_utc: str
    symbol: str
    data_source: str
    timeframe: str
    data_sources: List[DataSourceStatus]
    signal_summary: Dict[str, Any]
    performance_headline: Optional[Dict[str, Any]] = None
    current_regime: ResearchRegimeSnapshot
    journal_stats: Dict[str, Any]
    conversation_stats: Dict[str, Any]
    limitations: List[str]
