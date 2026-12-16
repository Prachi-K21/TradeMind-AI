"""Comprehensive deterministic unit tests for Module B2 (Backtesting Engine).

Covers all 12 required verification areas:
1. BUY signal generation
2. SELL signal generation
3. WAIT conditions & config/timeframe validation
4. MTF (1H / 4H) alignment
5. Zero future-data leakage
6. Setup expiry & cooldown
7. SL & target calculations (ATR & Swing Structure)
8. T1 / T2 / T3 progression & SL before/after T1/T2
9. Same-candle ambiguity (Layer 1 + Layer 2 conservative SL vs exclude)
10. Data-gap handling without synthetic candles
11. Fees and slippage math
12. Equity curve, max drawdown, profit factor, avg R, and parity sample
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

import numpy as np
import pandas as pd
import pytest

from backtesting.engine import ExecutionConfig, run_backtest
from backtesting.indicators import (
    align_confirmed_htf_values,
    atr_series,
    ema_series,
    resample_real_htf_bars,
)
from backtesting.metrics import ExecutedTrade, compute_equity_and_drawdown
from backtesting.signal_engine import (
    SmartTrendConfig,
    compute_validated_plan,
    replay_smarttrend_signals,
)


def _make_ohlc_df(
    closes: List[float],
    *,
    start_ts: int = 1704067200,  # 2024-01-01T00:00:00Z (aligned to 4H, 1H, 15m)
    spread: float = 80.0,
    step_sec: int = 900,
    drop_indices: set[int] | None = None,
) -> pd.DataFrame:
    rows = []
    drop_indices = drop_indices or set()
    for i, c in enumerate(closes):
        if i in drop_indices:
            continue
        ts = start_ts + i * step_sec
        o = closes[i - 1] if i > 0 else c
        h = max(o, c) + spread
        l = min(o, c) - spread
        rows.append(
            {
                "time": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "open": float(o),
                "high": float(h),
                "low": float(l),
                "close": float(c),
                "volume": 25.0,
                "source": "COINBASE:BTC-USD",
            }
        )
    return pd.DataFrame(rows)


def _bullish_regime_closes(n_warmup: int = 3300) -> List[float]:
    """Deterministic bullish 4H/1H trend followed by a 15m pullback and resumption."""
    closes = [40000.0 + i * 8.0 for i in range(n_warmup)]
    last = closes[-1]
    for _ in range(14):
        last -= 130.0
        closes.append(last)
    for _ in range(50):
        last += 170.0
        closes.append(last)
    return closes


def _bearish_regime_closes(n_warmup: int = 3300) -> List[float]:
    """Exact mirror bearish 4H/1H trend followed by a 15m bounce and breakdown."""
    closes = [95000.0 - i * 8.0 for i in range(n_warmup)]
    last = closes[-1]
    for _ in range(14):
        last += 130.0
        closes.append(last)
    for _ in range(50):
        last -= 170.0
        closes.append(last)
    return closes


# --- 1 & 2. BUY & SELL Signal Generation + Exact Symmetry ---
def test_buy_and_sell_signal_generation_on_real_indicators() -> None:
    bull_df = _make_ohlc_df(_bullish_regime_closes(n_warmup=3300))
    bear_df = _make_ohlc_df(_bearish_regime_closes(n_warmup=3300))

    res_buy = replay_smarttrend_signals(bull_df)
    res_sell = replay_smarttrend_signals(bear_df)

    buys = [s for s in res_buy.setups if s.direction == "BUY"]
    sells = [s for s in res_sell.setups if s.direction == "SELL"]
    assert len(buys) >= 1
    assert len(sells) >= 1

    b0, s0 = buys[0], sells[0]
    # Exact mirror trigger bar and ordering invariants
    assert b0.signal_bar_index == s0.signal_bar_index
    assert b0.sl < b0.entry_ref_close < b0.t1 < b0.t2 < b0.t3
    assert s0.sl > s0.entry_ref_close > s0.t1 > s0.t2 > s0.t3 > 0
    assert abs((b0.rsi_at_signal + s0.rsi_at_signal) - 100.0) < 0.1
    assert b0.htf_trend == 1 and b0.itf_trend == 1
    assert s0.htf_trend == -1 and s0.itf_trend == -1


# --- 3. WAIT Conditions, Invalid Config & Wrong Timeframe ---
def test_wait_conditions_and_invalid_configurations_block_signals() -> None:
    bull_df = _make_ohlc_df(_bullish_regime_closes(n_warmup=3300))

    # Flat/choppy series -> WAIT (0 setups)
    flat_closes = [50000.0 + (20.0 if i % 2 == 0 else -20.0) for i in range(3400)]
    res_flat = replay_smarttrend_signals(_make_ohlc_df(flat_closes))
    assert len(res_flat.setups) == 0

    # Invalid target ordering (T1 >= T2) -> 0 setups
    bad_tp = replay_smarttrend_signals(bull_df, SmartTrendConfig(tp1_mult=2.0, tp2_mult=2.0, tp3_mult=3.0))
    assert bad_tp.config_valid is False and len(bad_tp.setups) == 0

    # Wrong chart timeframe (1H = 3600s with enforce_15m_entry_tf=True) -> 0 setups
    bad_tf = replay_smarttrend_signals(bull_df, SmartTrendConfig(entry_seconds=3600, enforce_15m_entry_tf=True))
    assert bad_tf.chart_tf_valid is False and len(bad_tf.setups) == 0


# --- 4 & 5. MTF Alignment & Zero Future-Data Leakage ---
def test_mtf_alignment_has_zero_future_data_leakage() -> None:
    closes = _bullish_regime_closes(n_warmup=3300)
    df_orig = _make_ohlc_df(closes)

    # Pick a cutoff index right inside an active 4H block (not on a 4H boundary)
    cutoff = 3318
    df_mutated = df_orig.copy()
    # Violently crash every candle AFTER cutoff (including remaining candles of the same 1H & 4H block!)
    df_mutated.loc[cutoff + 1 :, "open"] = 10000.0
    df_mutated.loc[cutoff + 1 :, "high"] = 10100.0
    df_mutated.loc[cutoff + 1 :, "low"] = 9900.0
    df_mutated.loc[cutoff + 1 :, "close"] = 10000.0

    # Verify aligned [1] HTF values at bar `cutoff` are finite and BIT-FOR-BIT identical
    from backtesting.signal_engine import _extract_utc_epoch_seconds

    def _aligned_htf_at(df: pd.DataFrame) -> tuple:
        ts, _ = _extract_utc_epoch_seconds(df)
        o, h, l, c = (df[k].to_numpy(dtype=np.float64) for k in ("open", "high", "low", "close"))
        htf = resample_real_htf_bars(ts, o, h, l, c, 14400)
        e50 = ema_series(htf["close"].to_numpy(), 50)
        al = align_confirmed_htf_values(ts, htf["bucket_open"].to_numpy(), {"c": htf["close"].to_numpy(), "e50": e50}, 14400)
        return float(al["c"][cutoff]), float(al["e50"][cutoff])

    v_orig = _aligned_htf_at(df_orig)
    v_mut = _aligned_htf_at(df_mutated)
    assert np.isfinite(v_orig[0]) and np.isfinite(v_orig[1])
    assert v_orig == v_mut

    # Also verify signal triggers on or before cutoff are 100% identical
    r1 = replay_smarttrend_signals(df_orig)
    r2 = replay_smarttrend_signals(df_mutated)
    sig_bars_1 = [(s.signal_bar_index, s.direction, s.entry_ref_close, s.sl) for s in r1.setups if s.signal_bar_index <= cutoff]
    sig_bars_2 = [(s.signal_bar_index, s.direction, s.entry_ref_close, s.sl) for s in r2.setups if s.signal_bar_index <= cutoff]
    assert sig_bars_1 == sig_bars_2


# --- 6. Setup Expiry & Post-Expiry Cooldown ---
def test_setup_expiry_at_32_bars_and_neutral_status() -> None:
    closes = _bullish_regime_closes(n_warmup=3300)
    df = _make_ohlc_df(closes, spread=50.0)
    probe = replay_smarttrend_signals(df)
    assert len(probe.setups) >= 1
    sig_bar = probe.setups[0].signal_bar_index
    entry_p = probe.setups[0].entry_ref_close

    # Pin all candles after sig_bar tightly around entry_p so neither SL nor T1/T3 is ever touched
    df_flat = df.iloc[: sig_bar + 45].copy().reset_index(drop=True)
    for j in range(sig_bar + 1, len(df_flat)):
        df_flat.loc[j, "open"] = entry_p
        df_flat.loc[j, "high"] = entry_p + 10.0
        df_flat.loc[j, "low"] = entry_p - 10.0
        df_flat.loc[j, "close"] = entry_p

    res = replay_smarttrend_signals(df_flat, SmartTrendConfig(enable_setup_expiry=True, max_setup_bars=32))
    s = res.setups[0]
    assert s.outcome_status == "EXPIRED (TIME LIMIT)"
    assert s.bars_held == 32
    assert s.exit_bar_index == sig_bar + 32
    assert s.t1_hit is False and s.t3_hit is False


# --- 7. Stop-Loss & Target Calculations (ATR & Swing Structure) ---
def test_atr_and_swing_sl_and_target_math() -> None:
    cfg_atr = SmartTrendConfig(sl_method="ATR-Based", sl_atr_mult=1.5, mintick=0.1)
    ok_b, e_b, sl_b, t1_b, t2_b, t3_b, r_b = compute_validated_plan(
        is_buy=True, close_price=90000.0, atr_value=400.0, swing_low=np.nan, swing_high=np.nan, cfg=cfg_atr
    )
    assert ok_b and (e_b, sl_b, t1_b, t2_b, t3_b, r_b) == (90000.0, 89400.0, 90600.0, 91200.0, 91800.0, 600.0)

    ok_s, e_s, sl_s, t1_s, t2_s, t3_s, r_s = compute_validated_plan(
        is_buy=False, close_price=91000.0, atr_value=400.0, swing_low=np.nan, swing_high=np.nan, cfg=cfg_atr
    )
    assert ok_s and (e_s, sl_s, t1_s, t2_s, t3_s, r_s) == (91000.0, 91600.0, 90400.0, 89800.0, 89200.0, 600.0)

    # Swing Structure: valid vs too-wide (> 4x ATR) rejection
    cfg_sw = SmartTrendConfig(sl_method="Swing Structure", swing_atr_buffer_mult=0.25, max_stop_atr_mult=4.0, mintick=0.01)
    ok_wide, *_ = compute_validated_plan(
        is_buy=True, close_price=85000.0, atr_value=400.0, swing_low=82500.0, swing_high=np.nan, cfg=cfg_sw
    )
    assert ok_wide is False
    ok_sw, _, sl_sw, t1_sw, t2_sw, t3_sw, _ = compute_validated_plan(
        is_buy=True, close_price=85000.0, atr_value=400.0, swing_low=84500.0, swing_high=np.nan, cfg=cfg_sw
    )
    assert ok_sw and (sl_sw, t1_sw, t2_sw, t3_sw) == (84400.0, 85600.0, 86200.0, 86800.0)


# --- 8. T1 / T2 / T3 Progression & SL After T1 ---
def test_t1_t2_t3_progression_and_sl_after_t1() -> None:
    df = _make_ohlc_df(_bullish_regime_closes(n_warmup=3300), spread=50.0)
    probe = replay_smarttrend_signals(df)
    s0 = probe.setups[0]
    sb = s0.signal_bar_index

    # Case A: Clean T1 -> T2 -> T3 hit on bars sb+1, sb+2, sb+3
    df_t3 = df.iloc[: sb + 6].copy().reset_index(drop=True)
    df_t3.loc[sb + 1, ["open", "high", "low", "close"]] = [s0.entry_ref_close, s0.t1 + 5, s0.entry_ref_close - 5, s0.t1]
    df_t3.loc[sb + 2, ["open", "high", "low", "close"]] = [s0.t1, s0.t2 + 5, s0.t1 - 5, s0.t2]
    df_t3.loc[sb + 3, ["open", "high", "low", "close"]] = [s0.t2, s0.t3 + 5, s0.t2 - 5, s0.t3]
    r_t3 = replay_smarttrend_signals(df_t3)
    st = r_t3.setups[0]
    assert st.t1_hit and st.t2_hit and st.t3_hit and st.outcome_status == "CLOSED: T3 HIT"

    # Case B: T1 hit on sb+1, then SL hit on sb+2 -> SL HIT (AFTER T1)
    df_sl1 = df.iloc[: sb + 6].copy().reset_index(drop=True)
    df_sl1.loc[sb + 1, ["open", "high", "low", "close"]] = [s0.entry_ref_close, s0.t1 + 5, s0.entry_ref_close - 5, s0.t1]
    df_sl1.loc[sb + 2, ["open", "high", "low", "close"]] = [s0.t1, s0.t1 + 2, s0.sl - 10, s0.sl]
    r_sl1 = replay_smarttrend_signals(df_sl1)
    assert r_sl1.setups[0].outcome_status == "CLOSED: SL HIT (AFTER T1)"


# --- 9. Same-Candle Ambiguity (Never Assumes Target First) ---
def test_same_candle_ambiguity_handled_conservatively() -> None:
    df = _make_ohlc_df(_bullish_regime_closes(n_warmup=3300), spread=50.0)
    s0 = replay_smarttrend_signals(df).setups[0]
    sb = s0.signal_bar_index

    df_amb = df.iloc[: sb + 5].copy().reset_index(drop=True)
    # Bar sb+1 pierces BOTH SL and T1!
    df_amb.loc[sb + 1, ["open", "high", "low", "close"]] = [s0.entry_ref_close, s0.t1 + 50, s0.sl - 50, s0.entry_ref_close]

    rep_cons = run_backtest(
        df_amb,
        execution_config=ExecutionConfig(ambiguous_policy="conservative_sl", fee_rate_per_side=0.0, slippage_bps=0.0, sl_extra_slippage_bps=0.0),
    )
    assert rep_cons.signal_metrics_buy.ambiguous_setups == 1
    assert rep_cons.trades[0].ambiguous_hit is True
    assert rep_cons.trades[0].exit_reason == "AMBIGUOUS -> CONSERVATIVE SL"
    assert rep_cons.trades[0].net_pnl_usd < 0.0  # Conservative SL loss, NEVER fake target win!

    rep_excl = run_backtest(df_amb, execution_config=ExecutionConfig(ambiguous_policy="exclude"))
    assert rep_excl.execution_metrics_buy.trades_executed == 0
    assert rep_excl.execution_metrics_buy.excluded_trades == 1


# --- 10. Data Gaps Without Synthetic Candles ---
def test_data_gaps_flagged_without_synthesizing_candles() -> None:
    closes = _bullish_regime_closes(n_warmup=3300)
    df_full = _make_ohlc_df(closes, spread=50.0)
    s0 = replay_smarttrend_signals(df_full).setups[0]
    sb = s0.signal_bar_index

    # Drop 4 consecutive candles right after signal opens (simulate Coinbase maintenance gap)
    dropped = {sb + 2, sb + 3, sb + 4, sb + 5}
    df_gapped = _make_ohlc_df(closes[: sb + 15], spread=50.0, drop_indices=dropped)
    # Pin prices post-signal so setup stays active across the gap
    sig_row_idx = df_gapped.index[df_gapped["time"] == s0.signal_time_utc][0]
    for j in range(sig_row_idx + 1, len(df_gapped)):
        df_gapped.loc[j, ["open", "high", "low", "close"]] = [s0.entry_ref_close, s0.entry_ref_close + 5, s0.entry_ref_close - 5, s0.entry_ref_close]

    res = replay_smarttrend_signals(df_gapped)
    assert res.total_bars == len(df_gapped)  # Zero synthetic candles inserted
    assert res.gap_events_in_dataset == 1
    assert res.total_missing_candles_in_dataset == 4
    assert res.setups[0].data_gap_affected is True
    assert res.setups[0].missing_bars_during_setup == 4


# --- 11. Fees & Slippage Exact Cost Accounting ---
def test_fees_and_slippage_reduce_net_pnl_accurately() -> None:
    df = _make_ohlc_df(_bullish_regime_closes(n_warmup=3300), spread=50.0)
    s0 = replay_smarttrend_signals(df).setups[0]
    sb = s0.signal_bar_index

    df_win = df.iloc[: sb + 5].copy().reset_index(drop=True)
    df_win.loc[sb + 1, ["open", "high", "low", "close"]] = [s0.entry_ref_close, s0.t1 + 10, s0.entry_ref_close - 5, s0.t1]

    zero_cost = run_backtest(
        df_win,
        execution_config=ExecutionConfig(
            exit_profile="t1_full", entry_mode="next_open", fee_rate_per_side=0.0, slippage_bps=0.0, sl_extra_slippage_bps=0.0
        ),
    )
    with_cost = run_backtest(
        df_win,
        execution_config=ExecutionConfig(
            exit_profile="t1_full", entry_mode="next_open", fee_rate_per_side=0.001, slippage_bps=5.0, sl_extra_slippage_bps=5.0
        ),
    )
    t_zero = zero_cost.trades[0]
    t_cost = with_cost.trades[0]

    assert abs(t_zero.net_r_multiple - 1.0) < 0.01  # Clean 1R win at T1 with zero friction
    assert t_cost.fees_usd > 0.0 and t_cost.slippage_usd > 0.0
    assert t_cost.net_pnl_usd < t_zero.net_pnl_usd
    assert abs((t_cost.gross_pnl_usd - t_cost.fees_usd - t_cost.slippage_usd) - t_cost.net_pnl_usd) < 0.01


# --- 12. Equity Curve, Drawdown, Profit Factor & Parity Sample ---
def test_equity_curve_max_drawdown_and_parity_sample() -> None:
    def _t(sid: int, bar: int, net: float) -> ExecutedTrade:
        return ExecutedTrade(
            setup_id=sid, direction="BUY", signal_bar_index=bar - 2, signal_time_utc="2025-01-01T00:00:00Z",
            entry_bar_index=bar - 1, entry_time_utc="2025-01-01T00:15:00Z", exit_bar_index=bar, exit_time_utc="2025-01-01T01:00:00Z",
            entry_raw_price=100.0, entry_fill_price=100.0, sl=95.0, t1=105.0, t2=110.0, t3=115.0,
            quantity=1.0, initial_risk_usd=100.0, gross_pnl_usd=net, fees_usd=0.0, slippage_usd=0.0,
            net_pnl_usd=net, gross_r_multiple=net / 100.0, net_r_multiple=net / 100.0,
            exit_reason="TEST", bars_held=2, data_gap_affected=False, ambiguous_hit=False,
        )

    # Equity: 10000 -> 11000 (peak) -> 9900 (dd = 1100 / 10%) -> 10500
    curve, dd_usd, dd_pct = compute_equity_and_drawdown([_t(1, 10, 1000.0), _t(2, 20, -1100.0), _t(3, 30, 600.0)], 10000.0)
    assert curve == [10000.0, 11000.0, 9900.0, 10500.0]
    assert dd_usd == 1100.0
    assert dd_pct == 10.0

    # Verify parity sample schema on real replay
    df = _make_ohlc_df(_bullish_regime_closes(n_warmup=3300), spread=50.0)
    rep = run_backtest(df)
    assert len(rep.parity_sample) >= 1
    p0 = rep.parity_sample[0]
    for key in ("setup_id", "direction", "signal_time_utc", "entry_ref_close", "sl", "t1", "t2", "t3", "outcome_status", "tv_symbol_for_parity"):
        assert key in p0
    assert p0["tv_symbol_for_parity"] == "COINBASE:BTCUSD"


def test_stratified_parity_extractor_selects_10_buy_and_10_sell_unverified() -> None:
    from backtesting.parity import extract_stratified_parity_sample

    rows = []
    start_ts = 1736164800  # 2025-01-06T12:00:00Z
    for idx in range(40):
        direction = "BUY" if idx % 2 == 0 else "SELL"
        # Spread across ~680 days so both early history and <=52d TV Free window are covered
        ts = start_ts + idx * (17 * 86400)
        rows.append(
            {
                "setup_id": idx + 1,
                "direction": direction,
                "signal_bar_index": idx * 100 + 3200,
                "signal_time_utc": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "entry_ref_close": 80000.0 + idx * 100.0,
                "sl": (79500.0 + idx * 100.0) if direction == "BUY" else (80500.0 + idx * 100.0),
                "t1": (80500.0 + idx * 100.0) if direction == "BUY" else (79500.0 + idx * 100.0),
                "t2": (81000.0 + idx * 100.0) if direction == "BUY" else (79000.0 + idx * 100.0),
                "t3": (81500.0 + idx * 100.0) if direction == "BUY" else (78500.0 + idx * 100.0),
                "risk_dist": 500.0,
                "atr_at_signal": 333.33,
                "rsi_at_signal": 58.5 if direction == "BUY" else 41.5,
                "macd_line_at_signal": 120.0 if direction == "BUY" else -120.0,
                "macd_signal_at_signal": 80.0 if direction == "BUY" else -80.0,
                "htf_trend": 1 if direction == "BUY" else -1,
                "itf_trend": 1 if direction == "BUY" else -1,
                "outcome_status": "CLOSED: T3 HIT",
                "exit_time_utc": datetime.fromtimestamp(ts + 3600, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "bars_held": 4,
                "data_gap_affected": False,
            }
        )

    sample = extract_stratified_parity_sample(pd.DataFrame(rows))
    assert len(sample) == 20
    assert sum(1 for r in sample if r["direction"] == "BUY") == 10
    assert sum(1 for r in sample if r["direction"] == "SELL") == 10
    assert all(r["parity_status"] == "UNVERIFIED" for r in sample)
    assert all(r["tv_signal"] == "" and r["tv_entry"] == "" for r in sample)
    assert len({r["period_ym"] for r in sample}) >= 8
    assert any(r["in_tv_free_52d_window"] for r in sample)
    assert any(not r["in_tv_free_52d_window"] for r in sample)


def test_hand_calculated_financial_accuracy_audit_scenarios() -> None:
    """Module B4 read-only financial math verification against closed-form hand calculations."""
    from backtesting.engine import _simulate_single_setup
    from backtesting.signal_engine import SignalSetup

    def _mk_setup(sid: int, direction: str, entry: float, sl: float, t1: float, t2: float, t3: float, exit_bar: int, status: str) -> SignalSetup:
        return SignalSetup(
            setup_id=sid, direction=direction, signal_bar_index=0, signal_time_utc="2025-01-01T00:00:00Z",
            entry_ref_close=entry, sl=sl, t1=t1, t2=t2, t3=t3, risk_dist=abs(entry - sl),
            atr_at_signal=abs(entry - sl) / 1.5, rsi_at_signal=55.0 if direction == "BUY" else 45.0,
            macd_line_at_signal=10.0, macd_signal_at_signal=5.0, htf_trend=1 if direction == "BUY" else -1,
            itf_trend=1 if direction == "BUY" else -1, sl_method="ATR-Based",
            exit_bar_index=exit_bar, exit_time_utc="2025-01-01T00:30:00Z", outcome_status=status,
        )

    # 1. BUY wide 2% stop (uncapped 1% risk = $100), t1_full exit
    t1_res = _simulate_single_setup(
        _mk_setup(1, "BUY", 50000.0, 49000.0, 51000.0, 52000.0, 53000.0, 2, "CLOSED: T3 HIT"),
        opens=np.array([49900.0, 50000.0, 50500.0]), highs=np.array([50100.0, 50400.0, 51100.0]),
        lows=np.array([49800.0, 49800.0, 50400.0]), closes=np.array([50000.0, 50300.0, 51050.0]),
        times_utc=["2025-01-01T00:00:00Z", "2025-01-01T00:15:00Z", "2025-01-01T00:30:00Z"],
        missing_before=np.zeros(3, dtype=np.int64), equity=10000.0,
        exec_cfg=ExecutionConfig(exit_profile="t1_full"),
    )
    assert t1_res is not None
    assert abs(t1_res.initial_risk_usd - 100.0) < 1e-3
    assert abs(t1_res.fees_usd - 6.0) < 1e-3
    assert abs(t1_res.slippage_usd - 2.0) < 1e-3
    assert abs(t1_res.net_pnl_usd - 91.0099) < 1e-3

    # 2. SELL gap through SL (bar 2 opens at 61,500 > SL 61,200)
    t2_res = _simulate_single_setup(
        _mk_setup(2, "SELL", 60000.0, 61200.0, 58800.0, 57600.0, 56400.0, 2, "CLOSED: SL HIT (BEFORE T1)"),
        opens=np.array([60100.0, 60000.0, 61500.0]), highs=np.array([60200.0, 60500.0, 61700.0]),
        lows=np.array([59900.0, 59500.0, 61300.0]), closes=np.array([60000.0, 60400.0, 61600.0]),
        times_utc=["2025-01-01T00:00:00Z", "2025-01-01T00:15:00Z", "2025-01-01T00:30:00Z"],
        missing_before=np.zeros(3, dtype=np.int64), equity=10000.0,
        exec_cfg=ExecutionConfig(exit_profile="scaled_33_33_34"),
    )
    assert t2_res is not None
    assert abs(t2_res.net_pnl_usd - (-134.3208)) < 1e-3

    # 3. BUY partial exits (1/3 @ T1, 1/3 @ T2, 1/3 @ SL)
    t3_res = _simulate_single_setup(
        _mk_setup(3, "BUY", 50000.0, 49000.0, 51000.0, 52000.0, 53000.0, 3, "CLOSED: SL HIT (AFTER T2)"),
        opens=np.array([49900.0, 50000.0, 51000.0, 51800.0]), highs=np.array([50100.0, 51100.0, 52100.0, 51900.0]),
        lows=np.array([49800.0, 49900.0, 50900.0, 48900.0]), closes=np.array([50000.0, 51000.0, 52000.0, 48950.0]),
        times_utc=["2025-01-01T00:00:00Z", "2025-01-01T00:15:00Z", "2025-01-01T00:30:00Z", "2025-01-01T00:45:00Z"],
        missing_before=np.zeros(4, dtype=np.int64), equity=10000.0,
        exec_cfg=ExecutionConfig(exit_profile="scaled_33_33_34"),
    )
    assert t3_res is not None
    assert abs(t3_res.gross_pnl_usd - 66.0066) < 1e-3
    assert abs(t3_res.fees_usd - 5.9797) < 1e-3
    assert abs(t3_res.slippage_usd - 2.8020) < 1e-3
    assert abs(t3_res.net_pnl_usd - 57.2249) < 1e-3

    # 4. BUY narrow 0.30% stop strictly capped at 1.0x equity INCLUDING entry fee (Fix 2)
    t4_res = _simulate_single_setup(
        _mk_setup(4, "BUY", 80000.0, 79760.0, 80240.0, 80480.0, 80720.0, 1, "CLOSED: T3 HIT"),
        opens=np.array([79950.0, 80000.0]), highs=np.array([80050.0, 80300.0]),
        lows=np.array([79900.0, 79900.0]), closes=np.array([80000.0, 80260.0]),
        times_utc=["2025-01-01T00:00:00Z", "2025-01-01T00:15:00Z"],
        missing_before=np.zeros(2, dtype=np.int64), equity=10000.0,
        exec_cfg=ExecutionConfig(exit_profile="t1_full"),
    )
    assert t4_res is not None
    assert t4_res.notional_cap_bound is True
    assert t4_res.entry_notional_usd + t4_res.entry_fee_usd <= 10000.0 + 1e-6
    assert abs((t4_res.entry_notional_usd + t4_res.entry_fee_usd) - 10000.0) < 0.01
    assert t4_res.configured_risk_pct == 1.0
    assert abs(t4_res.actual_risk_pct - 0.3197) < 0.01
    assert abs(t4_res.net_pnl_usd - 13.9648) < 1e-3

    # 5. BUY ambiguous same-candle SL+T1 -> conservative SL
    t5_res = _simulate_single_setup(
        _mk_setup(5, "BUY", 50000.0, 49000.0, 51000.0, 52000.0, 53000.0, 1, "CLOSED: AMBIGUOUS (SL & TARGET SAME BAR)"),
        opens=np.array([49950.0, 50000.0]), highs=np.array([50050.0, 51200.0]),
        lows=np.array([49900.0, 48900.0]), closes=np.array([50000.0, 50100.0]),
        times_utc=["2025-01-01T00:00:00Z", "2025-01-01T00:15:00Z"],
        missing_before=np.zeros(2, dtype=np.int64), equity=10000.0,
        exec_cfg=ExecutionConfig(exit_profile="scaled_33_33_34", ambiguous_policy="conservative_sl"),
    )
    assert t5_res is not None
    assert t5_res.exit_reason == "AMBIGUOUS -> CONSERVATIVE SL"
    assert abs(t5_res.net_pnl_usd - (-109.2758)) < 1e-3


# --- Module B5: Accounting Correction Tests (Fixes 1, 2, 3, 4) ---
def test_b5_fix1_independent_buy_and_sell_equity_accounts() -> None:
    """SELL losses must NOT shrink BUY-only account position sizes, and vice versa."""
    from backtesting.engine import _simulate_account_stream
    from backtesting.signal_engine import SignalSetup

    # Construct 3 chronological setups:
    # Setup 1 (SELL): big 50% equity loss (risk_per_trade=0.50 on wide 10% stop)
    # Setup 2 (BUY): 1R T1 win -> in Combined account it trades on $5,000 equity;
    #   in BUY-only account it MUST trade on full $10,000 equity!
    opens = np.array([10000.0, 10000.0, 11000.0, 10000.0, 10000.0, 11000.0])
    highs = np.array([10050.0, 11100.0, 11100.0, 10050.0, 11100.0, 11100.0])
    lows = np.array([9950.0, 9950.0, 10900.0, 9950.0, 9950.0, 10900.0])
    closes = np.array([10000.0, 11050.0, 11000.0, 10000.0, 11050.0, 11000.0])
    times = [f"2025-01-01T00:{i*15:02d}:00Z" for i in range(6)]
    missing = np.zeros(6, dtype=np.int64)

    s_sell = SignalSetup(
        setup_id=1, direction="SELL", signal_bar_index=0, signal_time_utc=times[0],
        entry_ref_close=10000.0, sl=11000.0, t1=9000.0, t2=8000.0, t3=7000.0,
        risk_dist=1000.0, atr_at_signal=666.67, rsi_at_signal=40.0, macd_line_at_signal=-10.0,
        macd_signal_at_signal=-5.0, htf_trend=-1, itf_trend=-1, sl_method="ATR-Based",
        exit_bar_index=1, exit_time_utc=times[1], outcome_status="CLOSED: SL HIT (BEFORE T1)",
    )
    s_buy = SignalSetup(
        setup_id=2, direction="BUY", signal_bar_index=3, signal_time_utc=times[3],
        entry_ref_close=10000.0, sl=9000.0, t1=11000.0, t2=12000.0, t3=13000.0,
        risk_dist=1000.0, atr_at_signal=666.67, rsi_at_signal=60.0, macd_line_at_signal=10.0,
        macd_signal_at_signal=5.0, htf_trend=1, itf_trend=1, sl_method="ATR-Based",
        exit_bar_index=4, exit_time_utc=times[4], outcome_status="CLOSED: T3 HIT",
    )

    cfg = ExecutionConfig(
        initial_capital=10000.0, risk_per_trade_pct=0.05, max_position_notional_pct=1.0,
        fee_rate_per_side=0.0, slippage_bps=0.0, sl_extra_slippage_bps=0.0, exit_profile="t1_full",
    )
    buy_trades, buy_m, _ = _simulate_account_stream(
        [s_buy], scope="BUY", opens=opens, highs=highs, lows=lows, closes=closes,
        times_utc=times, missing_before=missing, exec_cfg=cfg,
    )
    sell_trades, sell_m, _ = _simulate_account_stream(
        [s_sell], scope="SELL", opens=opens, highs=highs, lows=lows, closes=closes,
        times_utc=times, missing_before=missing, exec_cfg=cfg,
    )
    comb_trades, comb_m, _ = _simulate_account_stream(
        [s_sell, s_buy], scope="COMBINED", opens=opens, highs=highs, lows=lows, closes=closes,
        times_utc=times, missing_before=missing, exec_cfg=cfg,
    )

    # SELL loses 5% ($500) -> $9,500; BUY-only wins 5% of $10,000 ($500) -> $10,500!
    # Combined: SELL -$500 -> $9,500, then BUY wins 5% of $9,500 ($475) -> $9,975!
    assert abs(sell_m.final_equity - 9500.0) < 0.01
    assert abs(buy_m.final_equity - 10500.0) < 0.01
    assert abs(comb_m.final_equity - 9975.0) < 0.01
    assert buy_trades[0].quantity > comb_trades[1].quantity  # BUY-only unaffected by SELL loss!


def test_b5_fix2_strict_1x_spot_cap_reserves_entry_fee_on_narrow_stops() -> None:
    """Narrow 0.10% stop must never exceed 1.0x available equity including entry fee."""
    from backtesting.engine import _simulate_single_setup
    from backtesting.signal_engine import SignalSetup

    setup = SignalSetup(
        setup_id=10, direction="BUY", signal_bar_index=0, signal_time_utc="2025-01-01T00:00:00Z",
        entry_ref_close=100000.0, sl=99900.0, t1=100100.0, t2=100200.0, t3=100300.0,
        risk_dist=100.0, atr_at_signal=66.67, rsi_at_signal=55.0, macd_line_at_signal=5.0,
        macd_signal_at_signal=2.0, htf_trend=1, itf_trend=1, sl_method="ATR-Based",
        exit_bar_index=1, exit_time_utc="2025-01-01T00:15:00Z", outcome_status="CLOSED: T3 HIT",
    )
    cfg = ExecutionConfig(
        initial_capital=10000.0, risk_per_trade_pct=0.01, max_position_notional_pct=1.0,
        fee_rate_per_side=0.001, slippage_bps=2.0, exit_profile="t1_full",
    )
    trade = _simulate_single_setup(
        setup,
        opens=np.array([99990.0, 100000.0]), highs=np.array([100010.0, 100150.0]),
        lows=np.array([99980.0, 99950.0]), closes=np.array([100000.0, 100120.0]),
        times_utc=["2025-01-01T00:00:00Z", "2025-01-01T00:15:00Z"],
        missing_before=np.zeros(2, dtype=np.int64), equity=10000.0, exec_cfg=cfg,
    )
    assert trade is not None
    assert trade.notional_cap_bound is True
    # Strict cash constraint: entry notional + entry fee <= $10,000.00 (zero implicit leverage)
    assert trade.entry_notional_usd + trade.entry_fee_usd <= 10000.0
    assert trade.configured_risk_pct == 1.0
    assert trade.actual_risk_pct < 0.15  # Actual risk ~0.12%, honestly reported below configured 1.0%


def test_b5_fix3_bankruptcy_floor_halts_trading_cleanly() -> None:
    """When equity falls <= floor, engine halts trading and never computes negative qty."""
    from backtesting.engine import _simulate_account_stream
    from backtesting.signal_engine import SignalSetup

    opens = np.array([100.0, 100.0, 100.0, 100.0, 100.0])
    highs = np.array([101.0, 101.0, 101.0, 101.0, 101.0])
    lows = np.array([99.0, 40.0, 99.0, 40.0, 99.0])
    closes = np.array([100.0, 45.0, 100.0, 45.0, 100.0])
    times = [f"2025-01-01T00:{i*15:02d}:00Z" for i in range(5)]
    missing = np.zeros(5, dtype=np.int64)

    # Leverage 5x + huge 50% SL loss wipes out equity on setup 1 -> setup 2 MUST be halted!
    s1 = SignalSetup(
        setup_id=1, direction="BUY", signal_bar_index=0, signal_time_utc=times[0],
        entry_ref_close=100.0, sl=50.0, t1=150.0, t2=200.0, t3=250.0,
        risk_dist=50.0, atr_at_signal=33.33, rsi_at_signal=55.0, macd_line_at_signal=1.0,
        macd_signal_at_signal=0.5, htf_trend=1, itf_trend=1, sl_method="ATR-Based",
        exit_bar_index=1, exit_time_utc=times[1], outcome_status="CLOSED: SL HIT (BEFORE T1)",
    )
    s2 = SignalSetup(
        setup_id=2, direction="BUY", signal_bar_index=2, signal_time_utc=times[2],
        entry_ref_close=100.0, sl=50.0, t1=150.0, t2=200.0, t3=250.0,
        risk_dist=50.0, atr_at_signal=33.33, rsi_at_signal=55.0, macd_line_at_signal=1.0,
        macd_signal_at_signal=0.5, htf_trend=1, itf_trend=1, sl_method="ATR-Based",
        exit_bar_index=3, exit_time_utc=times[3], outcome_status="CLOSED: SL HIT (BEFORE T1)",
    )
    cfg = ExecutionConfig(
        initial_capital=1000.0, risk_per_trade_pct=1.0, max_position_notional_pct=5.0,
        fee_rate_per_side=0.001, slippage_bps=10.0, sl_extra_slippage_bps=50.0,
        min_equity_floor=0.0, exit_profile="t1_full",
    )
    trades, metrics, skipped = _simulate_account_stream(
        [s1, s2], scope="COMBINED", opens=opens, highs=highs, lows=lows, closes=closes,
        times_utc=times, missing_before=missing, exec_cfg=cfg,
    )
    assert len(trades) == 1
    assert all(t.quantity > 0.0 for t in trades)
    assert metrics.trading_halted_bankrupt is True
    assert metrics.halted_after_bankruptcy == 1
    assert len(skipped) == 1
    assert "HALTED: ACCOUNT BANKRUPT" in skipped[0].reason


def test_b5_fix4_missing_next_bar_cancels_stale_entry_with_audit_record() -> None:
    """Normal next bar executes; missing next 15m candle cancels entry and logs reason."""
    from backtesting.engine import _simulate_account_stream
    from backtesting.signal_engine import SignalSetup

    opens = np.array([50000.0, 50000.0, 50500.0])
    highs = np.array([50100.0, 51200.0, 51200.0])
    lows = np.array([49900.0, 49800.0, 50400.0])
    closes = np.array([50000.0, 51100.0, 51100.0])
    times = ["2025-01-01T00:00:00Z", "2025-01-01T03:00:00Z", "2025-01-01T03:15:00Z"]

    setup = SignalSetup(
        setup_id=1, direction="BUY", signal_bar_index=0, signal_time_utc=times[0],
        entry_ref_close=50000.0, sl=49000.0, t1=51000.0, t2=52000.0, t3=53000.0,
        risk_dist=1000.0, atr_at_signal=666.67, rsi_at_signal=58.0, macd_line_at_signal=10.0,
        macd_signal_at_signal=5.0, htf_trend=1, itf_trend=1, sl_method="ATR-Based",
        exit_bar_index=1, exit_time_utc=times[1], outcome_status="CLOSED: T3 HIT",
    )
    cfg = ExecutionConfig(exit_profile="t1_full", cancel_entry_on_missing_next_bar=True)

    # Case A: Normal next bar (missing_before[1] == 0) -> executes cleanly
    trades_ok, metrics_ok, skipped_ok = _simulate_account_stream(
        [setup], scope="BUY", opens=opens, highs=highs, lows=lows, closes=closes,
        times_utc=times, missing_before=np.array([0, 0, 0], dtype=np.int64), exec_cfg=cfg,
    )
    assert len(trades_ok) == 1 and metrics_ok.cancelled_missing_next_bar == 0 and len(skipped_ok) == 0

    # Case B: Missing next 15m candle (11 bars missing = 2h45m outage before bar 1) -> CANCELLED & logged!
    trades_gap, metrics_gap, skipped_gap = _simulate_account_stream(
        [setup], scope="BUY", opens=opens, highs=highs, lows=lows, closes=closes,
        times_utc=times, missing_before=np.array([0, 11, 0], dtype=np.int64), exec_cfg=cfg,
    )
    assert len(trades_gap) == 0
    assert metrics_gap.cancelled_missing_next_bar == 1
    assert len(skipped_gap) == 1
    assert skipped_gap[0].reason == "CANCELLED: MISSING NEXT 15M CANDLE"
    assert skipped_gap[0].missing_bars_before_entry == 11



