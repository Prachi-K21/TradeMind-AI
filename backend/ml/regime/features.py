"""Strictly causal feature engineering for ML Market Regime Detection (Module B8.1).

Reuses the verified Pine-aligned indicator functions in ``backtesting.indicators``
without duplicating EMA, RSI, MACD, ATR, or RMA math. Every feature at bar ``i``
is computed strictly from completed candles ``0..i`` (ZERO future candle data).

B8.1 Methodology Corrections (per b8_independent_audit.md):
- Removed redundant ``candle_wick_ratio`` from K-Means inputs (r = -0.9989 with
  ``candle_body_ratio``; kept only as an auxiliary display column).
- Replaced single-bar ``candle_body_ratio`` with causal 8-bar (2-hour) rolling
  mean ``candle_body_ratio_sma_8`` to eliminate 1-bar candle-shape flip noise.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, List

import numpy as np
import pandas as pd

from backtesting.indicators import (
    atr_series,
    ema_series,
    macd_series,
    rma_series,
    rsi_series,
)

FEATURE_SET_VERSION = "b8_1_causal_v2"
BODY_RATIO_SMA_WINDOW = 8  # 8 x 15m = 2 hours strictly causal rolling mean

# 11 orthogonal, scale-invariant causal features passed into StandardScaler + K-Means
MODEL_FEATURE_NAMES: List[str] = [
    "ema_9_21_gap_pct",
    "ema_21_50_gap_pct",
    "ema_50_200_gap_pct",
    "rsi_14",
    "macd_hist_pct",
    "atr_14_pct",
    "realized_vol_20_pct",
    "rolling_return_16_pct",
    "candle_body_ratio_sma_8",
    "volume_change_20_log",
    "adx_14",
]

# Auxiliary raw/diagnostic indicators preserved in output frame (NOT fed into K-Means)
AUXILIARY_COLUMNS: List[str] = ["atr_14", "candle_body_ratio", "candle_wick_ratio"]

FEATURE_DESCRIPTIONS: Dict[str, Dict[str, str]] = {
    "ema_9_21_gap_pct": {
        "group": "Trend",
        "formula": "((EMA(9) - EMA(21)) / EMA(21)) * 100",
        "description": "Short-term intraday EMA separation (%).",
    },
    "ema_21_50_gap_pct": {
        "group": "Trend",
        "formula": "((EMA(21) - EMA(50)) / EMA(50)) * 100",
        "description": "Intermediate EMA separation (%).",
    },
    "ema_50_200_gap_pct": {
        "group": "Trend",
        "formula": "((EMA(50) - EMA(200)) / EMA(200)) * 100",
        "description": "Macro 15m baseline EMA separation (%).",
    },
    "rsi_14": {
        "group": "Momentum",
        "formula": "Wilder RSI(14) on closed candle close",
        "description": "Bounded momentum oscillator [0, 100].",
    },
    "macd_hist_pct": {
        "group": "Momentum",
        "formula": "((MACD(12,26) - Signal(9)) / Close) * 100",
        "description": "Price-normalized MACD histogram (% of close) for price-level invariance.",
    },
    "atr_14_pct": {
        "group": "Volatility",
        "formula": "(ATR(14) / Close) * 100",
        "description": "Normalized Wilder Average True Range (% of close; raw ATR(14) stored separately).",
    },
    "realized_vol_20_pct": {
        "group": "Volatility",
        "formula": "std(log(C_t / C_{t-1}), window=20) * 100",
        "description": "Causal 20-bar (5-hour) trailing realized return volatility (%).",
    },
    "rolling_return_16_pct": {
        "group": "Momentum",
        "formula": "((Close_t / Close_{t-16}) - 1) * 100",
        "description": "Causal 16-bar (4-hour) trailing percentage return.",
    },
    "candle_body_ratio_sma_8": {
        "group": "Microstructure",
        "formula": "SMA(|Close - Open| / (High - Low), window=8)",
        "description": (
            "Causal 8-bar (2-hour) rolling mean candle body ratio [0, 1]. Replaces noisy single-bar "
            "candle_body_ratio and redundant collinear candle_wick_ratio (B8.1 correction)."
        ),
    },
    "volume_change_20_log": {
        "group": "Volume",
        "formula": "clip(log((Vol_t + eps) / (SMA(Vol, 20) + eps)), -5, 5)",
        "description": "Log ratio of current candle volume vs. trailing 20-bar mean volume.",
    },
    "adx_14": {
        "group": "Trend Strength",
        "formula": "Wilder ADX(14) via RMA(+DM, -DM, TR)",
        "description": "Non-directional trend-strength index [0, 100].",
    },
}


def adx_series(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    length: int = 14,
) -> np.ndarray:
    """Strictly causal Wilder ADX(14) reusing ``backtesting.indicators.rma_series``."""
    h = np.asarray(highs, dtype=np.float64)
    l = np.asarray(lows, dtype=np.float64)
    c = np.asarray(closes, dtype=np.float64)
    n = len(c)
    if n == 0 or length <= 0:
        return np.array([], dtype=np.float64)

    tr = np.empty(n, dtype=np.float64)
    plus_dm = np.zeros(n, dtype=np.float64)
    minus_dm = np.zeros(n, dtype=np.float64)
    tr[0] = max(0.0, h[0] - l[0])

    if n > 1:
        up_move = h[1:] - h[:-1]
        down_move = l[:-1] - l[1:]
        plus_dm[1:] = np.where((up_move > down_move) & (up_move > 0.0), up_move, 0.0)
        minus_dm[1:] = np.where((down_move > up_move) & (down_move > 0.0), down_move, 0.0)
        tr[1:] = np.maximum.reduce(
            [h[1:] - l[1:], np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])]
        )

    tr_rma = rma_series(tr, length)
    plus_rma = rma_series(plus_dm, length)
    minus_rma = rma_series(minus_dm, length)

    dx = np.full(n, np.nan, dtype=np.float64)
    for i in range(n):
        t_val = tr_rma[i]
        p_val = plus_rma[i]
        m_val = minus_rma[i]
        if not (math.isfinite(t_val) and math.isfinite(p_val) and math.isfinite(m_val)):
            continue
        if t_val <= 1e-12:
            dx[i] = 0.0
            continue
        p_di = 100.0 * (p_val / t_val)
        m_di = 100.0 * (m_val / t_val)
        denom = p_di + m_di
        dx[i] = 100.0 * abs(p_di - m_di) / denom if denom > 1e-12 else 0.0

    return rma_series(dx, length)


@dataclass
class CausalFeatureBundle:
    """Output of strictly causal feature engineering with explicit warm-up tracking."""

    frame: pd.DataFrame
    feature_names: List[str]
    auxiliary_names: List[str]
    valid_mask: np.ndarray
    total_bars: int
    valid_bars: int
    warmup_bars: int
    invalid_after_warmup: int
    first_valid_time_utc: str | None
    last_valid_time_utc: str | None


def build_causal_regime_features(df: pd.DataFrame) -> CausalFeatureBundle:
    """Engineer strictly causal B8.1 regime features from completed 15m OHLCV candles."""
    n = len(df)
    if n == 0:
        empty_cols = ["time", "close", *MODEL_FEATURE_NAMES, *AUXILIARY_COLUMNS]
        return CausalFeatureBundle(
            frame=pd.DataFrame(columns=empty_cols),
            feature_names=list(MODEL_FEATURE_NAMES),
            auxiliary_names=list(AUXILIARY_COLUMNS),
            valid_mask=np.array([], dtype=bool),
            total_bars=0,
            valid_bars=0,
            warmup_bars=0,
            invalid_after_warmup=0,
            first_valid_time_utc=None,
            last_valid_time_utc=None,
        )

    parsed_time = pd.to_datetime(df["time"], utc=True, errors="raise")
    times_utc = parsed_time.dt.strftime("%Y-%m-%dT%H:%M:%SZ").to_numpy()

    opens = pd.to_numeric(df["open"], errors="coerce").to_numpy(dtype=np.float64)
    highs = pd.to_numeric(df["high"], errors="coerce").to_numpy(dtype=np.float64)
    lows = pd.to_numeric(df["low"], errors="coerce").to_numpy(dtype=np.float64)
    closes = pd.to_numeric(df["close"], errors="coerce").to_numpy(dtype=np.float64)
    volumes = pd.to_numeric(df["volume"], errors="coerce").to_numpy(dtype=np.float64)

    valid_ohlc = (
        np.isfinite(opens)
        & np.isfinite(highs)
        & np.isfinite(lows)
        & np.isfinite(closes)
        & (opens > 0.0)
        & (highs > 0.0)
        & (lows > 0.0)
        & (closes > 0.0)
        & (highs >= lows)
    )
    safe_opens = np.where(valid_ohlc, opens, np.nan)
    safe_highs = np.where(valid_ohlc, highs, np.nan)
    safe_lows = np.where(valid_ohlc, lows, np.nan)
    safe_closes = np.where(valid_ohlc, closes, np.nan)
    safe_vols = np.where(np.isfinite(volumes) & (volumes >= 0.0), volumes, np.nan)

    # 1. Reuse existing Pine-aligned EMA / RSI / MACD / ATR indicators
    ema9 = ema_series(safe_closes, 9)
    ema21 = ema_series(safe_closes, 21)
    ema50 = ema_series(safe_closes, 50)
    ema200 = ema_series(safe_closes, 200)
    rsi_14 = rsi_series(safe_closes, 14)
    _, _, macd_hist = macd_series(safe_closes, 12, 26, 9)
    atr_14 = atr_series(safe_highs, safe_lows, safe_closes, 14)
    adx_14 = adx_series(safe_highs, safe_lows, safe_closes, 14)

    with np.errstate(divide="ignore", invalid="ignore"):
        ema_9_21_gap_pct = np.where(ema21 > 0.0, ((ema9 - ema21) / ema21) * 100.0, np.nan)
        ema_21_50_gap_pct = np.where(ema50 > 0.0, ((ema21 - ema50) / ema50) * 100.0, np.nan)
        ema_50_200_gap_pct = np.where(ema200 > 0.0, ((ema50 - ema200) / ema200) * 100.0, np.nan)
        macd_hist_pct = np.where(safe_closes > 0.0, (macd_hist / safe_closes) * 100.0, np.nan)
        atr_14_pct = np.where(safe_closes > 0.0, (atr_14 / safe_closes) * 100.0, np.nan)

        # 2. Causal rolling realized volatility (20-bar log return std, in %)
        log_ret = np.full(n, np.nan, dtype=np.float64)
        if n > 1:
            log_ret[1:] = np.log(safe_closes[1:] / safe_closes[:-1])
        realized_vol_20_pct = (
            pd.Series(log_ret).rolling(window=20, min_periods=20).std(ddof=1).to_numpy(dtype=np.float64)
            * 100.0
        )

        # 3. Causal 16-bar (4H) rolling return (%)
        rolling_return_16_pct = np.full(n, np.nan, dtype=np.float64)
        if n > 16:
            rolling_return_16_pct[16:] = ((safe_closes[16:] / safe_closes[:-16]) - 1.0) * 100.0

        # 4. Auxiliary single-candle body/wick ratios + B8.1 causal rolling mean body ratio
        candle_range = safe_highs - safe_lows
        body = np.abs(safe_closes - safe_opens)
        upper_wick = safe_highs - np.maximum(safe_opens, safe_closes)
        lower_wick = np.minimum(safe_opens, safe_closes) - safe_lows
        total_wick = np.maximum(0.0, upper_wick) + np.maximum(0.0, lower_wick)

        candle_body_ratio = np.where(
            valid_ohlc,
            np.where(candle_range > 1e-12, np.clip(body / candle_range, 0.0, 1.0), 0.0),
            np.nan,
        )
        candle_wick_ratio = np.where(
            valid_ohlc,
            np.where(candle_range > 1e-12, np.clip(total_wick / candle_range, 0.0, 1.0), 0.0),
            np.nan,
        )
        candle_body_ratio_sma_8 = (
            pd.Series(candle_body_ratio)
            .rolling(window=BODY_RATIO_SMA_WINDOW, min_periods=BODY_RATIO_SMA_WINDOW)
            .mean()
            .to_numpy(dtype=np.float64)
        )

        # 5. Causal volume change (log ratio vs trailing 20-bar mean, clipped to [-5, 5])
        vol_sma_20 = (
            pd.Series(safe_vols).rolling(window=20, min_periods=20).mean().to_numpy(dtype=np.float64)
        )
        eps = 1e-9
        vol_log_ratio = np.where(
            np.isfinite(safe_vols) & np.isfinite(vol_sma_20),
            np.clip(np.log((safe_vols + eps) / (vol_sma_20 + eps)), -5.0, 5.0),
            np.nan,
        )

    out_df = pd.DataFrame(
        {
            "time": times_utc,
            "close": safe_closes,
            "ema_9_21_gap_pct": ema_9_21_gap_pct,
            "ema_21_50_gap_pct": ema_21_50_gap_pct,
            "ema_50_200_gap_pct": ema_50_200_gap_pct,
            "rsi_14": rsi_14,
            "macd_hist_pct": macd_hist_pct,
            "atr_14_pct": atr_14_pct,
            "realized_vol_20_pct": realized_vol_20_pct,
            "rolling_return_16_pct": rolling_return_16_pct,
            "candle_body_ratio_sma_8": candle_body_ratio_sma_8,
            "volume_change_20_log": vol_log_ratio,
            "adx_14": adx_14,
            # Auxiliary inspection-only columns (excluded from K-Means)
            "atr_14": atr_14,
            "candle_body_ratio": candle_body_ratio,
            "candle_wick_ratio": candle_wick_ratio,
        }
    )

    feat_matrix = out_df[MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    valid_mask = np.all(np.isfinite(feat_matrix), axis=1) & valid_ohlc

    valid_indices = np.flatnonzero(valid_mask)
    if len(valid_indices) == 0:
        return CausalFeatureBundle(
            frame=out_df,
            feature_names=list(MODEL_FEATURE_NAMES),
            auxiliary_names=list(AUXILIARY_COLUMNS),
            valid_mask=valid_mask,
            total_bars=n,
            valid_bars=0,
            warmup_bars=n,
            invalid_after_warmup=0,
            first_valid_time_utc=None,
            last_valid_time_utc=None,
        )

    first_valid = int(valid_indices[0])
    last_valid = int(valid_indices[-1])
    invalid_after = int(np.sum(~valid_mask[first_valid:]))

    return CausalFeatureBundle(
        frame=out_df,
        feature_names=list(MODEL_FEATURE_NAMES),
        auxiliary_names=list(AUXILIARY_COLUMNS),
        valid_mask=valid_mask,
        total_bars=n,
        valid_bars=int(len(valid_indices)),
        warmup_bars=first_valid,
        invalid_after_warmup=invalid_after,
        first_valid_time_utc=str(times_utc[first_valid]),
        last_valid_time_utc=str(times_utc[last_valid]),
    )
