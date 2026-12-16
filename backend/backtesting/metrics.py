"""Layer 1 signal metrics, Layer 2 backtest metrics, and TradingView parity formatter (Module B2).

Always evaluates BUY and SELL separately alongside combined totals. Never invents
metrics or extrapolates profitability.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence

from backtesting.signal_engine import SignalSetup


@dataclass
class SkippedSetupEvent:
    """Audit record for any Layer 1 setup not executed in Layer 2 (never silently discarded)."""

    setup_id: int
    direction: str
    signal_bar_index: int
    signal_time_utc: str
    reason: str
    missing_bars_before_entry: int = 0
    account_equity_at_skip: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutedTrade:
    """Layer 2 execution record tied to a Layer 1 ``SignalSetup``."""

    setup_id: int
    direction: str  # "BUY" or "SELL"
    signal_bar_index: int
    signal_time_utc: str
    entry_bar_index: int
    entry_time_utc: str
    exit_bar_index: int
    exit_time_utc: str
    entry_raw_price: float
    entry_fill_price: float
    sl: float
    t1: float
    t2: float
    t3: float
    quantity: float
    initial_risk_usd: float
    gross_pnl_usd: float
    fees_usd: float
    slippage_usd: float
    net_pnl_usd: float
    gross_r_multiple: float
    net_r_multiple: float
    exit_reason: str
    bars_held: int
    data_gap_affected: bool
    ambiguous_hit: bool
    excluded: bool = False
    entry_notional_usd: float = 0.0
    entry_fee_usd: float = 0.0
    configured_risk_pct: float = 1.0
    actual_risk_pct: float = 0.0
    notional_cap_bound: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SignalBucketMetrics:
    """Layer 1 indicator signal metrics for BUY, SELL, or Combined."""

    scope: str
    total_setups: int
    completed_setups: int
    open_at_end: int
    t1_hits: int
    t1_hit_rate_pct: float
    t2_hits: int
    t2_hit_rate_pct: float
    t3_hits: int
    t3_hit_rate_pct: float
    sl_hits_total: int
    sl_hit_rate_pct: float
    sl_before_t1: int
    sl_after_t1: int
    sl_after_t2: int
    expired_total: int
    expired_no_target: int
    expired_after_t1: int
    expired_after_t2: int
    expired_rate_pct: float
    ambiguous_setups: int
    ambiguous_rate_pct: float
    replaced_setups: int
    data_gap_affected_setups: int
    avg_bars_held: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutionBucketMetrics:
    """Layer 2 cost-adjusted strategy execution metrics for BUY, SELL, or Combined.

    Each bucket is compounded strictly from its own independent ``initial_capital``.
    """

    scope: str
    accounting_mode: str
    exit_profile: str
    entry_mode: str
    ambiguous_policy: str
    fee_rate_per_side: float
    slippage_bps: float
    sl_extra_slippage_bps: float
    configured_risk_per_trade_pct: float
    avg_actual_risk_pct: float
    median_actual_risk_pct: float
    cap_bound_trades: int
    initial_capital: float
    final_equity: float
    trades_executed: int
    excluded_trades: int
    cancelled_missing_next_bar: int
    skipped_entry_gap: int
    halted_after_bankruptcy: int
    trading_halted_bankrupt: bool
    bankruptcy_time_utc: Optional[str]
    winning_trades: int
    losing_trades: int
    breakeven_trades: int
    win_rate_pct: float
    gross_pnl_usd: float
    total_fees_usd: float
    total_slippage_usd: float
    net_pnl_usd: float
    net_return_pct: float
    profit_factor: Optional[float]
    max_drawdown_usd: float
    max_drawdown_pct: float
    average_r_multiple: float
    gross_average_r_multiple: float
    data_gap_affected_trades: int
    avg_bars_held: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _pct(num: int, den: int) -> float:
    return round((num / den) * 100.0, 2) if den > 0 else 0.0


def compute_signal_metrics(setups: Sequence[SignalSetup], scope: str) -> SignalBucketMetrics:
    """Compute Layer 1 signal outcome counts & rates for a subset of setups."""
    total = len(setups)
    completed = [s for s in setups if s.outcome_status != "OPEN_AT_END"]
    open_at_end = total - len(completed)
    denom = len(completed)

    t1_hits = sum(1 for s in completed if s.t1_hit)
    t2_hits = sum(1 for s in completed if s.t2_hit)
    t3_hits = sum(1 for s in completed if s.outcome_status == "CLOSED: T3 HIT")

    sl_before_t1 = sum(1 for s in completed if s.outcome_status == "CLOSED: SL HIT (BEFORE T1)")
    sl_after_t1 = sum(1 for s in completed if s.outcome_status == "CLOSED: SL HIT (AFTER T1)")
    sl_after_t2 = sum(1 for s in completed if s.outcome_status == "CLOSED: SL HIT (AFTER T2)")
    sl_total = sl_before_t1 + sl_after_t1 + sl_after_t2

    exp_none = sum(1 for s in completed if s.outcome_status == "EXPIRED (TIME LIMIT)")
    exp_t1 = sum(1 for s in completed if s.outcome_status == "EXPIRED (AFTER T1)")
    exp_t2 = sum(1 for s in completed if s.outcome_status == "EXPIRED (AFTER T2)")
    exp_total = exp_none + exp_t1 + exp_t2

    ambiguous = sum(1 for s in completed if s.outcome_status.startswith("CLOSED: AMBIGUOUS"))
    replaced = sum(1 for s in completed if s.outcome_status == "CLOSED: REPLACED BY OPPOSITE")
    gap_affected = sum(1 for s in setups if s.data_gap_affected)
    avg_bars = round(sum(s.bars_held for s in completed) / denom, 2) if denom > 0 else 0.0

    return SignalBucketMetrics(
        scope=scope,
        total_setups=total,
        completed_setups=denom,
        open_at_end=open_at_end,
        t1_hits=t1_hits,
        t1_hit_rate_pct=_pct(t1_hits, denom),
        t2_hits=t2_hits,
        t2_hit_rate_pct=_pct(t2_hits, denom),
        t3_hits=t3_hits,
        t3_hit_rate_pct=_pct(t3_hits, denom),
        sl_hits_total=sl_total,
        sl_hit_rate_pct=_pct(sl_total, denom),
        sl_before_t1=sl_before_t1,
        sl_after_t1=sl_after_t1,
        sl_after_t2=sl_after_t2,
        expired_total=exp_total,
        expired_no_target=exp_none,
        expired_after_t1=exp_t1,
        expired_after_t2=exp_t2,
        expired_rate_pct=_pct(exp_total, denom),
        ambiguous_setups=ambiguous,
        ambiguous_rate_pct=_pct(ambiguous, denom),
        replaced_setups=replaced,
        data_gap_affected_setups=gap_affected,
        avg_bars_held=avg_bars,
    )


def compute_equity_and_drawdown(
    trades: Sequence[ExecutedTrade],
    initial_capital: float,
) -> tuple[List[float], float, float]:
    """Compute chronological equity curve and peak-to-trough max drawdown."""
    equity = float(initial_capital)
    peak = equity
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    curve = [equity]

    ordered = sorted(
        (t for t in trades if not t.excluded),
        key=lambda t: (t.exit_bar_index, t.setup_id),
    )
    for t in ordered:
        equity += t.net_pnl_usd
        curve.append(round(equity, 4))
        if equity > peak:
            peak = equity
        dd_usd = peak - equity
        dd_pct = (dd_usd / peak) * 100.0 if peak > 0 else 0.0
        if dd_usd > max_dd_usd:
            max_dd_usd = dd_usd
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct

    return curve, round(max_dd_usd, 2), round(max_dd_pct, 2)


def compute_execution_metrics(
    trades: Sequence[ExecutedTrade],
    *,
    scope: str,
    initial_capital: float,
    exit_profile: str,
    entry_mode: str,
    ambiguous_policy: str,
    fee_rate_per_side: float,
    slippage_bps: float,
    sl_extra_slippage_bps: float,
    configured_risk_per_trade_pct: float = 1.0,
    cancelled_missing_next_bar: int = 0,
    skipped_entry_gap: int = 0,
    halted_after_bankruptcy: int = 0,
    trading_halted_bankrupt: bool = False,
    bankruptcy_time_utc: Optional[str] = None,
    accounting_mode: str = "independent_account",
) -> ExecutionBucketMetrics:
    """Compute Layer 2 cost-adjusted backtest performance metrics for BUY, SELL, or Combined."""
    active = [t for t in trades if not t.excluded]
    excluded = len(trades) - len(active)
    n = len(active)

    wins = [t for t in active if t.net_pnl_usd > 1e-9]
    losses = [t for t in active if t.net_pnl_usd < -1e-9]
    breakevens = n - len(wins) - len(losses)

    gross_pnl = sum(t.gross_pnl_usd for t in active)
    total_fees = sum(t.fees_usd for t in active)
    total_slippage = sum(t.slippage_usd for t in active)
    net_pnl = sum(t.net_pnl_usd for t in active)

    sum_win_pnl = sum(t.net_pnl_usd for t in wins)
    sum_loss_pnl = abs(sum(t.net_pnl_usd for t in losses))
    profit_factor: Optional[float] = (
        round(sum_win_pnl / sum_loss_pnl, 4) if sum_loss_pnl > 1e-9 else None
    )

    curve, max_dd_usd, max_dd_pct = compute_equity_and_drawdown(active, initial_capital)
    final_equity = round(curve[-1], 2)
    net_return_pct = round(((final_equity - initial_capital) / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0

    avg_r = round(sum(t.net_r_multiple for t in active) / n, 4) if n > 0 else 0.0
    gross_avg_r = round(sum(t.gross_r_multiple for t in active) / n, 4) if n > 0 else 0.0
    gap_trades = sum(1 for t in active if t.data_gap_affected)
    avg_bars = round(sum(t.bars_held for t in active) / n, 2) if n > 0 else 0.0

    if n > 0:
        actual_risks = sorted(t.actual_risk_pct for t in active)
        avg_actual_risk = round(sum(actual_risks) / n, 4)
        mid = n // 2
        median_actual_risk = round(
            actual_risks[mid] if n % 2 == 1 else (actual_risks[mid - 1] + actual_risks[mid]) / 2.0,
            4,
        )
        cap_bound = sum(1 for t in active if t.notional_cap_bound)
    else:
        avg_actual_risk = 0.0
        median_actual_risk = 0.0
        cap_bound = 0

    return ExecutionBucketMetrics(
        scope=scope,
        accounting_mode=accounting_mode,
        exit_profile=exit_profile,
        entry_mode=entry_mode,
        ambiguous_policy=ambiguous_policy,
        fee_rate_per_side=fee_rate_per_side,
        slippage_bps=slippage_bps,
        sl_extra_slippage_bps=sl_extra_slippage_bps,
        configured_risk_per_trade_pct=round(configured_risk_per_trade_pct, 4),
        avg_actual_risk_pct=avg_actual_risk,
        median_actual_risk_pct=median_actual_risk,
        cap_bound_trades=cap_bound,
        initial_capital=round(initial_capital, 2),
        final_equity=final_equity,
        trades_executed=n,
        excluded_trades=excluded,
        cancelled_missing_next_bar=cancelled_missing_next_bar,
        skipped_entry_gap=skipped_entry_gap,
        halted_after_bankruptcy=halted_after_bankruptcy,
        trading_halted_bankrupt=trading_halted_bankrupt,
        bankruptcy_time_utc=bankruptcy_time_utc,
        winning_trades=len(wins),
        losing_trades=len(losses),
        breakeven_trades=breakevens,
        win_rate_pct=_pct(len(wins), n),
        gross_pnl_usd=round(gross_pnl, 2),
        total_fees_usd=round(total_fees, 2),
        total_slippage_usd=round(total_slippage, 2),
        net_pnl_usd=round(net_pnl, 2),
        net_return_pct=net_return_pct,
        profit_factor=profit_factor,
        max_drawdown_usd=max_dd_usd,
        max_drawdown_pct=max_dd_pct,
        average_r_multiple=avg_r,
        gross_average_r_multiple=gross_avg_r,
        data_gap_affected_trades=gap_trades,
        avg_bars_held=avg_bars,
    )


def build_parity_sample(
    setups: Sequence[SignalSetup],
    *,
    per_direction_recent: int = 10,
) -> List[Dict[str, Any]]:
    """Build a structured TradingView parity verification sample (recent BUY + recent SELL).

    Each row includes exact UTC timestamp, reference close Entry, frozen SL/T1/T2/T3,
    RSI, ATR, outcome status, and blank ``tv_verified`` / ``tv_notes`` fields for
    side-by-side manual verification on TradingView ``COINBASE:BTCUSD`` (15m).
    """
    buys = [s for s in setups if s.direction == "BUY"][-per_direction_recent:]
    sells = [s for s in setups if s.direction == "SELL"][-per_direction_recent:]
    combined = sorted(buys + sells, key=lambda s: s.signal_bar_index)

    rows: List[Dict[str, Any]] = []
    for s in combined:
        rows.append(
            {
                "setup_id": s.setup_id,
                "direction": s.direction,
                "signal_time_utc": s.signal_time_utc,
                "entry_ref_close": s.entry_ref_close,
                "sl": s.sl,
                "t1": s.t1,
                "t2": s.t2,
                "t3": s.t3,
                "atr_at_signal": s.atr_at_signal,
                "rsi_at_signal": s.rsi_at_signal,
                "outcome_status": s.outcome_status,
                "exit_time_utc": s.exit_time_utc,
                "bars_held": s.bars_held,
                "data_gap_affected": s.data_gap_affected,
                "tv_symbol_for_parity": "COINBASE:BTCUSD",
                "tv_verified": "PENDING",
                "tv_notes": "",
            }
        )
    return rows
