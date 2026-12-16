"""Strategy Robustness & Performance Diagnostics Lab (Module B7).

Strictly read-only diagnostic engine built on top of the corrected Module B5
backtesting engine (``backtesting.engine``) and unmodified SmartTrend v1.2
signal replay (``backtesting.signal_engine``) + causal indicators
(``backtesting.indicators``).

Design invariants:
- Preserves independent B5 compounded accounts (BUY-only, SELL-only, COMBINED),
  each starting at $10,000.00 with strict 1x fee-reserved spot cap.
- Zero lookahead bias in market regime classification (uses strictly trailing
  closed candles only).
- Zero silent modification of strategy rules, signals, or B2/B5 results.
- Outlier-excluded tables are explicitly labeled DIAGNOSTIC ONLY.
- Chronological stability explicitly discloses that SmartTrend v1.2 has zero
  trainable parameters (no fake ML optimization).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from backtesting.engine import (
    EXIT_PROFILE_WEIGHTS,
    BacktestReport,
    ExecutionConfig,
    _simulate_account_stream,
    run_backtest,
)
from backtesting.indicators import (
    align_confirmed_htf_values,
    atr_series,
    ema_series,
    resample_real_htf_bars,
    rsi_series,
)
from backtesting.metrics import ExecutedTrade, ExecutionBucketMetrics
from backtesting.signal_engine import (
    SignalReplayResult,
    SmartTrendConfig,
    classify_htf_trend,
    classify_itf_trend,
    replay_smarttrend_signals,
)

# Authoritative B5 baseline execution parameters (unmodified)
B5_BASELINE_FEE_RATE = 0.0006
B5_BASELINE_SLIPPAGE_BPS = 2.0
B5_BASELINE_SL_EXTRA_SLIPPAGE_BPS = 5.0

# Causal regime classification parameters (documented verbatim in API & report)
TREND_ER_HTF_WINDOW = 42          # 42 closed 4H bars = 7.0 days trailing Efficiency Ratio
TREND_SIDEWAYS_ER_THRESHOLD = 0.20  # ER < 0.20 indicates choppy/sideways 4H path
VOL_ROLLING_WINDOW_15M = 2880     # 2,880 x 15m bars = 30.0 days trailing ATR% median
VOL_MIN_HISTORY_15M = 96          # Require at least 1.0 day of trailing ATR% history


def _safe_round(val: Optional[float], digits: int = 2) -> Optional[float]:
    if val is None or not math.isfinite(val):
        return None
    return round(float(val), digits)


def _extract_utc_epoch_seconds(df: pd.DataFrame) -> Tuple[np.ndarray, List[str]]:
    parsed = pd.to_datetime(df["time"], utc=True, errors="raise")
    ts_raw = parsed.astype("int64").to_numpy()
    unit = str(parsed.dtype)
    if "ns" in unit:
        ts_sec = ts_raw // 10**9
    elif "us" in unit:
        ts_sec = ts_raw // 10**6
    elif "ms" in unit:
        ts_sec = ts_raw // 10**3
    else:
        ts_sec = ts_raw
    iso_strs = parsed.dt.strftime("%Y-%m-%dT%H:%M:%SZ").tolist()
    return ts_sec.astype(np.int64), iso_strs


def _ordered_active_trades(trades: Sequence[ExecutedTrade]) -> List[ExecutedTrade]:
    return sorted(
        (t for t in trades if not t.excluded),
        key=lambda t: (t.exit_bar_index, t.setup_id),
    )


def _compute_streak_and_extrema(trades: Sequence[ExecutedTrade]) -> Dict[str, Any]:
    """Compute avg win/loss, largest win/loss, payoff ratio, and max win/loss streaks."""
    ordered = _ordered_active_trades(trades)
    wins = [t.net_pnl_usd for t in ordered if t.net_pnl_usd > 1e-9]
    losses = [t.net_pnl_usd for t in ordered if t.net_pnl_usd < -1e-9]

    avg_win = round(sum(wins) / len(wins), 2) if wins else 0.0
    avg_loss = round(sum(losses) / len(losses), 2) if losses else 0.0
    largest_win = round(max(wins), 2) if wins else 0.0
    largest_loss = round(min(losses), 2) if losses else 0.0
    payoff_ratio = round(avg_win / abs(avg_loss), 4) if (wins and abs(avg_loss) > 1e-9) else None

    max_consec_wins = 0
    max_consec_losses = 0
    cur_wins = 0
    cur_losses = 0
    for t in ordered:
        if t.net_pnl_usd > 1e-9:
            cur_wins += 1
            cur_losses = 0
            if cur_wins > max_consec_wins:
                max_consec_wins = cur_wins
        elif t.net_pnl_usd < -1e-9:
            cur_losses += 1
            cur_wins = 0
            if cur_losses > max_consec_losses:
                max_consec_losses = cur_losses
        else:
            cur_wins = 0
            cur_losses = 0

    return {
        "average_win_usd": avg_win,
        "average_loss_usd": avg_loss,
        "payoff_ratio": payoff_ratio,
        "largest_win_usd": largest_win,
        "largest_loss_usd": largest_loss,
        "max_consecutive_wins": max_consec_wins,
        "max_consecutive_losses": max_consec_losses,
    }


def compute_equity_drawdown_series(
    trades: Sequence[ExecutedTrade],
    initial_capital: float,
    start_time_utc: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build chronological equity and peak-to-trough drawdown series for charting."""
    ordered = _ordered_active_trades(trades)
    equity = float(initial_capital)
    peak = equity
    series: List[Dict[str, Any]] = [
        {
            "trade_index": 0,
            "exit_time_utc": start_time_utc or (ordered[0].entry_time_utc if ordered else None),
            "equity": round(equity, 2),
            "peak_equity": round(peak, 2),
            "drawdown_usd": 0.0,
            "drawdown_pct": 0.0,
        }
    ]

    for idx, t in enumerate(ordered, start=1):
        equity += t.net_pnl_usd
        if equity > peak:
            peak = equity
        dd_usd = peak - equity
        dd_pct = (dd_usd / peak) * 100.0 if peak > 0 else 0.0
        series.append(
            {
                "trade_index": idx,
                "exit_time_utc": t.exit_time_utc,
                "equity": round(equity, 2),
                "peak_equity": round(peak, 2),
                "drawdown_usd": round(dd_usd, 2),
                "drawdown_pct": round(dd_pct, 2),
            }
        )
    return series


def _all_calendar_months(start_iso: Optional[str], end_iso: Optional[str]) -> List[str]:
    """Enumerate every calendar YYYY-MM between start_iso and end_iso inclusive."""
    if not start_iso or not end_iso:
        return []
    start_ts = pd.Timestamp(start_iso)
    end_ts = pd.Timestamp(end_iso)
    if start_ts > end_ts:
        return []
    months: List[str] = []
    y, m = start_ts.year, start_ts.month
    while (y, m) <= (end_ts.year, end_ts.month):
        months.append(f"{y:04d}-{m:02d}")
        if m == 12:
            y += 1
            m = 1
        else:
            m += 1
    return months


def compute_monthly_and_yearly_breakdown(
    trades: Sequence[ExecutedTrade],
    *,
    initial_capital: float,
    start_time_utc: Optional[str],
    end_time_utc: Optional[str],
) -> Dict[str, Any]:
    """Compute calendar-complete monthly and yearly performance without omitting zero-trade months."""
    ordered = _ordered_active_trades(trades)

    # Determine full calendar range (prefer dataset evaluated window; fall back to trade span)
    eff_start = start_time_utc or (ordered[0].exit_time_utc if ordered else None)
    eff_end = end_time_utc or (ordered[-1].exit_time_utc if ordered else None)
    months = _all_calendar_months(eff_start, eff_end)

    trades_by_month: Dict[str, List[ExecutedTrade]] = {ym: [] for ym in months}
    for t in ordered:
        ym = t.exit_time_utc[:7]
        if ym not in trades_by_month:
            trades_by_month[ym] = []
            months.append(ym)
        trades_by_month[ym].append(t)
    months = sorted(set(months))

    running_equity = float(initial_capital)
    monthly_rows: List[Dict[str, Any]] = []
    consec_neg = 0
    max_consec_neg = 0

    for ym in months:
        m_trades = trades_by_month.get(ym, [])
        start_eq = running_equity
        net_pnl = sum(t.net_pnl_usd for t in m_trades)
        gross_pnl = sum(t.gross_pnl_usd for t in m_trades)
        fees = sum(t.fees_usd for t in m_trades)
        slippage = sum(t.slippage_usd for t in m_trades)
        end_eq = start_eq + net_pnl
        ret_pct = ((end_eq - start_eq) / start_eq) * 100.0 if start_eq > 1e-9 else 0.0

        buy_n = sum(1 for t in m_trades if t.direction == "BUY")
        sell_n = sum(1 for t in m_trades if t.direction == "SELL")
        wins_n = sum(1 for t in m_trades if t.net_pnl_usd > 1e-9)
        losses_n = sum(1 for t in m_trades if t.net_pnl_usd < -1e-9)
        win_rate = round((wins_n / len(m_trades)) * 100.0, 2) if m_trades else 0.0

        if net_pnl < -1e-9:
            consec_neg += 1
            if consec_neg > max_consec_neg:
                max_consec_neg = consec_neg
        else:
            consec_neg = 0

        monthly_rows.append(
            {
                "period": ym,
                "trade_count": len(m_trades),
                "buy_trades": buy_n,
                "sell_trades": sell_n,
                "winning_trades": wins_n,
                "losing_trades": losses_n,
                "win_rate_pct": win_rate,
                "start_equity": round(start_eq, 2),
                "end_equity": round(end_eq, 2),
                "gross_pnl_usd": round(gross_pnl, 2),
                "fees_usd": round(fees, 2),
                "slippage_usd": round(slippage, 2),
                "net_pnl_usd": round(net_pnl, 2),
                "return_pct": round(ret_pct, 2),
            }
        )
        running_equity = end_eq

    # Yearly aggregation built directly from chronological monthly rows (exact equity continuity)
    years = sorted({row["period"][:4] for row in monthly_rows})
    yearly_rows: List[Dict[str, Any]] = []
    for yr in years:
        y_months = [r for r in monthly_rows if r["period"].startswith(yr)]
        y_trades = [t for t in ordered if t.exit_time_utc.startswith(yr)]
        start_eq = y_months[0]["start_equity"]
        end_eq = y_months[-1]["end_equity"]
        net_pnl = sum(t.net_pnl_usd for t in y_trades)
        gross_pnl = sum(t.gross_pnl_usd for t in y_trades)
        fees = sum(t.fees_usd for t in y_trades)
        slippage = sum(t.slippage_usd for t in y_trades)
        ret_pct = ((end_eq - start_eq) / start_eq) * 100.0 if start_eq > 1e-9 else 0.0
        wins_n = sum(1 for t in y_trades if t.net_pnl_usd > 1e-9)
        losses_n = sum(1 for t in y_trades if t.net_pnl_usd < -1e-9)
        sum_w = sum(t.net_pnl_usd for t in y_trades if t.net_pnl_usd > 1e-9)
        sum_l = abs(sum(t.net_pnl_usd for t in y_trades if t.net_pnl_usd < -1e-9))
        pf = round(sum_w / sum_l, 4) if sum_l > 1e-9 else None

        yearly_rows.append(
            {
                "year": yr,
                "months_covered": len(y_months),
                "trade_count": len(y_trades),
                "buy_trades": sum(1 for t in y_trades if t.direction == "BUY"),
                "sell_trades": sum(1 for t in y_trades if t.direction == "SELL"),
                "winning_trades": wins_n,
                "losing_trades": losses_n,
                "win_rate_pct": round((wins_n / len(y_trades)) * 100.0, 2) if y_trades else 0.0,
                "start_equity": round(start_eq, 2),
                "end_equity": round(end_eq, 2),
                "gross_pnl_usd": round(gross_pnl, 2),
                "fees_usd": round(fees, 2),
                "slippage_usd": round(slippage, 2),
                "net_pnl_usd": round(net_pnl, 2),
                "return_pct": round(ret_pct, 2),
                "profit_factor": pf,
            }
        )

    active_months = [r for r in monthly_rows if r["trade_count"] > 0]
    best_month = max(active_months, key=lambda r: r["return_pct"]) if active_months else None
    worst_month = min(active_months, key=lambda r: r["return_pct"]) if active_months else None

    return {
        "monthly": monthly_rows,
        "yearly": yearly_rows,
        "summary": {
            "total_months": len(monthly_rows),
            "positive_months": sum(1 for r in monthly_rows if r["net_pnl_usd"] > 1e-9),
            "negative_months": sum(1 for r in monthly_rows if r["net_pnl_usd"] < -1e-9),
            "zero_trade_months": sum(1 for r in monthly_rows if r["trade_count"] == 0),
            "max_consecutive_negative_months": max_consec_neg,
            "best_month": best_month,
            "worst_month": worst_month,
        },
    }


def _build_account_diagnostics(
    metrics: ExecutionBucketMetrics,
    trades: Sequence[ExecutedTrade],
    *,
    start_time_utc: Optional[str],
    end_time_utc: Optional[str],
) -> Dict[str, Any]:
    extrema = _compute_streak_and_extrema(trades)
    cal = compute_monthly_and_yearly_breakdown(
        trades,
        initial_capital=metrics.initial_capital,
        start_time_utc=start_time_utc,
        end_time_utc=end_time_utc,
    )
    return {
        "scope": metrics.scope,
        "accounting_mode": metrics.accounting_mode,
        "total_trades": metrics.trades_executed,
        "winning_trades": metrics.winning_trades,
        "losing_trades": metrics.losing_trades,
        "breakeven_trades": metrics.breakeven_trades,
        "win_rate_pct": metrics.win_rate_pct,
        "initial_capital": metrics.initial_capital,
        "final_equity": metrics.final_equity,
        "net_pnl_usd": metrics.net_pnl_usd,
        "net_return_pct": metrics.net_return_pct,
        "gross_pnl_usd": metrics.gross_pnl_usd,
        "total_fees_usd": metrics.total_fees_usd,
        "total_slippage_usd": metrics.total_slippage_usd,
        "profit_factor": metrics.profit_factor,
        "average_r_multiple": metrics.average_r_multiple,
        "gross_average_r_multiple": metrics.gross_average_r_multiple,
        "max_drawdown_usd": metrics.max_drawdown_usd,
        "max_drawdown_pct": metrics.max_drawdown_pct,
        "configured_risk_per_trade_pct": metrics.configured_risk_per_trade_pct,
        "avg_actual_risk_pct": metrics.avg_actual_risk_pct,
        "median_actual_risk_pct": metrics.median_actual_risk_pct,
        "cap_bound_trades": metrics.cap_bound_trades,
        **extrema,
        "monthly_returns": cal["monthly"],
        "yearly_returns": cal["yearly"],
        "calendar_summary": cal["summary"],
        "equity_drawdown_curve": compute_equity_drawdown_series(
            trades,
            initial_capital=metrics.initial_capital,
            start_time_utc=start_time_utc,
        ),
    }


def compute_cost_sensitivity_analysis(
    df: pd.DataFrame,
    *,
    replay: SignalReplayResult,
    exit_profile: str = "scaled_33_33_34",
    signal_config: Optional[SmartTrendConfig] = None,
) -> Dict[str, Any]:
    """Run fee & slippage sensitivity across 6 transparent scenarios on identical signals."""
    sig_cfg = signal_config or SmartTrendConfig()
    if exit_profile not in EXIT_PROFILE_WEIGHTS:
        raise ValueError(f"Unsupported exit_profile: {exit_profile}")

    scenarios_spec = [
        {
            "id": "zero_cost",
            "label": "Zero-Cost Baseline",
            "category": "reference",
            "description": "Theoretical zero-fee, zero-slippage execution on identical next-bar open entries.",
            "fee_rate_per_side": 0.0,
            "slippage_bps": 0.0,
            "sl_extra_slippage_bps": 0.0,
        },
        {
            "id": "fees_only_b5",
            "label": "Fees Only (0.06%/side, 0 bps slip)",
            "category": "attribution",
            "description": "Isolates pure B5 trading fee impact with zero slippage.",
            "fee_rate_per_side": B5_BASELINE_FEE_RATE,
            "slippage_bps": 0.0,
            "sl_extra_slippage_bps": 0.0,
        },
        {
            "id": "slippage_only_b5",
            "label": "Slippage Only (0% fee, 2+5 bps slip)",
            "category": "attribution",
            "description": "Isolates pure B5 base + stop-loss slippage impact with zero fees.",
            "fee_rate_per_side": 0.0,
            "slippage_bps": B5_BASELINE_SLIPPAGE_BPS,
            "sl_extra_slippage_bps": B5_BASELINE_SL_EXTRA_SLIPPAGE_BPS,
        },
        {
            "id": "lower_cost",
            "label": "Lower Cost (0.02%/side, 1+2 bps slip)",
            "category": "alternative",
            "description": "Lower-friction maker/institutional scenario (separately labeled alternative).",
            "fee_rate_per_side": 0.0002,
            "slippage_bps": 1.0,
            "sl_extra_slippage_bps": 2.0,
        },
        {
            "id": "b5_baseline",
            "label": "Authoritative B5 Baseline (0.06%/side, 2+5 bps)",
            "category": "authoritative_baseline",
            "description": "Authoritative Module B5 Coinbase spot taker + slippage baseline.",
            "fee_rate_per_side": B5_BASELINE_FEE_RATE,
            "slippage_bps": B5_BASELINE_SLIPPAGE_BPS,
            "sl_extra_slippage_bps": B5_BASELINE_SL_EXTRA_SLIPPAGE_BPS,
        },
        {
            "id": "higher_cost",
            "label": "Higher Cost Stress (0.10%/side, 5+10 bps)",
            "category": "stress",
            "description": "Elevated retail/high-volatility execution cost stress scenario.",
            "fee_rate_per_side": 0.0010,
            "slippage_bps": 5.0,
            "sl_extra_slippage_bps": 10.0,
        },
    ]

    if len(df) == 0:
        return {
            "exit_profile": exit_profile,
            "scenarios": [],
            "cost_drag_attribution": None,
        }

    ts_sec, times_utc = _extract_utc_epoch_seconds(df)
    opens = df["open"].to_numpy(dtype=np.float64)
    highs = df["high"].to_numpy(dtype=np.float64)
    lows = df["low"].to_numpy(dtype=np.float64)
    closes = df["close"].to_numpy(dtype=np.float64)
    missing_before = np.zeros(len(df), dtype=np.int64)
    if len(df) > 1:
        diffs = np.diff(ts_sec)
        gmask = diffs > sig_cfg.entry_seconds
        missing_before[1:][gmask] = (diffs[gmask] // sig_cfg.entry_seconds) - 1

    buy_setups = [s for s in replay.setups if s.direction == "BUY"]
    sell_setups = [s for s in replay.setups if s.direction == "SELL"]

    results: List[Dict[str, Any]] = []
    by_id: Dict[str, Dict[str, Any]] = {}

    def _pack(m: ExecutionBucketMetrics) -> Dict[str, Any]:
        return {
            "trades_executed": m.trades_executed,
            "win_rate_pct": m.win_rate_pct,
            "final_equity": m.final_equity,
            "net_pnl_usd": m.net_pnl_usd,
            "net_return_pct": m.net_return_pct,
            "gross_pnl_usd": m.gross_pnl_usd,
            "total_fees_usd": m.total_fees_usd,
            "total_slippage_usd": m.total_slippage_usd,
            "profit_factor": m.profit_factor,
            "max_drawdown_pct": m.max_drawdown_pct,
            "average_r_multiple": m.average_r_multiple,
        }

    for spec in scenarios_spec:
        cfg = ExecutionConfig(
            exit_profile=exit_profile,
            fee_rate_per_side=spec["fee_rate_per_side"],
            slippage_bps=spec["slippage_bps"],
            sl_extra_slippage_bps=spec["sl_extra_slippage_bps"],
        )
        cfg.validate()
        _, m_buy, _ = _simulate_account_stream(
            buy_setups,
            scope="BUY",
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times_utc=times_utc,
            missing_before=missing_before,
            exec_cfg=cfg,
        )
        _, m_sell, _ = _simulate_account_stream(
            sell_setups,
            scope="SELL",
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times_utc=times_utc,
            missing_before=missing_before,
            exec_cfg=cfg,
        )
        _, m_all, _ = _simulate_account_stream(
            replay.setups,
            scope="COMBINED",
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times_utc=times_utc,
            missing_before=missing_before,
            exec_cfg=cfg,
        )
        row = {
            **spec,
            "buy": _pack(m_buy),
            "sell": _pack(m_sell),
            "combined": _pack(m_all),
        }
        results.append(row)
        by_id[spec["id"]] = row

    zero_c = by_id["zero_cost"]["combined"]
    fees_only_c = by_id["fees_only_b5"]["combined"]
    slip_only_c = by_id["slippage_only_b5"]["combined"]
    b5_c = by_id["b5_baseline"]["combined"]

    attribution = {
        "zero_cost_return_pct": zero_c["net_return_pct"],
        "fees_only_return_pct": fees_only_c["net_return_pct"],
        "slippage_only_return_pct": slip_only_c["net_return_pct"],
        "b5_baseline_return_pct": b5_c["net_return_pct"],
        "standalone_fee_return_drag_pp": round(fees_only_c["net_return_pct"] - zero_c["net_return_pct"], 2),
        "standalone_slippage_return_drag_pp": round(slip_only_c["net_return_pct"] - zero_c["net_return_pct"], 2),
        "combined_total_cost_drag_pp": round(b5_c["net_return_pct"] - zero_c["net_return_pct"], 2),
        "b5_total_fees_usd": b5_c["total_fees_usd"],
        "b5_total_slippage_usd": b5_c["total_slippage_usd"],
        "b5_fee_share_of_costs_pct": (
            round((b5_c["total_fees_usd"] / (b5_c["total_fees_usd"] + b5_c["total_slippage_usd"])) * 100.0, 2)
            if (b5_c["total_fees_usd"] + b5_c["total_slippage_usd"]) > 0
            else 0.0
        ),
        "b5_slippage_share_of_costs_pct": (
            round((b5_c["total_slippage_usd"] / (b5_c["total_fees_usd"] + b5_c["total_slippage_usd"])) * 100.0, 2)
            if (b5_c["total_fees_usd"] + b5_c["total_slippage_usd"]) > 0
            else 0.0
        ),
    }

    return {
        "exit_profile": exit_profile,
        "scenarios": results,
        "cost_drag_attribution": attribution,
    }


def classify_causal_market_regimes(
    df: pd.DataFrame,
    *,
    signal_config: Optional[SmartTrendConfig] = None,
) -> Tuple[List[str], List[str], np.ndarray]:
    """Classify every 15m bar into strictly causal Trend and Volatility regimes.

    ZERO LOOKAHEAD GUARANTEE:
    - Trend regime uses strictly closed [1] 4H EMA50/200, closed [1] 1H EMA21/50,
      and trailing 42-bar (7-day) closed 4H Kaufman Efficiency Ratio (ER).
      - 'Sideways / Choppy': MTF conflict (4H != 1H), neutral HTF, or 4H ER < 0.20.
      - 'Bullish Trend': 4H Bullish AND 1H Bullish AND 4H ER >= 0.20.
      - 'Bearish Trend': 4H Bearish AND 1H Bearish AND 4H ER >= 0.20.
      - 'Unknown / Warm-Up': insufficient trailing history.
    - Volatility regime compares current bar's ATR(14)/Close (%) against its
      strictly trailing 2,880-bar (30-day) causal rolling median (minimum 96 bars):
      - 'High Volatility': ATR% >= trailing 30d median.
      - 'Low Volatility': ATR% < trailing 30d median.
      - 'Unknown / Warm-Up': insufficient trailing history.
    """
    cfg = signal_config or SmartTrendConfig()
    n = len(df)
    if n == 0:
        return [], [], np.array([], dtype=bool)

    ts_sec, _ = _extract_utc_epoch_seconds(df)
    opens = df["open"].to_numpy(dtype=np.float64)
    highs = df["high"].to_numpy(dtype=np.float64)
    lows = df["low"].to_numpy(dtype=np.float64)
    closes = df["close"].to_numpy(dtype=np.float64)

    eff_itf_sec = max(cfg.entry_seconds, cfg.itf_seconds)
    eff_htf_sec = max(cfg.entry_seconds, cfg.htf_seconds)

    # Causal closed 4H series + trailing Efficiency Ratio
    htf_df = resample_real_htf_bars(ts_sec, opens, highs, lows, closes, eff_htf_sec)
    htf_c = htf_df["close"].to_numpy(dtype=np.float64)
    htf_e50 = ema_series(htf_c, cfg.htf_ema_fast_len)
    htf_e200 = ema_series(htf_c, cfg.htf_ema_slow_len)

    m_htf = len(htf_c)
    htf_er = np.full(m_htf, np.nan, dtype=np.float64)
    if m_htf > TREND_ER_HTF_WINDOW:
        abs_diffs = np.abs(np.diff(htf_c))
        csum = np.concatenate([[0.0], np.cumsum(abs_diffs)])
        for j in range(TREND_ER_HTF_WINDOW, m_htf):
            net_move = abs(htf_c[j] - htf_c[j - TREND_ER_HTF_WINDOW])
            path_len = csum[j] - csum[j - TREND_ER_HTF_WINDOW]
            htf_er[j] = (net_move / path_len) if path_len > 1e-12 else 0.0

    htf_aligned = align_confirmed_htf_values(
        ts_sec,
        htf_df["bucket_open"].to_numpy(dtype=np.int64),
        {"close": htf_c, "ema50": htf_e50, "ema200": htf_e200, "er": htf_er},
        eff_htf_sec,
    )

    itf_df = resample_real_htf_bars(ts_sec, opens, highs, lows, closes, eff_itf_sec)
    itf_c = itf_df["close"].to_numpy(dtype=np.float64)
    itf_aligned = align_confirmed_htf_values(
        ts_sec,
        itf_df["bucket_open"].to_numpy(dtype=np.int64),
        {
            "close": itf_c,
            "ema21": ema_series(itf_c, cfg.itf_ema_fast_len),
            "ema50": ema_series(itf_c, cfg.itf_ema_slow_len),
            "rsi": rsi_series(itf_c, cfg.rsi_len),
        },
        eff_itf_sec,
    )

    # Causal ATR% and strictly trailing rolling median (never uses future bars)
    atr_arr = atr_series(highs, lows, closes, cfg.atr_len)
    with np.errstate(divide="ignore", invalid="ignore"):
        atr_pct = np.where((closes > 0.0) & np.isfinite(atr_arr), (atr_arr / closes) * 100.0, np.nan)
    atr_pct_s = pd.Series(atr_pct)
    trailing_med = atr_pct_s.rolling(
        window=VOL_ROLLING_WINDOW_15M,
        min_periods=VOL_MIN_HISTORY_15M,
    ).median().to_numpy(dtype=np.float64)

    hc = htf_aligned["close"]
    hf = htf_aligned["ema50"]
    hs = htf_aligned["ema200"]
    her = htf_aligned["er"]
    ic = itf_aligned["close"]
    ifast = itf_aligned["ema21"]
    islow = itf_aligned["ema50"]
    irsi = itf_aligned["rsi"]

    trend_labels: List[str] = []
    vol_labels: List[str] = []
    ready_mask = np.zeros(n, dtype=bool)

    for i in range(n):
        htf_ready = math.isfinite(hf[i]) and math.isfinite(hs[i]) and math.isfinite(her[i])
        itf_ready = math.isfinite(ifast[i]) and math.isfinite(islow[i])
        if not (htf_ready and itf_ready):
            trend_labels.append("Unknown / Warm-Up")
        else:
            ht = classify_htf_trend(float(hc[i]), float(hf[i]), float(hs[i]), cfg.require_htf_price_filter)
            it = classify_itf_trend(
                float(ic[i]),
                float(ifast[i]),
                float(islow[i]),
                float(irsi[i]),
                cfg.itf_rsi_bull_min,
                cfg.itf_rsi_bear_max,
                cfg.require_itf_strict_filter,
            )
            if ht == 0 or it != ht or float(her[i]) < TREND_SIDEWAYS_ER_THRESHOLD:
                trend_labels.append("Sideways / Choppy")
            elif ht == 1:
                trend_labels.append("Bullish Trend")
            else:
                trend_labels.append("Bearish Trend")

        if math.isfinite(atr_pct[i]) and math.isfinite(trailing_med[i]):
            vol_labels.append("High Volatility" if atr_pct[i] >= trailing_med[i] else "Low Volatility")
        else:
            vol_labels.append("Unknown / Warm-Up")

        ready_mask[i] = htf_ready and itf_ready and math.isfinite(atr_pct[i])

    return trend_labels, vol_labels, ready_mask


def _aggregate_regime_bucket(
    regime_name: str,
    trades: Sequence[ExecutedTrade],
    bars_in_regime: int,
    total_eval_bars: int,
) -> Dict[str, Any]:
    active = _ordered_active_trades(trades)
    n = len(active)
    wins = [t for t in active if t.net_pnl_usd > 1e-9]
    losses = [t for t in active if t.net_pnl_usd < -1e-9]
    gross_pnl = sum(t.gross_pnl_usd for t in active)
    fees = sum(t.fees_usd for t in active)
    slippage = sum(t.slippage_usd for t in active)
    net_pnl = sum(t.net_pnl_usd for t in active)
    sum_w = sum(t.net_pnl_usd for t in wins)
    sum_l = abs(sum(t.net_pnl_usd for t in losses))
    pf = round(sum_w / sum_l, 4) if sum_l > 1e-9 else None
    avg_r = round(sum(t.net_r_multiple for t in active) / n, 4) if n > 0 else 0.0
    gross_avg_r = round(sum(t.gross_r_multiple for t in active) / n, 4) if n > 0 else 0.0

    return {
        "regime": regime_name,
        "bars_count": bars_in_regime,
        "pct_of_evaluated_bars": round((bars_in_regime / total_eval_bars) * 100.0, 2) if total_eval_bars > 0 else 0.0,
        "trade_count": n,
        "buy_trades": sum(1 for t in active if t.direction == "BUY"),
        "sell_trades": sum(1 for t in active if t.direction == "SELL"),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate_pct": round((len(wins) / n) * 100.0, 2) if n > 0 else 0.0,
        "gross_pnl_usd": round(gross_pnl, 2),
        "total_costs_usd": round(fees + slippage, 2),
        "net_pnl_usd": round(net_pnl, 2),
        "profit_factor": pf,
        "average_r_multiple": avg_r,
        "gross_average_r_multiple": gross_avg_r,
    }


def compute_market_regime_analysis(
    df: pd.DataFrame,
    *,
    combined_trades: Sequence[ExecutedTrade],
    signal_config: Optional[SmartTrendConfig] = None,
) -> Dict[str, Any]:
    """Break down historical market time and combined B5 trade performance by causal regimes."""
    trend_labels, vol_labels, ready_mask = classify_causal_market_regimes(df, signal_config=signal_config)
    eval_indices = [i for i, ok in enumerate(ready_mask) if ok]
    total_eval = len(eval_indices)

    trend_order = ["Bullish Trend", "Bearish Trend", "Sideways / Choppy"]
    vol_order = ["High Volatility", "Low Volatility"]

    trend_buckets = []
    for name in trend_order:
        bars_cnt = sum(1 for i in eval_indices if trend_labels[i] == name)
        t_list = [t for t in combined_trades if 0 <= t.signal_bar_index < len(trend_labels) and trend_labels[t.signal_bar_index] == name]
        trend_buckets.append(_aggregate_regime_bucket(name, t_list, bars_cnt, total_eval))

    vol_buckets = []
    for name in vol_order:
        bars_cnt = sum(1 for i in eval_indices if vol_labels[i] == name)
        t_list = [t for t in combined_trades if 0 <= t.signal_bar_index < len(vol_labels) and vol_labels[t.signal_bar_index] == name]
        vol_buckets.append(_aggregate_regime_bucket(name, t_list, bars_cnt, total_eval))

    # Cross-tab (Trend x Volatility) for deeper diagnostic insight
    cross_buckets = []
    for tr in trend_order:
        for vl in vol_order:
            bars_cnt = sum(1 for i in eval_indices if trend_labels[i] == tr and vol_labels[i] == vl)
            t_list = [
                t
                for t in combined_trades
                if 0 <= t.signal_bar_index < len(trend_labels)
                and trend_labels[t.signal_bar_index] == tr
                and vol_labels[t.signal_bar_index] == vl
            ]
            cross_buckets.append(_aggregate_regime_bucket(f"{tr} + {vl}", t_list, bars_cnt, total_eval))

    return {
        "methodology": {
            "causal_guarantee": "Every regime label at bar i uses strictly closed candles up to bar i (zero lookahead bias).",
            "trend_classification": (
                f"Closed [1] 4H EMA 50/200 & 1H EMA 21/50 alignment combined with trailing {TREND_ER_HTF_WINDOW}-bar (7-day) "
                f"closed 4H Kaufman Efficiency Ratio (ER). Sideways / Choppy = MTF disagreement OR 4H ER < {TREND_SIDEWAYS_ER_THRESHOLD:.2f}; "
                f"Bullish Trend = 4H & 1H Bullish with 4H ER >= {TREND_SIDEWAYS_ER_THRESHOLD:.2f}; "
                f"Bearish Trend = 4H & 1H Bearish with 4H ER >= {TREND_SIDEWAYS_ER_THRESHOLD:.2f}."
            ),
            "volatility_classification": (
                f"Current 15m ATR(14)/Close (%) compared against its strictly trailing {VOL_ROLLING_WINDOW_15M}-bar "
                f"(30-day) causal rolling median (minimum {VOL_MIN_HISTORY_15M} bars history). "
                "High Volatility = ATR% >= trailing 30d median; Low Volatility = ATR% < trailing 30d median."
            ),
            "accounting_note": (
                "Regime net P&L figures are attribution slices from the authoritative Combined B5 trade stream "
                "(not standalone compounded accounts)."
            ),
        },
        "evaluated_bars": total_eval,
        "trend_regimes": trend_buckets,
        "volatility_regimes": vol_buckets,
        "cross_regimes": cross_buckets,
    }


def compute_trade_concentration_analysis(
    trades: Sequence[ExecutedTrade],
    *,
    initial_capital: float = 10_000.0,
    top_n: int = 5,
) -> Dict[str, Any]:
    """Analyze trade concentration, top winners/losers, and DIAGNOSTIC ONLY outlier removal."""
    active = _ordered_active_trades(trades)
    n = len(active)

    def _serialize_trade(t: ExecutedTrade) -> Dict[str, Any]:
        return {
            "setup_id": t.setup_id,
            "direction": t.direction,
            "signal_time_utc": t.signal_time_utc,
            "entry_time_utc": t.entry_time_utc,
            "exit_time_utc": t.exit_time_utc,
            "entry_fill_price": t.entry_fill_price,
            "net_pnl_usd": round(t.net_pnl_usd, 2),
            "gross_pnl_usd": round(t.gross_pnl_usd, 2),
            "fees_usd": round(t.fees_usd, 2),
            "slippage_usd": round(t.slippage_usd, 2),
            "net_r_multiple": t.net_r_multiple,
            "exit_reason": t.exit_reason,
        }

    wins = sorted((t for t in active if t.net_pnl_usd > 1e-9), key=lambda t: t.net_pnl_usd, reverse=True)
    losses = sorted((t for t in active if t.net_pnl_usd < -1e-9), key=lambda t: t.net_pnl_usd)

    total_win_pnl = sum(t.net_pnl_usd for t in wins)
    total_loss_abs = abs(sum(t.net_pnl_usd for t in losses))

    top_5_win_sum = sum(t.net_pnl_usd for t in wins[:5])
    top_10_win_sum = sum(t.net_pnl_usd for t in wins[:10])
    top_5_loss_abs = abs(sum(t.net_pnl_usd for t in losses[:5]))
    top_10_loss_abs = abs(sum(t.net_pnl_usd for t in losses[:10]))

    top_5_win_share = round((top_5_win_sum / total_win_pnl) * 100.0, 2) if total_win_pnl > 1e-9 else 0.0
    top_10_win_share = round((top_10_win_sum / total_win_pnl) * 100.0, 2) if total_win_pnl > 1e-9 else 0.0
    top_5_loss_share = round((top_5_loss_abs / total_loss_abs) * 100.0, 2) if total_loss_abs > 1e-9 else 0.0
    top_10_loss_share = round((top_10_loss_abs / total_loss_abs) * 100.0, 2) if total_loss_abs > 1e-9 else 0.0

    def _subset_summary(subset: Sequence[ExecutedTrade], label: str) -> Dict[str, Any]:
        s_net = sum(t.net_pnl_usd for t in subset)
        s_w = sum(t.net_pnl_usd for t in subset if t.net_pnl_usd > 1e-9)
        s_l = abs(sum(t.net_pnl_usd for t in subset if t.net_pnl_usd < -1e-9))
        s_pf = round(s_w / s_l, 4) if s_l > 1e-9 else None
        s_avg_r = round(sum(t.net_r_multiple for t in subset) / len(subset), 4) if subset else 0.0
        return {
            "scenario": label,
            "diagnostic_only": True,
            "trades_remaining": len(subset),
            "net_pnl_usd": round(s_net, 2),
            "implied_return_pct": round((s_net / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0,
            "profit_factor": s_pf,
            "average_r_multiple": s_avg_r,
        }

    top_win_ids = {t.setup_id for t in wins[:top_n]}
    top_loss_ids = {t.setup_id for t in losses[:top_n]}

    actual_net = sum(t.net_pnl_usd for t in active)
    no_top_wins = _subset_summary([t for t in active if t.setup_id not in top_win_ids], f"Excluding Top {top_n} Winners (DIAGNOSTIC ONLY)")
    no_worst_losses = _subset_summary([t for t in active if t.setup_id not in top_loss_ids], f"Excluding Worst {top_n} Losers (DIAGNOSTIC ONLY)")
    trimmed = _subset_summary(
        [t for t in active if t.setup_id not in top_win_ids and t.setup_id not in top_loss_ids],
        f"Excluding Top {top_n} Winners & Worst {top_n} Losers (DIAGNOSTIC ONLY)",
    )

    # Check if removing outliers flips profitability sign
    sign_actual = actual_net > 0
    conclusion_changed = (
        (no_top_wins["net_pnl_usd"] > 0) != sign_actual
        or (no_worst_losses["net_pnl_usd"] > 0) != sign_actual
        or (trimmed["net_pnl_usd"] > 0) != sign_actual
    )

    dominated_by_few = (top_5_win_share >= 40.0) or (top_5_loss_share >= 40.0)
    if n == 0:
        assessment = "No executed trades available for concentration analysis."
    elif not conclusion_changed and not dominated_by_few:
        assessment = (
            f"Losses are broadly distributed rather than caused by isolated outliers: top {top_n} losers "
            f"account for {top_5_loss_share:.2f}% of gross losses and removing them still leaves net P&L at "
            f"${no_worst_losses['net_pnl_usd']:,.2f} (PF {no_worst_losses['profit_factor']})."
        )
    else:
        assessment = (
            f"Noticeable concentration detected: top {top_n} winners represent {top_5_win_share:.2f}% of gross wins "
            f"and worst {top_n} losers represent {top_5_loss_share:.2f}% of gross losses."
        )

    return {
        "diagnostic_disclaimer": (
            "Outlier-excluded scenarios are strictly DIAGNOSTIC ONLY to test concentration sensitivity. "
            "They are NEVER actual strategy performance."
        ),
        "total_trades": n,
        "top_winning_trades": [_serialize_trade(t) for t in wins[:top_n]],
        "largest_losing_trades": [_serialize_trade(t) for t in losses[:top_n]],
        "concentration_metrics": {
            "total_gross_winning_trade_pnl_usd": round(total_win_pnl, 2),
            "total_gross_losing_trade_pnl_usd": round(-total_loss_abs, 2),
            "top_5_wins_pct_of_winning_pnl": top_5_win_share,
            "top_10_wins_pct_of_winning_pnl": top_10_win_share,
            "top_5_losses_pct_of_losing_pnl": top_5_loss_share,
            "top_10_losses_pct_of_losing_pnl": top_10_loss_share,
            "dominated_by_few_trades": dominated_by_few,
            "removing_outliers_changes_conclusion": conclusion_changed,
            "assessment": assessment,
        },
        "outlier_excluded_diagnostics": [
            {
                "scenario": "Actual Authoritative B5 Baseline (All Trades)",
                "diagnostic_only": False,
                "trades_remaining": n,
                "net_pnl_usd": round(actual_net, 2),
                "implied_return_pct": round((actual_net / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0,
                "profit_factor": round(total_win_pnl / total_loss_abs, 4) if total_loss_abs > 1e-9 else None,
                "average_r_multiple": round(sum(t.net_r_multiple for t in active) / n, 4) if n > 0 else 0.0,
            },
            no_top_wins,
            no_worst_losses,
            trimmed,
        ],
    }


def compute_chronological_stability(
    df: pd.DataFrame,
    *,
    replay: SignalReplayResult,
    exit_profile: str = "scaled_33_33_34",
    signal_config: Optional[SmartTrendConfig] = None,
) -> Dict[str, Any]:
    """Chronological stability evaluation for fixed-rule SmartTrend v1.2.

    Because SmartTrend v1.2 has ZERO trainable parameters, this explicitly performs
    chronological out-of-sample stability analysis (not pseudo-ML training):
    1. Strictly chronological 60% Earlier Reference vs. 40% Later Holdout split,
       each simulated independently from fresh $10,000 capital.
    2. Strictly chronological non-overlapping quarterly windows, each simulated
       independently from fresh $10,000 capital.
    Zero shuffling, zero parameter fitting, zero future data leakage.
    """
    sig_cfg = signal_config or SmartTrendConfig()
    exec_cfg = ExecutionConfig(exit_profile=exit_profile)
    exec_cfg.validate()

    if len(df) == 0 or replay.evaluated_bars == 0 or not replay.first_ready_time_utc:
        return {
            "evaluation_type": "CHRONOLOGICAL_STABILITY_FIXED_RULES",
            "has_trainable_parameters": False,
            "methodology_note": (
                "SmartTrend v1.2 uses fixed deterministic rules with zero trainable parameters. "
                "Insufficient evaluated bars to perform chronological window stability."
            ),
            "chronological_split": None,
            "quarterly_windows": [],
            "stability_summary": None,
        }

    ts_sec, times_utc = _extract_utc_epoch_seconds(df)
    opens = df["open"].to_numpy(dtype=np.float64)
    highs = df["high"].to_numpy(dtype=np.float64)
    lows = df["low"].to_numpy(dtype=np.float64)
    closes = df["close"].to_numpy(dtype=np.float64)
    missing_before = np.zeros(len(df), dtype=np.int64)
    if len(df) > 1:
        diffs = np.diff(ts_sec)
        gmask = diffs > sig_cfg.entry_seconds
        missing_before[1:][gmask] = (diffs[gmask] // sig_cfg.entry_seconds) - 1

    # Helper: run an independent fresh-$10,000 B5 simulation over setups whose signal falls in [start_s, end_s]
    def _eval_window(label: str, role: str, start_sec: int, end_sec: int) -> Dict[str, Any]:
        window_setups = [
            s for s in replay.setups if start_sec <= int(ts_sec[s.signal_bar_index]) <= end_sec
        ]
        buy_s = [s for s in window_setups if s.direction == "BUY"]
        sell_s = [s for s in window_setups if s.direction == "SELL"]

        _, m_all, _ = _simulate_account_stream(
            window_setups,
            scope="COMBINED",
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times_utc=times_utc,
            missing_before=missing_before,
            exec_cfg=exec_cfg,
        )
        _, m_buy, _ = _simulate_account_stream(
            buy_s,
            scope="BUY",
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times_utc=times_utc,
            missing_before=missing_before,
            exec_cfg=exec_cfg,
        )
        _, m_sell, _ = _simulate_account_stream(
            sell_s,
            scope="SELL",
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times_utc=times_utc,
            missing_before=missing_before,
            exec_cfg=exec_cfg,
        )
        return {
            "window": label,
            "role": role,
            "start_utc": pd.Timestamp(start_sec, unit="s", tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end_utc": pd.Timestamp(end_sec, unit="s", tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "trades_executed": m_all.trades_executed,
            "buy_trades": m_buy.trades_executed,
            "sell_trades": m_sell.trades_executed,
            "win_rate_pct": m_all.win_rate_pct,
            "final_equity": m_all.final_equity,
            "net_return_pct": m_all.net_return_pct,
            "gross_pnl_usd": m_all.gross_pnl_usd,
            "total_costs_usd": round(m_all.total_fees_usd + m_all.total_slippage_usd, 2),
            "profit_factor": m_all.profit_factor,
            "max_drawdown_pct": m_all.max_drawdown_pct,
            "average_r_multiple": m_all.average_r_multiple,
            "buy_net_return_pct": m_buy.net_return_pct,
            "sell_net_return_pct": m_sell.net_return_pct,
        }

    # 1. Chronological 60% / 40% split over evaluated post-warmup bars
    first_ready_idx = replay.warmup_bars
    last_idx = len(df) - 1
    split_idx = first_ready_idx + int((last_idx - first_ready_idx) * 0.60)
    split_idx = max(first_ready_idx, min(last_idx - 1, split_idx))

    in_sample = _eval_window(
        "Earlier Reference Period (First 60%)",
        "in_sample_reference",
        int(ts_sec[first_ready_idx]),
        int(ts_sec[split_idx]),
    )
    out_of_sample = _eval_window(
        "Later Holdout Period (Final 40%)",
        "out_of_sample_holdout",
        int(ts_sec[split_idx + 1]),
        int(ts_sec[last_idx]),
    )

    # 2. Chronological calendar quarterly windows
    start_ts = pd.Timestamp(replay.first_ready_time_utc)
    end_ts = pd.Timestamp(times_utc[-1])
    q_windows: List[Dict[str, Any]] = []
    cur_y = start_ts.year
    cur_q = (start_ts.month - 1) // 3 + 1
    end_y = end_ts.year
    end_q = (end_ts.month - 1) // 3 + 1

    while (cur_y, cur_q) <= (end_y, end_q):
        q_start_month = (cur_q - 1) * 3 + 1
        q_start = pd.Timestamp(year=cur_y, month=q_start_month, day=1, tz="UTC")
        next_y, next_m = (cur_y + 1, 1) if q_start_month + 3 > 12 else (cur_y, q_start_month + 3)
        q_end = pd.Timestamp(year=next_y, month=next_m, day=1, tz="UTC") - pd.Timedelta(seconds=1)
        eff_s = max(int(q_start.timestamp()), int(ts_sec[first_ready_idx]))
        eff_e = min(int(q_end.timestamp()), int(ts_sec[last_idx]))
        if eff_s <= eff_e:
            q_windows.append(_eval_window(f"{cur_y}-Q{cur_q}", "chronological_quarter", eff_s, eff_e))
        if cur_q == 4:
            cur_y += 1
            cur_q = 1
        else:
            cur_q += 1

    active_qs = [q for q in q_windows if q["trades_executed"] > 0]
    profitable_qs = sum(1 for q in active_qs if q["net_return_pct"] > 0.0)
    unprofitable_qs = sum(1 for q in active_qs if q["net_return_pct"] < 0.0)
    avg_q_return = round(sum(q["net_return_pct"] for q in active_qs) / len(active_qs), 2) if active_qs else 0.0
    std_q_return = (
        round(float(np.std([q["net_return_pct"] for q in active_qs], ddof=0)), 2) if active_qs else 0.0
    )

    return {
        "evaluation_type": "CHRONOLOGICAL_STABILITY_FIXED_RULES",
        "has_trainable_parameters": False,
        "methodology_note": (
            "TradeMind SmartTrend v1.2 has zero trainable parameters; therefore this is a strictly chronological "
            "out-of-sample stability analysis rather than ML parameter optimization. Each chronological period "
            "starts independently at $10,000 with identical fixed rules, zero shuffling, and zero future leakage."
        ),
        "chronological_split": {
            "split_ratio": "60% Earlier Reference / 40% Later Holdout",
            "in_sample_reference": in_sample,
            "out_of_sample_holdout": out_of_sample,
        },
        "quarterly_windows": q_windows,
        "stability_summary": {
            "total_quarters": len(q_windows),
            "active_quarters": len(active_qs),
            "profitable_quarters": profitable_qs,
            "unprofitable_quarters": unprofitable_qs,
            "mean_quarterly_return_pct": avg_q_return,
            "std_quarterly_return_pct": std_q_return,
            "consistent_across_time": (in_sample["net_return_pct"] < 0 and out_of_sample["net_return_pct"] < 0),
        },
    }


@dataclass
class FullDiagnosticsBundle:
    """Complete Module B7 diagnostic computation bundle cached per dataset & exit profile."""

    exit_profile: str
    source_provenance: Dict[str, Any]
    overview: Dict[str, Any]
    monthly: Dict[str, Any]
    cost_sensitivity: Dict[str, Any]
    market_regimes: Dict[str, Any]
    trade_concentration: Dict[str, Any]
    stability: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def run_full_diagnostics(
    df: pd.DataFrame,
    *,
    exit_profile: str = "scaled_33_33_34",
    dataset_path: str = "in-memory",
    signal_config: Optional[SmartTrendConfig] = None,
) -> FullDiagnosticsBundle:
    """Run all 6 Module B7 diagnostic suites using unmodified B5 execution accounting."""
    if exit_profile not in EXIT_PROFILE_WEIGHTS:
        raise ValueError(f"Unsupported exit_profile: {exit_profile}")

    sig_cfg = signal_config or SmartTrendConfig()
    exec_cfg = ExecutionConfig(exit_profile=exit_profile)
    exec_cfg.validate()

    # Reuse authoritative B5 backtest engine verbatim
    report: BacktestReport = run_backtest(
        df,
        signal_config=sig_cfg,
        execution_config=exec_cfg,
        dataset_path=dataset_path,
    )
    replay: SignalReplayResult = replay_smarttrend_signals(df, config=sig_cfg)

    provenance = {
        "source_label": report.source_label,
        "is_exact_tradingview_crypto_btcusd": False,
        "dataset_path": dataset_path,
        "exit_profile": exit_profile,
        "total_bars": report.total_bars,
        "warmup_bars": report.warmup_bars,
        "evaluated_bars": report.evaluated_bars,
        "first_ready_time_utc": report.first_ready_time_utc,
        "last_bar_time_utc": report.last_bar_time_utc,
        "gap_events_in_dataset": report.gap_events_in_dataset,
        "total_missing_candles_in_dataset": report.total_missing_candles_in_dataset,
        "tradingview_parity_status": "UNVERIFIED",
        "authoritative_accounting": "Module B5 Independent Accounts ($10,000 each, strict 1x fee-reserved spot cap)",
        "limitations": [
            "Historical candles are Coinbase spot BTC-USD (COINBASE:BTC-USD), not TradingView composite CRYPTO:BTCUSD.",
            "Manual TradingView signal parity verification remains UNVERIFIED.",
            "SELL short trades do not model margin borrow fees, perpetual funding rates, or forced liquidation thresholds.",
            "4 historical setups (0.72%) had same-candle SL + target ambiguity and are settled conservatively as SL.",
            "1 setup (SELL #553) remains open at dataset end under scaled_33_33_34 and t2_full (excluded from closed realized P&L).",
            "This is a research and diagnostic tool, not a live trading system and makes no profitability claim.",
        ],
    }

    buy_diag = _build_account_diagnostics(
        report.execution_metrics_buy,
        report.buy_only_trades,
        start_time_utc=report.first_ready_time_utc,
        end_time_utc=report.last_bar_time_utc,
    )
    sell_diag = _build_account_diagnostics(
        report.execution_metrics_sell,
        report.sell_only_trades,
        start_time_utc=report.first_ready_time_utc,
        end_time_utc=report.last_bar_time_utc,
    )
    combined_diag = _build_account_diagnostics(
        report.execution_metrics_combined,
        report.trades,
        start_time_utc=report.first_ready_time_utc,
        end_time_utc=report.last_bar_time_utc,
    )

    overview = {
        "source_provenance": provenance,
        "execution_assumptions": report.execution_config,
        "layer1_signals": {
            "buy": report.signal_metrics_buy.to_dict(),
            "sell": report.signal_metrics_sell.to_dict(),
            "combined": report.signal_metrics_combined.to_dict(),
        },
        "accounts": {
            "buy": buy_diag,
            "sell": sell_diag,
            "combined": combined_diag,
        },
    }

    monthly = {
        "source_provenance": provenance,
        "combined": {
            "monthly": combined_diag["monthly_returns"],
            "yearly": combined_diag["yearly_returns"],
            "summary": combined_diag["calendar_summary"],
        },
        "buy": {
            "monthly": buy_diag["monthly_returns"],
            "yearly": buy_diag["yearly_returns"],
            "summary": buy_diag["calendar_summary"],
        },
        "sell": {
            "monthly": sell_diag["monthly_returns"],
            "yearly": sell_diag["yearly_returns"],
            "summary": sell_diag["calendar_summary"],
        },
    }

    cost_sensitivity = {
        "source_provenance": provenance,
        **compute_cost_sensitivity_analysis(
            df,
            replay=replay,
            exit_profile=exit_profile,
            signal_config=sig_cfg,
        ),
    }

    market_regimes = {
        "source_provenance": provenance,
        **compute_market_regime_analysis(
            df,
            combined_trades=report.trades,
            signal_config=sig_cfg,
        ),
    }

    trade_concentration = {
        "source_provenance": provenance,
        "combined": compute_trade_concentration_analysis(
            report.trades,
            initial_capital=exec_cfg.initial_capital,
        ),
        "buy": compute_trade_concentration_analysis(
            report.buy_only_trades,
            initial_capital=exec_cfg.initial_capital,
        ),
        "sell": compute_trade_concentration_analysis(
            report.sell_only_trades,
            initial_capital=exec_cfg.initial_capital,
        ),
    }

    stability = {
        "source_provenance": provenance,
        **compute_chronological_stability(
            df,
            replay=replay,
            exit_profile=exit_profile,
            signal_config=sig_cfg,
        ),
    }

    return FullDiagnosticsBundle(
        exit_profile=exit_profile,
        source_provenance=provenance,
        overview=overview,
        monthly=monthly,
        cost_sensitivity=cost_sensitivity,
        market_regimes=market_regimes,
        trade_concentration=trade_concentration,
        stability=stability,
    )
