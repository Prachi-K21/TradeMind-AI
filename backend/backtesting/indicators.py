"""Pine Script v6 faithful technical indicators & non-repainting MTF alignment (Module B2).

Every calculation here mirrors ``tradingview/indicators/TradeMind_SmartTrend_v1.pine``:
- ``ema``: SMA-seeded exponential moving average (matches Pine ``ta.ema``).
- ``rma``: Wilder's moving average seeded by SMA (matches Pine ``ta.rma``).
- ``rsi``: Wilder RSI using ``rma`` on gains/losses (matches Pine ``ta.rsi``).
- ``macd``: EMA fast/slow difference + EMA signal (matches Pine ``ta.macd``).
- ``atr``: True Range with ``handle_na=true`` smoothed by ``rma`` (matches Pine ``ta.atr``).
- ``pivot_low`` / ``pivot_high``: Non-repainting confirmed pivots (matches Pine ``ta.pivotlow``/``pivothigh``).
- ``align_confirmed_htf``: Strictly closed-bar ``[1]`` higher-timeframe alignment with
  ZERO future-data leakage and ZERO synthetic candle fabrication across missing-candle gaps.
"""

from __future__ import annotations

import math
from typing import Tuple

import numpy as np
import pandas as pd


def round_to_mintick(price: float, mintick: float = 0.01) -> float:
    """Round a price to the nearest instrument minimum tick size."""
    if not math.isfinite(price) or mintick <= 0:
        return math.nan
    return round(round(price / mintick) * mintick, 8)


def ema_series(values: np.ndarray, length: int) -> np.ndarray:
    """SMA-seeded EMA matching Pine Script v6 ``ta.ema(source, length)``."""
    arr = np.asarray(values, dtype=np.float64)
    n = len(arr)
    out = np.full(n, np.nan, dtype=np.float64)
    if length <= 0 or n < length:
        return out

    # Find first contiguous window of ``length`` finite values for SMA seed
    alpha = 2.0 / (length + 1.0)
    seed_idx = -1
    valid_run = 0
    for i in range(n):
        if math.isfinite(arr[i]):
            valid_run += 1
            if valid_run == length:
                seed_idx = i
                break
        else:
            valid_run = 0

    if seed_idx < 0:
        return out

    prev = float(np.mean(arr[seed_idx - length + 1 : seed_idx + 1]))
    out[seed_idx] = prev
    for i in range(seed_idx + 1, n):
        if math.isfinite(arr[i]):
            prev = alpha * arr[i] + (1.0 - alpha) * prev
            out[i] = prev
        else:
            out[i] = np.nan
    return out


def rma_series(values: np.ndarray, length: int) -> np.ndarray:
    """SMA-seeded Wilder RMA matching Pine Script v6 ``ta.rma(source, length)``."""
    arr = np.asarray(values, dtype=np.float64)
    n = len(arr)
    out = np.full(n, np.nan, dtype=np.float64)
    if length <= 0 or n < length:
        return out

    alpha = 1.0 / float(length)
    seed_idx = -1
    valid_run = 0
    for i in range(n):
        if math.isfinite(arr[i]):
            valid_run += 1
            if valid_run == length:
                seed_idx = i
                break
        else:
            valid_run = 0

    if seed_idx < 0:
        return out

    prev = float(np.mean(arr[seed_idx - length + 1 : seed_idx + 1]))
    out[seed_idx] = prev
    for i in range(seed_idx + 1, n):
        if math.isfinite(arr[i]):
            prev = alpha * arr[i] + (1.0 - alpha) * prev
            out[i] = prev
        else:
            out[i] = np.nan
    return out


def rsi_series(closes: np.ndarray, length: int = 14) -> np.ndarray:
    """Wilder RSI matching Pine Script v6 ``ta.rsi(close, length)``."""
    arr = np.asarray(closes, dtype=np.float64)
    n = len(arr)
    out = np.full(n, np.nan, dtype=np.float64)
    if length <= 0 or n <= length:
        return out

    gains = np.full(n, np.nan, dtype=np.float64)
    losses = np.full(n, np.nan, dtype=np.float64)
    diffs = np.diff(arr)
    gains[1:] = np.maximum(diffs, 0.0)
    losses[1:] = np.maximum(-diffs, 0.0)

    avg_up = rma_series(gains, length)
    avg_down = rma_series(losses, length)

    for i in range(n):
        u = avg_up[i]
        d = avg_down[i]
        if not (math.isfinite(u) and math.isfinite(d)):
            continue
        if d == 0.0:
            out[i] = 100.0
        elif u == 0.0:
            out[i] = 0.0
        else:
            out[i] = 100.0 - (100.0 / (1.0 + (u / d)))
    return out


def macd_series(
    closes: np.ndarray,
    fast_len: int = 12,
    slow_len: int = 26,
    signal_len: int = 9,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """MACD matching Pine Script v6 ``ta.macd(close, fast, slow, signal)``."""
    fast = ema_series(closes, fast_len)
    slow = ema_series(closes, slow_len)
    macd_line = fast - slow
    signal_line = ema_series(macd_line, signal_len)
    hist = macd_line - signal_line
    return macd_line, signal_line, hist


def atr_series(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    length: int = 14,
) -> np.ndarray:
    """ATR matching Pine Script v6 ``ta.atr(length)`` (``ta.rma(ta.tr(true), length)``)."""
    h = np.asarray(highs, dtype=np.float64)
    l = np.asarray(lows, dtype=np.float64)
    c = np.asarray(closes, dtype=np.float64)
    n = len(c)
    if n == 0:
        return np.array([], dtype=np.float64)

    tr = np.empty(n, dtype=np.float64)
    tr[0] = h[0] - l[0]
    if n > 1:
        prev_c = c[:-1]
        tr[1:] = np.maximum.reduce(
            [h[1:] - l[1:], np.abs(h[1:] - prev_c), np.abs(l[1:] - prev_c)]
        )
    return rma_series(tr, length)


def crossover_series(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Boolean series matching Pine ``ta.crossover(a, b)``."""
    n = len(a)
    out = np.zeros(n, dtype=bool)
    if n < 2:
        return out
    finite = np.isfinite(a[1:]) & np.isfinite(b[1:]) & np.isfinite(a[:-1]) & np.isfinite(b[:-1])
    out[1:] = finite & (a[1:] > b[1:]) & (a[:-1] <= b[:-1])
    return out


def crossunder_series(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Boolean series matching Pine ``ta.crossunder(a, b)``."""
    n = len(a)
    out = np.zeros(n, dtype=bool)
    if n < 2:
        return out
    finite = np.isfinite(a[1:]) & np.isfinite(b[1:]) & np.isfinite(a[:-1]) & np.isfinite(b[:-1])
    out[1:] = finite & (a[1:] < b[1:]) & (a[:-1] >= b[:-1])
    return out


def confirmed_swing_pivots(
    highs: np.ndarray,
    lows: np.ndarray,
    left_bars: int = 5,
    right_bars: int = 3,
) -> Tuple[np.ndarray, np.ndarray]:
    """Non-repainting confirmed swing lows/highs matching Pine ``ta.pivotlow``/``ta.pivothigh``.

    A pivot at index ``p`` is ONLY revealed on bar ``i = p + right_bars`` after
    ``right_bars`` closed candles confirm it, then carried forward as
    ``lastConfirmedSwingLow`` / ``lastConfirmedSwingHigh``.
    """
    h = np.asarray(highs, dtype=np.float64)
    l = np.asarray(lows, dtype=np.float64)
    n = len(h)
    last_low = np.full(n, np.nan, dtype=np.float64)
    last_high = np.full(n, np.nan, dtype=np.float64)

    cur_low = np.nan
    cur_high = np.nan
    for i in range(n):
        p = i - right_bars
        if p >= left_bars:
            cand_l = l[p]
            left_l = l[p - left_bars : p]
            right_l = l[p + 1 : p + right_bars + 1]
            if np.all(cand_l < left_l) and np.all(cand_l <= right_l):
                cur_low = cand_l

            cand_h = h[p]
            left_h = h[p - left_bars : p]
            right_h = h[p + 1 : p + right_bars + 1]
            if np.all(cand_h > left_h) and np.all(cand_h >= right_h):
                cur_high = cand_h

        last_low[i] = cur_low
        last_high[i] = cur_high

    return last_low, last_high


def resample_real_htf_bars(
    ts_seconds: np.ndarray,
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    tf_seconds: int,
) -> pd.DataFrame:
    """Aggregate real 15m candles into UTC higher-timeframe bars WITHOUT synthetic candles.

    Each bucket is keyed by ``bucket_open = (ts // tf_seconds) * tf_seconds``.
    Empty buckets (during exchange outages) are never synthesized.
    """
    buckets = (ts_seconds // tf_seconds) * tf_seconds
    df = pd.DataFrame(
        {
            "bucket_open": buckets,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
        }
    )
    grouped = (
        df.groupby("bucket_open", sort=True, as_index=False)
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            bar_count=("close", "size"),
        )
        .reset_index(drop=True)
    )
    return grouped


def align_confirmed_htf_values(
    entry_ts_seconds: np.ndarray,
    htf_bucket_opens: np.ndarray,
    htf_values: dict[str, np.ndarray],
    tf_seconds: int,
) -> dict[str, np.ndarray]:
    """Map strictly closed ``[1]`` higher-timeframe values onto each 15m bar (zero lookahead).

    Mirrors TradingView Pine Script v6::

        request.security(syminfo.tickerid, tf, [expr[1]], gaps=barmerge.gaps_off, lookahead=barmerge.lookahead_on)

    For a 15m bar with open timestamp ``t``, its enclosing HTF bucket is
    ``B = (t // tf_seconds) * tf_seconds``. The visible ``[1]`` HTF bar is the
    most recent completed HTF bar whose ``bucket_open < B`` (equivalently, whose
    close time ``bucket_open + tf_seconds <= B <= t``). Therefore no candle from
    the currently forming HTF period or the future can ever leak into bar ``t``.
    """
    entry_buckets = (entry_ts_seconds // tf_seconds) * tf_seconds
    # searchsorted(..., side='left') gives the first index with htf_open >= entry_bucket;
    # subtracting 1 yields the last index with htf_open < entry_bucket (strictly closed!).
    prev_idx = np.searchsorted(htf_bucket_opens, entry_buckets, side="left") - 1

    aligned: dict[str, np.ndarray] = {}
    n = len(entry_ts_seconds)
    valid = prev_idx >= 0
    for key, arr in htf_values.items():
        out = np.full(n, np.nan, dtype=np.float64)
        out[valid] = arr[prev_idx[valid]]
        aligned[key] = out
    return aligned
