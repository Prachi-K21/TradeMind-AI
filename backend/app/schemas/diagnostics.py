"""Pydantic v2 response schemas for Module B7 Diagnostics Lab API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class DiagnosticsProvenance(BaseModel):
    source_label: str
    is_exact_tradingview_crypto_btcusd: bool = False
    dataset_path: str
    exit_profile: str
    total_bars: int
    warmup_bars: int
    evaluated_bars: int
    first_ready_time_utc: Optional[str] = None
    last_bar_time_utc: Optional[str] = None
    gap_events_in_dataset: int
    total_missing_candles_in_dataset: int
    tradingview_parity_status: str = "UNVERIFIED"
    authoritative_accounting: str
    limitations: List[str]


class EquityDrawdownPoint(BaseModel):
    trade_index: int
    exit_time_utc: Optional[str] = None
    equity: float
    peak_equity: float
    drawdown_usd: float
    drawdown_pct: float


class MonthlyRow(BaseModel):
    period: str
    trade_count: int
    buy_trades: int
    sell_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    start_equity: float
    end_equity: float
    gross_pnl_usd: float
    fees_usd: float
    slippage_usd: float
    net_pnl_usd: float
    return_pct: float


class YearlyRow(BaseModel):
    year: str
    months_covered: int
    trade_count: int
    buy_trades: int
    sell_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    start_equity: float
    end_equity: float
    gross_pnl_usd: float
    fees_usd: float
    slippage_usd: float
    net_pnl_usd: float
    return_pct: float
    profit_factor: Optional[float] = None


class CalendarSummary(BaseModel):
    total_months: int
    positive_months: int
    negative_months: int
    zero_trade_months: int
    max_consecutive_negative_months: int
    best_month: Optional[MonthlyRow] = None
    worst_month: Optional[MonthlyRow] = None


class CalendarAccountBucket(BaseModel):
    monthly: List[MonthlyRow]
    yearly: List[YearlyRow]
    summary: CalendarSummary


class AccountDiagnostics(BaseModel):
    scope: str
    accounting_mode: str
    total_trades: int
    winning_trades: int
    losing_trades: int
    breakeven_trades: int
    win_rate_pct: float
    initial_capital: float
    final_equity: float
    net_pnl_usd: float
    net_return_pct: float
    gross_pnl_usd: float
    total_fees_usd: float
    total_slippage_usd: float
    profit_factor: Optional[float] = None
    average_r_multiple: float
    gross_average_r_multiple: float
    max_drawdown_usd: float
    max_drawdown_pct: float
    configured_risk_per_trade_pct: float
    avg_actual_risk_pct: float
    median_actual_risk_pct: float
    cap_bound_trades: int
    average_win_usd: float
    average_loss_usd: float
    payoff_ratio: Optional[float] = None
    largest_win_usd: float
    largest_loss_usd: float
    max_consecutive_wins: int
    max_consecutive_losses: int
    monthly_returns: List[MonthlyRow]
    yearly_returns: List[YearlyRow]
    calendar_summary: CalendarSummary
    equity_drawdown_curve: List[EquityDrawdownPoint]


class DiagnosticsOverviewResponse(BaseModel):
    source_provenance: DiagnosticsProvenance
    execution_assumptions: Dict[str, Any]
    layer1_signals: Dict[str, Any]
    accounts: Dict[str, AccountDiagnostics]


class DiagnosticsMonthlyResponse(BaseModel):
    source_provenance: DiagnosticsProvenance
    combined: CalendarAccountBucket
    buy: CalendarAccountBucket
    sell: CalendarAccountBucket


class CostScenarioScopeMetrics(BaseModel):
    trades_executed: int
    win_rate_pct: float
    final_equity: float
    net_pnl_usd: float
    net_return_pct: float
    gross_pnl_usd: float
    total_fees_usd: float
    total_slippage_usd: float
    profit_factor: Optional[float] = None
    max_drawdown_pct: float
    average_r_multiple: float


class CostScenarioRow(BaseModel):
    id: str
    label: str
    category: str
    description: str
    fee_rate_per_side: float
    slippage_bps: float
    sl_extra_slippage_bps: float
    buy: CostScenarioScopeMetrics
    sell: CostScenarioScopeMetrics
    combined: CostScenarioScopeMetrics


class DiagnosticsCostSensitivityResponse(BaseModel):
    source_provenance: DiagnosticsProvenance
    exit_profile: str
    scenarios: List[CostScenarioRow]
    cost_drag_attribution: Optional[Dict[str, Any]] = None


class RegimeBucketRow(BaseModel):
    regime: str
    bars_count: int
    pct_of_evaluated_bars: float
    trade_count: int
    buy_trades: int
    sell_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    gross_pnl_usd: float
    total_costs_usd: float
    net_pnl_usd: float
    profit_factor: Optional[float] = None
    average_r_multiple: float
    gross_average_r_multiple: float


class DiagnosticsMarketRegimesResponse(BaseModel):
    source_provenance: DiagnosticsProvenance
    methodology: Dict[str, str]
    evaluated_bars: int
    trend_regimes: List[RegimeBucketRow]
    volatility_regimes: List[RegimeBucketRow]
    cross_regimes: List[RegimeBucketRow]


class ConcentrationTradeRow(BaseModel):
    setup_id: int
    direction: str
    signal_time_utc: str
    entry_time_utc: str
    exit_time_utc: str
    entry_fill_price: float
    net_pnl_usd: float
    gross_pnl_usd: float
    fees_usd: float
    slippage_usd: float
    net_r_multiple: float
    exit_reason: str


class OutlierDiagnosticScenario(BaseModel):
    scenario: str
    diagnostic_only: bool
    trades_remaining: int
    net_pnl_usd: float
    implied_return_pct: float
    profit_factor: Optional[float] = None
    average_r_multiple: float


class ConcentrationAccountReport(BaseModel):
    diagnostic_disclaimer: str
    total_trades: int
    top_winning_trades: List[ConcentrationTradeRow]
    largest_losing_trades: List[ConcentrationTradeRow]
    concentration_metrics: Dict[str, Any]
    outlier_excluded_diagnostics: List[OutlierDiagnosticScenario]


class DiagnosticsTradeConcentrationResponse(BaseModel):
    source_provenance: DiagnosticsProvenance
    combined: ConcentrationAccountReport
    buy: ConcentrationAccountReport
    sell: ConcentrationAccountReport


class StabilityWindowRow(BaseModel):
    window: str
    role: str
    start_utc: str
    end_utc: str
    trades_executed: int
    buy_trades: int
    sell_trades: int
    win_rate_pct: float
    final_equity: float
    net_return_pct: float
    gross_pnl_usd: float
    total_costs_usd: float
    profit_factor: Optional[float] = None
    max_drawdown_pct: float
    average_r_multiple: float
    buy_net_return_pct: float
    sell_net_return_pct: float


class ChronologicalSplitReport(BaseModel):
    split_ratio: str
    in_sample_reference: StabilityWindowRow
    out_of_sample_holdout: StabilityWindowRow


class DiagnosticsStabilityResponse(BaseModel):
    source_provenance: DiagnosticsProvenance
    evaluation_type: str
    has_trainable_parameters: bool
    methodology_note: str
    chronological_split: Optional[ChronologicalSplitReport] = None
    quarterly_windows: List[StabilityWindowRow]
    stability_summary: Optional[Dict[str, Any]] = None
