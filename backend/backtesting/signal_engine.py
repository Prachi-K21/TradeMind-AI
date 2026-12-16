"""Faithful Python translation of TradeMind SmartTrend - BTC Intraday v1.2 (Module B2).

Reproduces every input, validation gate, MTF classifier, BUY/SELL rule,
ATR/Swing stop-loss calculation, T1/T2/T3 target calculation, frozen-level
state machine, 32-bar expiry, opposite-replacement audit, same-candle ambiguity
handling, and cooldown guard from ``tradingview/indicators/TradeMind_SmartTrend_v1.pine``.

Additionally flags any setup impacted by real exchange missing-candle gaps without
fabricating synthetic candles.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backtesting.indicators import (
    align_confirmed_htf_values,
    atr_series,
    confirmed_swing_pivots,
    crossover_series,
    crossunder_series,
    ema_series,
    macd_series,
    resample_real_htf_bars,
    round_to_mintick,
    rsi_series,
)


@dataclass
class SmartTrendConfig:
    """Exact mirror of all user inputs and defaults in TradeMind_SmartTrend_v1.pine."""

    # 1. Timeframe settings
    entry_seconds: int = 900
    enforce_15m_entry_tf: bool = True
    itf_seconds: int = 3600    # 1H ("60")
    htf_seconds: int = 14400   # 4H ("240")

    # 2. Signal confirmation filters
    use_htf_confirm: bool = True
    require_htf_price_filter: bool = False
    use_itf_confirm: bool = True
    require_itf_strict_filter: bool = False
    use_ema_cross_confirm: bool = True
    use_rsi_confirm: bool = True
    use_macd_confirm: bool = True

    # 3. EMA settings
    ema_fast_len: int = 9
    ema_mid_len: int = 21
    ema_slow_len: int = 50
    ema_trend_len: int = 200
    itf_ema_fast_len: int = 21
    itf_ema_slow_len: int = 50
    htf_ema_fast_len: int = 50
    htf_ema_slow_len: int = 200

    # 4. RSI settings
    rsi_len: int = 14
    rsi_bull_min: float = 50.0
    rsi_bear_max: float = 50.0
    use_rsi_exhaustion_cap: bool = False
    rsi_bull_max: float = 75.0
    rsi_bear_min: float = 25.0
    itf_rsi_bull_min: float = 50.0
    itf_rsi_bear_max: float = 50.0

    # 5. MACD settings
    macd_fast_len: int = 12
    macd_slow_len: int = 26
    macd_signal_len: int = 9
    require_macd_zero_align: bool = False

    # 6. Stop-loss & validation settings
    sl_method: str = "ATR-Based"  # "ATR-Based" or "Swing Structure"
    atr_len: int = 14
    sl_atr_mult: float = 1.5
    swing_left_bars: int = 5
    swing_right_bars: int = 3
    swing_atr_buffer_mult: float = 0.25
    min_stop_atr_mult: float = 0.5
    max_stop_atr_mult: float = 4.0

    # 7. Target & lifecycle settings
    tp1_mult: float = 1.0
    tp2_mult: float = 2.0
    tp3_mult: float = 3.0
    enable_setup_expiry: bool = True
    max_setup_bars: int = 32
    allow_opposite_replacement: bool = False
    min_bars_cooldown: int = 2

    # Instrument tick size (Coinbase BTC-USD spot = 0.01)
    mintick: float = 0.01

    def validate(self) -> Tuple[bool, str, bool]:
        """Mirror Section 4 configuration & timeframe validation from Pine v1.2."""
        chart_tf_valid = (not self.enforce_15m_entry_tf) or (self.entry_seconds == 900)

        targets_ok = (self.tp1_mult > 0.0) and (self.tp1_mult < self.tp2_mult) and (self.tp2_mult < self.tp3_mult)
        macd_ok = (self.macd_fast_len > 0) and (self.macd_fast_len < self.macd_slow_len) and (self.macd_signal_len > 0)
        stop_ok = (self.min_stop_atr_mult > 0.0) and (self.min_stop_atr_mult < self.max_stop_atr_mult) and (self.sl_atr_mult > 0.0)
        rsi_ok = (
            (self.rsi_bull_min >= self.rsi_bear_max)
            and (not self.use_rsi_exhaustion_cap or (self.rsi_bull_max > self.rsi_bull_min and self.rsi_bear_min < self.rsi_bear_max))
            and (not self.require_itf_strict_filter or (self.itf_rsi_bull_min >= self.itf_rsi_bear_max))
        )
        ema_ok = (
            (self.ema_fast_len < self.ema_mid_len)
            and (self.itf_ema_fast_len < self.itf_ema_slow_len)
            and (self.htf_ema_fast_len < self.htf_ema_slow_len)
        )
        tf_ok = self.itf_seconds <= self.htf_seconds

        err = ""
        if not targets_ok:
            err = "Invalid Targets: require T1 < T2 < T3"
        elif not macd_ok:
            err = "Invalid MACD: require Fast < Slow"
        elif not stop_ok:
            err = "Invalid Stop Bounds: require Min < Max"
        elif not rsi_ok:
            err = "Invalid RSI: require BUY >= SELL (and valid caps)"
        elif not ema_ok:
            err = "Invalid EMAs: require Fast < Slow"
        elif not tf_ok:
            err = "Invalid TFs: require Intermediate <= Higher TF"

        return (len(err) == 0, err, chart_tf_valid)


@dataclass
class SignalSetup:
    """Complete frozen lifecycle record of one confirmed SmartTrend BUY or SELL setup."""

    setup_id: int
    direction: str  # "BUY" or "SELL"
    signal_bar_index: int
    signal_time_utc: str
    entry_ref_close: float
    sl: float
    t1: float
    t2: float
    t3: float
    risk_dist: float
    atr_at_signal: float
    rsi_at_signal: float
    macd_line_at_signal: float
    macd_signal_at_signal: float
    htf_trend: int
    itf_trend: int
    sl_method: str
    t1_hit: bool = False
    t2_hit: bool = False
    t3_hit: bool = False
    t1_hit_bar: Optional[int] = None
    t2_hit_bar: Optional[int] = None
    t3_hit_bar: Optional[int] = None
    t1_hit_time_utc: Optional[str] = None
    t2_hit_time_utc: Optional[str] = None
    t3_hit_time_utc: Optional[str] = None
    exit_bar_index: Optional[int] = None
    exit_time_utc: Optional[str] = None
    exit_bar_close: Optional[float] = None
    outcome_status: str = "OPEN_AT_END"
    bars_held: int = 0
    replaced_prior_setup: bool = False
    data_gap_affected: bool = False
    missing_bars_during_setup: int = 0
    gap_note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SignalReplayResult:
    """Complete output of Layer 1 (Pine-faithful historical signal replay)."""

    config: SmartTrendConfig
    config_valid: bool
    config_error: str
    chart_tf_valid: bool
    total_bars: int
    warmup_bars: int
    evaluated_bars: int
    first_ready_time_utc: Optional[str]
    last_bar_time_utc: Optional[str]
    setups: List[SignalSetup]
    rejected_candidates: int
    replaced_count: int
    gap_events_in_dataset: int
    total_missing_candles_in_dataset: int


def classify_htf_trend(c: float, ema50: float, ema200: float, strict_price: bool) -> int:
    if not (math.isfinite(ema50) and math.isfinite(ema200)):
        return 0
    if strict_price and not math.isfinite(c):
        return 0
    if ema50 > ema200 and (not strict_price or c > ema50):
        return 1
    if ema50 < ema200 and (not strict_price or c < ema50):
        return -1
    return 0


def classify_itf_trend(
    c: float,
    ema21: float,
    ema50: float,
    rsi_v: float,
    bull_min: float,
    bear_max: float,
    strict_mode: bool,
) -> int:
    if not (math.isfinite(ema21) and math.isfinite(ema50)):
        return 0
    if strict_mode and not (math.isfinite(c) and math.isfinite(rsi_v)):
        return 0
    if ema21 > ema50 and (not strict_mode or (c > ema21 and rsi_v > bull_min)):
        return 1
    if ema21 < ema50 and (not strict_mode or (c < ema21 and rsi_v < bear_max)):
        return -1
    return 0


def compute_validated_plan(
    *,
    is_buy: bool,
    close_price: float,
    atr_value: float,
    swing_low: float,
    swing_high: float,
    cfg: SmartTrendConfig,
) -> Tuple[bool, float, float, float, float, float, float]:
    """Mirror ``f_computeValidatedPlan()`` from Pine v1.2 verbatim."""
    entry = round_to_mintick(close_price, cfg.mintick)
    raw_sl = math.nan

    if cfg.sl_method == "ATR-Based":
        raw_sl = (entry - atr_value * cfg.sl_atr_mult) if is_buy else (entry + atr_value * cfg.sl_atr_mult)
    else:
        if is_buy and math.isfinite(swing_low):
            raw_sl = swing_low - (atr_value * cfg.swing_atr_buffer_mult)
        elif (not is_buy) and math.isfinite(swing_high):
            raw_sl = swing_high + (atr_value * cfg.swing_atr_buffer_mult)

    sl = round_to_mintick(raw_sl, cfg.mintick) if math.isfinite(raw_sl) else math.nan
    risk = (entry - sl) if (math.isfinite(sl) and is_buy) else ((sl - entry) if math.isfinite(sl) else math.nan)
    min_d = atr_value * cfg.min_stop_atr_mult
    max_d = atr_value * cfg.max_stop_atr_mult
    mults_ordered = (cfg.tp1_mult > 0.0) and (cfg.tp1_mult < cfg.tp2_mult) and (cfg.tp2_mult < cfg.tp3_mult)
    bounds_valid = (cfg.min_stop_atr_mult > 0.0) and (cfg.min_stop_atr_mult < cfg.max_stop_atr_mult)

    valid = (
        mults_ordered
        and bounds_valid
        and math.isfinite(entry)
        and entry > 0.0
        and math.isfinite(sl)
        and sl > 0.0
        and math.isfinite(atr_value)
        and atr_value > 0.0
        and math.isfinite(risk)
        and risk > 0.0
        and risk >= min_d
        and risk <= max_d
    )

    if not valid:
        return (False, entry, sl, math.nan, math.nan, math.nan, risk)

    t1 = round_to_mintick(
        (entry + risk * cfg.tp1_mult) if is_buy else (entry - risk * cfg.tp1_mult),
        cfg.mintick,
    )
    t2 = round_to_mintick(
        (entry + risk * cfg.tp2_mult) if is_buy else (entry - risk * cfg.tp2_mult),
        cfg.mintick,
    )
    t3 = round_to_mintick(
        (entry + risk * cfg.tp3_mult) if is_buy else (entry - risk * cfg.tp3_mult),
        cfg.mintick,
    )

    buy_ord = is_buy and (sl < entry < t1 < t2 < t3)
    sell_ord = (not is_buy) and (sl > entry > t1 > t2 > t3)
    targets_valid = (
        math.isfinite(t1)
        and t1 > 0.0
        and math.isfinite(t2)
        and t2 > 0.0
        and math.isfinite(t3)
        and t3 > 0.0
        and (buy_ord or sell_ord)
    )
    return (targets_valid, entry, sl, t1, t2, t3, risk)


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


def replay_smarttrend_signals(
    df: pd.DataFrame,
    config: Optional[SmartTrendConfig] = None,
) -> SignalReplayResult:
    """Run Pine-faithful historical signal replay over closed 15m OHLCV candles."""
    cfg = config or SmartTrendConfig()
    config_valid, config_err, chart_tf_valid = cfg.validate()

    n = len(df)
    if n == 0:
        return SignalReplayResult(
            config=cfg,
            config_valid=config_valid,
            config_error=config_err,
            chart_tf_valid=chart_tf_valid,
            total_bars=0,
            warmup_bars=0,
            evaluated_bars=0,
            first_ready_time_utc=None,
            last_bar_time_utc=None,
            setups=[],
            rejected_candidates=0,
            replaced_count=0,
            gap_events_in_dataset=0,
            total_missing_candles_in_dataset=0,
        )

    ts_sec, times_utc = _extract_utc_epoch_seconds(df)
    opens = df["open"].to_numpy(dtype=np.float64)
    highs = df["high"].to_numpy(dtype=np.float64)
    lows = df["low"].to_numpy(dtype=np.float64)
    closes = df["close"].to_numpy(dtype=np.float64)

    # Detect missing-candle gaps WITHOUT synthesizing any candles
    missing_before = np.zeros(n, dtype=np.int64)
    if n > 1:
        diffs = np.diff(ts_sec)
        gap_mask = diffs > cfg.entry_seconds
        missing_before[1:][gap_mask] = (diffs[gap_mask] // cfg.entry_seconds) - 1
    gap_events_total = int(np.sum(missing_before > 0))
    missing_total = int(np.sum(missing_before))

    # Effective timeframes (clamping mirrors Pine Section 4)
    eff_itf_sec = max(cfg.entry_seconds, cfg.itf_seconds)
    eff_htf_sec = max(cfg.entry_seconds, cfg.htf_seconds)

    # Resample real 15m candles into 4H and 1H, then align strictly closed [1] values
    htf_df = resample_real_htf_bars(ts_sec, opens, highs, lows, closes, eff_htf_sec)
    htf_closes_raw = htf_df["close"].to_numpy(dtype=np.float64)
    htf_ema50_raw = ema_series(htf_closes_raw, cfg.htf_ema_fast_len)
    htf_ema200_raw = ema_series(htf_closes_raw, cfg.htf_ema_slow_len)
    htf_aligned = align_confirmed_htf_values(
        ts_sec,
        htf_df["bucket_open"].to_numpy(dtype=np.int64),
        {"close": htf_closes_raw, "ema50": htf_ema50_raw, "ema200": htf_ema200_raw},
        eff_htf_sec,
    )

    itf_df = resample_real_htf_bars(ts_sec, opens, highs, lows, closes, eff_itf_sec)
    itf_closes_raw = itf_df["close"].to_numpy(dtype=np.float64)
    itf_ema21_raw = ema_series(itf_closes_raw, cfg.itf_ema_fast_len)
    itf_ema50_raw = ema_series(itf_closes_raw, cfg.itf_ema_slow_len)
    itf_rsi_raw = rsi_series(itf_closes_raw, cfg.rsi_len)
    itf_aligned = align_confirmed_htf_values(
        ts_sec,
        itf_df["bucket_open"].to_numpy(dtype=np.int64),
        {
            "close": itf_closes_raw,
            "ema21": itf_ema21_raw,
            "ema50": itf_ema50_raw,
            "rsi": itf_rsi_raw,
        },
        eff_itf_sec,
    )

    # Entry 15m indicators (unconditional every bar)
    safe_macd_fast = cfg.macd_fast_len if (0 < cfg.macd_fast_len < cfg.macd_slow_len) else 12
    safe_macd_slow = cfg.macd_slow_len if (0 < cfg.macd_fast_len < cfg.macd_slow_len) else 26

    ema9 = ema_series(closes, cfg.ema_fast_len)
    ema21 = ema_series(closes, cfg.ema_mid_len)
    ema50 = ema_series(closes, cfg.ema_slow_len)
    ema200 = ema_series(closes, cfg.ema_trend_len)
    rsi_val = rsi_series(closes, cfg.rsi_len)
    macd_line, macd_signal, macd_hist = macd_series(
        closes, safe_macd_fast, safe_macd_slow, cfg.macd_signal_len
    )
    atr_val = atr_series(highs, lows, closes, cfg.atr_len)
    ema_cross_up = crossover_series(ema9, ema21)
    ema_cross_dn = crossunder_series(ema9, ema21)
    swing_lows, swing_highs = confirmed_swing_pivots(
        highs, lows, cfg.swing_left_bars, cfg.swing_right_bars
    )

    htf_c = htf_aligned["close"]
    htf_e50 = htf_aligned["ema50"]
    htf_e200 = htf_aligned["ema200"]
    itf_c = itf_aligned["close"]
    itf_e21 = itf_aligned["ema21"]
    itf_e50 = itf_aligned["ema50"]
    itf_r = itf_aligned["rsi"]

    # State machine (mirrors Pine Section 7)
    setup_active = False
    active_dir = 0  # 1 = BUY, -1 = SELL
    active_setup: Optional[SignalSetup] = None
    last_closed_bar: Optional[int] = None
    setups: List[SignalSetup] = []
    rejected_candidates = 0
    replaced_count = 0
    first_ready_idx: Optional[int] = None

    for i in range(n):
        data_ready = (
            math.isfinite(ema9[i])
            and math.isfinite(ema21[i])
            and math.isfinite(ema50[i])
            and math.isfinite(ema200[i])
            and math.isfinite(rsi_val[i])
            and math.isfinite(macd_line[i])
            and math.isfinite(macd_signal[i])
            and math.isfinite(macd_hist[i])
            and math.isfinite(atr_val[i])
            and atr_val[i] > 0.0
            and math.isfinite(htf_c[i])
            and math.isfinite(htf_e50[i])
            and math.isfinite(htf_e200[i])
            and math.isfinite(itf_c[i])
            and math.isfinite(itf_e21[i])
            and math.isfinite(itf_e50[i])
            and math.isfinite(itf_r[i])
        )
        if data_ready and first_ready_idx is None:
            first_ready_idx = i

        ev_sl = False
        ev_t1 = False
        ev_t2 = False
        ev_t3 = False
        ev_ambiguous = False
        ev_expired = False

        # Step 7A: Evaluate active frozen setup on closed bars AFTER entry candle
        if setup_active and active_setup is not None and i > active_setup.signal_bar_index:
            if missing_before[i] > 0:
                active_setup.data_gap_affected = True
                active_setup.missing_bars_during_setup += int(missing_before[i])
                note = f"Gap of {int(missing_before[i])} missing 15m candle(s) before {times_utc[i]}"
                active_setup.gap_note = f"{active_setup.gap_note}; {note}" if active_setup.gap_note else note

            is_buy_active = active_dir == 1
            sl_touched = (lows[i] <= active_setup.sl) if is_buy_active else (highs[i] >= active_setup.sl)
            t1_touched = (not active_setup.t1_hit) and (
                (highs[i] >= active_setup.t1) if is_buy_active else (lows[i] <= active_setup.t1)
            )
            t2_touched = (not active_setup.t2_hit) and (
                (highs[i] >= active_setup.t2) if is_buy_active else (lows[i] <= active_setup.t2)
            )
            t3_touched = (not active_setup.t3_hit) and (
                (highs[i] >= active_setup.t3) if is_buy_active else (lows[i] <= active_setup.t3)
            )
            any_new_target = t1_touched or t2_touched or t3_touched
            bars_elapsed = i - active_setup.signal_bar_index
            active_setup.bars_held = bars_elapsed

            if sl_touched and any_new_target:
                ev_ambiguous = True
                setup_active = False
                last_closed_bar = i
                active_setup.exit_bar_index = i
                active_setup.exit_time_utc = times_utc[i]
                active_setup.exit_bar_close = float(closes[i])
                active_setup.outcome_status = "CLOSED: AMBIGUOUS (SL & TARGET SAME BAR)"
            elif sl_touched:
                ev_sl = True
                setup_active = False
                last_closed_bar = i
                active_setup.exit_bar_index = i
                active_setup.exit_time_utc = times_utc[i]
                active_setup.exit_bar_close = float(closes[i])
                if not active_setup.t1_hit:
                    active_setup.outcome_status = "CLOSED: SL HIT (BEFORE T1)"
                elif not active_setup.t2_hit:
                    active_setup.outcome_status = "CLOSED: SL HIT (AFTER T1)"
                else:
                    active_setup.outcome_status = "CLOSED: SL HIT (AFTER T2)"
            else:
                if t1_touched:
                    active_setup.t1_hit = True
                    active_setup.t1_hit_bar = i
                    active_setup.t1_hit_time_utc = times_utc[i]
                    ev_t1 = True
                if t2_touched:
                    active_setup.t2_hit = True
                    active_setup.t2_hit_bar = i
                    active_setup.t2_hit_time_utc = times_utc[i]
                    ev_t2 = True
                if t3_touched:
                    active_setup.t3_hit = True
                    active_setup.t3_hit_bar = i
                    active_setup.t3_hit_time_utc = times_utc[i]
                    ev_t3 = True
                    setup_active = False
                    last_closed_bar = i
                    active_setup.exit_bar_index = i
                    active_setup.exit_time_utc = times_utc[i]
                    active_setup.exit_bar_close = float(closes[i])
                    active_setup.outcome_status = "CLOSED: T3 HIT"

                if setup_active and cfg.enable_setup_expiry and bars_elapsed >= cfg.max_setup_bars:
                    ev_expired = True
                    setup_active = False
                    last_closed_bar = i
                    active_setup.exit_bar_index = i
                    active_setup.exit_time_utc = times_utc[i]
                    active_setup.exit_bar_close = float(closes[i])
                    if active_setup.t2_hit:
                        active_setup.outcome_status = "EXPIRED (AFTER T2)"
                    elif active_setup.t1_hit:
                        active_setup.outcome_status = "EXPIRED (AFTER T1)"
                    else:
                        active_setup.outcome_status = "EXPIRED (TIME LIMIT)"

        # Step 6: Candidate signal evaluation on confirmed closed candle
        htf_trend = classify_htf_trend(htf_c[i], htf_e50[i], htf_e200[i], cfg.require_htf_price_filter)
        itf_trend = classify_itf_trend(
            itf_c[i],
            itf_e21[i],
            itf_e50[i],
            itf_r[i],
            cfg.itf_rsi_bull_min,
            cfg.itf_rsi_bear_max,
            cfg.require_itf_strict_filter,
        )

        htf_buy_ok = (not cfg.use_htf_confirm) or (htf_trend == 1)
        htf_sell_ok = (not cfg.use_htf_confirm) or (htf_trend == -1)
        itf_buy_ok = (not cfg.use_itf_confirm) or (itf_trend == 1)
        itf_sell_ok = (not cfg.use_itf_confirm) or (itf_trend == -1)

        trig_buy_ok = bool(ema_cross_up[i]) if cfg.use_ema_cross_confirm else bool(ema9[i] > ema21[i])
        trig_sell_ok = bool(ema_cross_dn[i]) if cfg.use_ema_cross_confirm else bool(ema9[i] < ema21[i])

        rsi_buy_raw = data_ready and (rsi_val[i] > cfg.rsi_bull_min) and (
            not cfg.use_rsi_exhaustion_cap or rsi_val[i] <= cfg.rsi_bull_max
        )
        rsi_sell_raw = data_ready and (rsi_val[i] < cfg.rsi_bear_max) and (
            not cfg.use_rsi_exhaustion_cap or rsi_val[i] >= cfg.rsi_bear_min
        )
        rsi_buy_ok = (not cfg.use_rsi_confirm) or rsi_buy_raw
        rsi_sell_ok = (not cfg.use_rsi_confirm) or rsi_sell_raw

        macd_buy_raw = data_ready and (macd_line[i] > macd_signal[i]) and (
            not cfg.require_macd_zero_align or macd_line[i] > 0.0
        )
        macd_sell_raw = data_ready and (macd_line[i] < macd_signal[i]) and (
            not cfg.require_macd_zero_align or macd_line[i] < 0.0
        )
        macd_buy_ok = (not cfg.use_macd_confirm) or macd_buy_raw
        macd_sell_ok = (not cfg.use_macd_confirm) or macd_sell_raw

        raw_buy = (
            config_valid and chart_tf_valid and data_ready
            and htf_buy_ok and itf_buy_ok and trig_buy_ok and rsi_buy_ok and macd_buy_ok
        )
        raw_sell = (
            config_valid and chart_tf_valid and data_ready
            and htf_sell_ok and itf_sell_ok and trig_sell_ok and rsi_sell_ok and macd_sell_ok
        )
        cand_buy = raw_buy and (not raw_sell)
        cand_sell = raw_sell and (not raw_buy)

        # Step 7B: Open new setup if eligible
        any_lifecycle_ev = ev_sl or ev_t1 or ev_t2 or ev_t3 or ev_ambiguous or ev_expired
        cooldown_passed = (not any_lifecycle_ev) and (
            last_closed_bar is None or (i - last_closed_bar) >= cfg.min_bars_cooldown
        )
        can_open_buy = cand_buy and (not any_lifecycle_ev) and (
            ((not setup_active) and cooldown_passed)
            or (setup_active and cfg.allow_opposite_replacement and active_dir == -1)
        )
        can_open_sell = cand_sell and (not any_lifecycle_ev) and (
            ((not setup_active) and cooldown_passed)
            or (setup_active and cfg.allow_opposite_replacement and active_dir == 1)
        )

        if can_open_buy or can_open_sell:
            is_new_buy = can_open_buy
            plan_ok, p_entry, p_sl, p_t1, p_t2, p_t3, p_risk = compute_validated_plan(
                is_buy=is_new_buy,
                close_price=float(closes[i]),
                atr_value=float(atr_val[i]),
                swing_low=float(swing_lows[i]),
                swing_high=float(swing_highs[i]),
                cfg=cfg,
            )
            if plan_ok:
                was_replacing = setup_active and cfg.allow_opposite_replacement and active_setup is not None and (
                    (is_new_buy and active_dir == -1) or ((not is_new_buy) and active_dir == 1)
                )
                if was_replacing and active_setup is not None:
                    replaced_count += 1
                    active_setup.exit_bar_index = i
                    active_setup.exit_time_utc = times_utc[i]
                    active_setup.exit_bar_close = float(closes[i])
                    active_setup.bars_held = i - active_setup.signal_bar_index
                    active_setup.outcome_status = "CLOSED: REPLACED BY OPPOSITE"

                gap_at_signal = bool(missing_before[i] > 0)
                new_setup = SignalSetup(
                    setup_id=len(setups) + 1,
                    direction="BUY" if is_new_buy else "SELL",
                    signal_bar_index=i,
                    signal_time_utc=times_utc[i],
                    entry_ref_close=p_entry,
                    sl=p_sl,
                    t1=p_t1,
                    t2=p_t2,
                    t3=p_t3,
                    risk_dist=round(p_risk, 8),
                    atr_at_signal=round(float(atr_val[i]), 6),
                    rsi_at_signal=round(float(rsi_val[i]), 4),
                    macd_line_at_signal=round(float(macd_line[i]), 6),
                    macd_signal_at_signal=round(float(macd_signal[i]), 6),
                    htf_trend=htf_trend,
                    itf_trend=itf_trend,
                    sl_method=cfg.sl_method,
                    replaced_prior_setup=was_replacing,
                    data_gap_affected=gap_at_signal,
                    missing_bars_during_setup=int(missing_before[i]) if gap_at_signal else 0,
                    gap_note=(
                        f"Gap of {int(missing_before[i])} missing 15m candle(s) immediately before signal bar"
                        if gap_at_signal
                        else ""
                    ),
                )
                setups.append(new_setup)
                active_setup = new_setup
                setup_active = True
                active_dir = 1 if is_new_buy else -1
            else:
                rejected_candidates += 1

    # Update bars_held for any setup still open at the end of sample
    if setup_active and active_setup is not None:
        active_setup.bars_held = (n - 1) - active_setup.signal_bar_index

    warmup_bars = first_ready_idx if first_ready_idx is not None else n
    evaluated_bars = max(0, n - warmup_bars)

    return SignalReplayResult(
        config=cfg,
        config_valid=config_valid,
        config_error=config_err,
        chart_tf_valid=chart_tf_valid,
        total_bars=n,
        warmup_bars=warmup_bars,
        evaluated_bars=evaluated_bars,
        first_ready_time_utc=times_utc[first_ready_idx] if first_ready_idx is not None else None,
        last_bar_time_utc=times_utc[-1],
        setups=setups,
        rejected_candidates=rejected_candidates,
        replaced_count=replaced_count,
        gap_events_in_dataset=gap_events_total,
        total_missing_candles_in_dataset=missing_total,
    )
