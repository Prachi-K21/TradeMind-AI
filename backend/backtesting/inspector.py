"""Read-only Python Historical Signal Lookup for TradeMind SmartTrend v1.2.

Provides exact UTC-timestamp historical candle inspection over local OHLCV CSVs
(e.g. ``data/raw/COINBASE_BTCUSD_15m.csv``) without modifying any signal rules,
indicator parameters, alerts, or backtesting results.

Design guarantees:
- Strictly read-only observer over ``replay_smarttrend_signals()`` and the exact
  non-repainting indicator series from ``backtesting.indicators``.
- Zero future data leakage: reads only confirmed closed-bar values at the target bar.
- Zero fabrication / zero gap snapping: a target timestamp matches a candle ONLY if
  ``bar_open_sec <= target_sec < bar_open_sec + config.entry_seconds``.
- Whenever no confirmed BUY or SELL signal fired on the selected bar (including
  non-signal bars, warmup bars, missing-candle gaps, or out-of-range timestamps),
  ``signal_status`` is strictly ``"NO SIGNAL ON SELECTED BAR"`` and
  ``entry``/``sl``/``t1``/``t2``/``t3`` are ``None``.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Union

import numpy as np
import pandas as pd

from backtesting.indicators import (
    align_confirmed_htf_values,
    atr_series,
    ema_series,
    macd_series,
    resample_real_htf_bars,
    rsi_series,
)
from backtesting.signal_engine import (
    SignalReplayResult,
    SmartTrendConfig,
    classify_htf_trend,
    classify_itf_trend,
    replay_smarttrend_signals,
)


def _trend_text(state: int) -> str:
    if state == 1:
        return "Bullish"
    if state == -1:
        return "Bearish"
    return "Neutral"


def _classify_entry_trend(e_fast: float, e_mid: float) -> int:
    if not (math.isfinite(e_fast) and math.isfinite(e_mid)):
        return 0
    if e_fast > e_mid:
        return 1
    if e_fast < e_mid:
        return -1
    return 0


def _classify_macd_status(m_line: float, m_sig: float) -> int:
    if not (math.isfinite(m_line) and math.isfinite(m_sig)):
        return 0
    if m_line > m_sig:
        return 1
    if m_line < m_sig:
        return -1
    return 0


def _extract_utc_epoch_seconds(df: pd.DataFrame) -> tuple[np.ndarray, List[str]]:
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


def _parse_target_utc_seconds(target_time: Union[str, int, float, pd.Timestamp]) -> tuple[int, str]:
    """Parse ISO UTC string, pd.Timestamp, or UNIX seconds/ms into (epoch_sec, iso_utc)."""
    if isinstance(target_time, (int, float, np.integer, np.floating)):
        val = int(target_time)
        # Treat magnitudes >= 10^12 as UNIX milliseconds (matching Pine Script `time`)
        sec = val // 1000 if abs(val) >= 10**12 else val
        ts = pd.Timestamp(sec, unit="s", tz="UTC")
    else:
        ts = pd.Timestamp(target_time)
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        else:
            ts = ts.tz_convert("UTC")
        sec = int(ts.timestamp())
    return sec, ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def _finite_round(val: float, digits: int = 4) -> Optional[float]:
    if val is None or not math.isfinite(val):
        return None
    return round(float(val), digits)


@dataclass
class HistoricalInspectionResult:
    """Read-only historical candle & signal snapshot (explicitly distinct from live status)."""

    mode: str
    is_live_status: bool
    source_label: str
    requested_time_utc: str
    bar_found: bool
    signal_status: str  # "BUY", "SELL", or "NO SIGNAL ON SELECTED BAR"
    bar_time_utc: Optional[str]
    bar_index: Optional[int]
    direction: Optional[str]
    entry: Optional[float]
    sl: Optional[float]
    t1: Optional[float]
    t2: Optional[float]
    t3: Optional[float]
    trend_15m: Optional[str]
    trend_1h: Optional[str]
    trend_4h: Optional[str]
    rsi: Optional[float]
    macd_line: Optional[float]
    macd_signal: Optional[float]
    macd_status: Optional[str]
    atr: Optional[float]
    data_ready: bool
    setup_id: Optional[int]
    note: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def inspect_historical_bar(
    df: pd.DataFrame,
    target_time_utc: Union[str, int, float, pd.Timestamp],
    *,
    config: Optional[SmartTrendConfig] = None,
    source_label: Optional[str] = None,
    replay_result: Optional[SignalReplayResult] = None,
) -> HistoricalInspectionResult:
    """Inspect a single historical candle by UTC timestamp without future leakage.

    Matches a candle ONLY if ``bar_open <= target_time_utc < bar_open + entry_seconds``.
    Never snaps across missing-candle gaps and never fabricates missing indicator values.
    """
    cfg = config or SmartTrendConfig()
    target_sec, req_iso = _parse_target_utc_seconds(target_time_utc)

    resolved_source = source_label
    if resolved_source is None:
        if "source" in df.columns and len(df) > 0:
            resolved_source = str(df["source"].iloc[0])
        else:
            resolved_source = "UNKNOWN"

    if len(df) == 0:
        return HistoricalInspectionResult(
            mode="HISTORICAL_INSPECTION",
            is_live_status=False,
            source_label=resolved_source,
            requested_time_utc=req_iso,
            bar_found=False,
            signal_status="NO SIGNAL ON SELECTED BAR",
            bar_time_utc=None,
            bar_index=None,
            direction=None,
            entry=None,
            sl=None,
            t1=None,
            t2=None,
            t3=None,
            trend_15m=None,
            trend_1h=None,
            trend_4h=None,
            rsi=None,
            macd_line=None,
            macd_signal=None,
            macd_status=None,
            atr=None,
            data_ready=False,
            setup_id=None,
            note="Empty dataset: no historical candle matches the requested UTC timestamp.",
        )

    ts_sec, times_utc = _extract_utc_epoch_seconds(df)

    # Locate exact containing bar without snapping across gaps or out-of-range times
    pos = int(np.searchsorted(ts_sec, target_sec, side="right")) - 1
    bar_found = False
    if 0 <= pos < len(ts_sec):
        bar_open = int(ts_sec[pos])
        if bar_open <= target_sec < (bar_open + cfg.entry_seconds):
            bar_found = True

    if not bar_found:
        return HistoricalInspectionResult(
            mode="HISTORICAL_INSPECTION",
            is_live_status=False,
            source_label=resolved_source,
            requested_time_utc=req_iso,
            bar_found=False,
            signal_status="NO SIGNAL ON SELECTED BAR",
            bar_time_utc=None,
            bar_index=None,
            direction=None,
            entry=None,
            sl=None,
            t1=None,
            t2=None,
            t3=None,
            trend_15m=None,
            trend_1h=None,
            trend_4h=None,
            rsi=None,
            macd_line=None,
            macd_signal=None,
            macd_status=None,
            atr=None,
            data_ready=False,
            setup_id=None,
            note="No closed historical candle exists in dataset at requested UTC timestamp (gap or out of range).",
        )

    # Compute exact indicator values strictly up to and including the inspected bar (pos)
    # Using df.iloc[: pos + 1] guarantees by construction that NO future candle beyond `pos`
    # can ever enter any EMA, RSI, MACD, ATR, or resampled 1H/4H calculation.
    sub_ts = ts_sec[: pos + 1]
    opens = df["open"].to_numpy(dtype=np.float64)[: pos + 1]
    highs = df["high"].to_numpy(dtype=np.float64)[: pos + 1]
    lows = df["low"].to_numpy(dtype=np.float64)[: pos + 1]
    closes = df["close"].to_numpy(dtype=np.float64)[: pos + 1]

    config_valid, _, _ = cfg.validate()
    safe_macd_fast = cfg.macd_fast_len if (0 < cfg.macd_fast_len < cfg.macd_slow_len) else 12
    safe_macd_slow = cfg.macd_slow_len if (0 < cfg.macd_fast_len < cfg.macd_slow_len) else 26

    ema_fast = ema_series(closes, cfg.ema_fast_len)
    ema_mid = ema_series(closes, cfg.ema_mid_len)
    ema_slow = ema_series(closes, cfg.ema_slow_len)
    ema_trend = ema_series(closes, cfg.ema_trend_len)
    rsi_arr = rsi_series(closes, cfg.rsi_len)
    macd_line_arr, macd_sig_arr, macd_hist_arr = macd_series(
        closes, safe_macd_fast, safe_macd_slow, cfg.macd_signal_len
    )
    atr_arr = atr_series(highs, lows, closes, cfg.atr_len)

    eff_itf_sec = max(cfg.itf_seconds, cfg.entry_seconds)
    eff_htf_sec = max(cfg.htf_seconds, cfg.entry_seconds)

    htf_df = resample_real_htf_bars(sub_ts, opens, highs, lows, closes, eff_htf_sec)
    htf_closes_raw = htf_df["close"].to_numpy(dtype=np.float64)
    htf_ema_fast = ema_series(htf_closes_raw, cfg.htf_ema_fast_len)
    htf_ema_slow = ema_series(htf_closes_raw, cfg.htf_ema_slow_len)
    htf_aligned = align_confirmed_htf_values(
        sub_ts,
        htf_df["bucket_open"].to_numpy(dtype=np.int64),
        {"c": htf_closes_raw, "f": htf_ema_fast, "s": htf_ema_slow},
        eff_htf_sec,
    )
    a_htf_close, a_htf_fast, a_htf_slow = htf_aligned["c"], htf_aligned["f"], htf_aligned["s"]

    itf_df = resample_real_htf_bars(sub_ts, opens, highs, lows, closes, eff_itf_sec)
    itf_closes_raw = itf_df["close"].to_numpy(dtype=np.float64)
    itf_ema_fast = ema_series(itf_closes_raw, cfg.itf_ema_fast_len)
    itf_ema_slow = ema_series(itf_closes_raw, cfg.itf_ema_slow_len)
    itf_rsi = rsi_series(itf_closes_raw, cfg.rsi_len)
    itf_aligned = align_confirmed_htf_values(
        sub_ts,
        itf_df["bucket_open"].to_numpy(dtype=np.int64),
        {"c": itf_closes_raw, "f": itf_ema_fast, "s": itf_ema_slow, "r": itf_rsi},
        eff_itf_sec,
    )
    a_itf_close, a_itf_fast, a_itf_slow, a_itf_rsi = (
        itf_aligned["c"],
        itf_aligned["f"],
        itf_aligned["s"],
        itf_aligned["r"],
    )

    i = pos
    e9 = float(ema_fast[i])
    e21 = float(ema_mid[i])
    e50 = float(ema_slow[i])
    e200 = float(ema_trend[i])
    rsi_v = float(rsi_arr[i])
    m_line = float(macd_line_arr[i])
    m_sig = float(macd_sig_arr[i])
    m_hist = float(macd_hist_arr[i])
    atr_v = float(atr_arr[i])

    hc = float(a_htf_close[i])
    hf = float(a_htf_fast[i])
    hs = float(a_htf_slow[i])
    ic = float(a_itf_close[i])
    ifast = float(a_itf_fast[i])
    islow = float(a_itf_slow[i])
    irsi = float(a_itf_rsi[i])

    data_ready = (
        math.isfinite(e9)
        and math.isfinite(e21)
        and math.isfinite(e50)
        and math.isfinite(e200)
        and math.isfinite(rsi_v)
        and math.isfinite(m_line)
        and math.isfinite(m_sig)
        and math.isfinite(m_hist)
        and math.isfinite(atr_v)
        and atr_v > 0.0
        and math.isfinite(hc)
        and math.isfinite(hf)
        and math.isfinite(hs)
        and math.isfinite(ic)
        and math.isfinite(ifast)
        and math.isfinite(islow)
        and math.isfinite(irsi)
    )

    trend_15m_state = _classify_entry_trend(e9, e21)
    trend_1h_state = classify_itf_trend(
        ic, ifast, islow, irsi, cfg.itf_rsi_bull_min, cfg.itf_rsi_bear_max, cfg.require_itf_strict_filter
    )
    trend_4h_state = classify_htf_trend(hc, hf, hs, cfg.require_htf_price_filter)
    macd_state = _classify_macd_status(m_line, m_sig)

    # Replay signals strictly up to bar `pos` (or reuse caller's precomputed replay)
    replay = replay_result if replay_result is not None else replay_smarttrend_signals(df.iloc[: pos + 1], config=cfg)
    matching_setup = next((s for s in replay.setups if s.signal_bar_index == pos), None)

    if matching_setup is not None and config_valid:
        return HistoricalInspectionResult(
            mode="HISTORICAL_INSPECTION",
            is_live_status=False,
            source_label=resolved_source,
            requested_time_utc=req_iso,
            bar_found=True,
            signal_status=matching_setup.direction,
            bar_time_utc=times_utc[pos],
            bar_index=pos,
            direction=matching_setup.direction,
            entry=matching_setup.entry_ref_close,
            sl=matching_setup.sl,
            t1=matching_setup.t1,
            t2=matching_setup.t2,
            t3=matching_setup.t3,
            trend_15m=_trend_text(trend_15m_state),
            trend_1h=_trend_text(trend_1h_state),
            trend_4h=_trend_text(trend_4h_state),
            rsi=_finite_round(rsi_v, 2),
            macd_line=_finite_round(m_line, 4),
            macd_signal=_finite_round(m_sig, 4),
            macd_status=_trend_text(macd_state),
            atr=_finite_round(atr_v, 4),
            data_ready=data_ready,
            setup_id=matching_setup.setup_id,
            note=f"Confirmed historical {matching_setup.direction} signal captured at closed bar {times_utc[pos]} (not live status).",
        )

    note = (
        "Closed historical bar found during indicator warm-up; no signal emitted."
        if not data_ready
        else "Closed historical bar found; no BUY or SELL signal fired on this bar."
    )
    return HistoricalInspectionResult(
        mode="HISTORICAL_INSPECTION",
        is_live_status=False,
        source_label=resolved_source,
        requested_time_utc=req_iso,
        bar_found=True,
        signal_status="NO SIGNAL ON SELECTED BAR",
        bar_time_utc=times_utc[pos],
        bar_index=pos,
        direction=None,
        entry=None,
        sl=None,
        t1=None,
        t2=None,
        t3=None,
        trend_15m=_trend_text(trend_15m_state),
        trend_1h=_trend_text(trend_1h_state),
        trend_4h=_trend_text(trend_4h_state),
        rsi=_finite_round(rsi_v, 2),
        macd_line=_finite_round(m_line, 4),
        macd_signal=_finite_round(m_sig, 4),
        macd_status=_trend_text(macd_state),
        atr=_finite_round(atr_v, 4),
        data_ready=data_ready,
        setup_id=None,
        note=note,
    )


def _default_csv_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="TradeMind SmartTrend v1.2 — Read-Only Historical Signal Inspection Lookup."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=_default_csv_path(),
        help="Input 15m OHLCV CSV file (default: data/raw/COINBASE_BTCUSD_15m.csv).",
    )
    parser.add_argument(
        "--time",
        type=str,
        required=True,
        help="Target historical candle UTC timestamp (e.g. '2026-11-18T14:30:00Z').",
    )
    args = parser.parse_args(argv)

    if not args.csv.exists():
        raise FileNotFoundError(f"Input CSV not found: {args.csv}")

    df = pd.read_csv(args.csv)
    result = inspect_historical_bar(df, args.time)
    print(json.dumps(result.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
