"""Module B3: Stratified TradingView vs. Python Signal Parity Verification Utilities.

Extracts a representative 20-signal sample (10 BUY + 10 SELL across distinct
historical periods, including signals inside TradingView Free's ~52-day 15m
bar window) and builds blank comparison templates without fabricating any
TradingView verification results.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

TV_FREE_LOOKBACK_DAYS: int = 52  # ~5,000 15m candles on TradingView Free plan


def _trend_label(val: int) -> str:
    if val == 1:
        return "Bullish"
    if val == -1:
        return "Bearish"
    return "Neutral"


def _select_stratified_indices(
    sub_df: pd.DataFrame,
    *,
    count: int = 10,
    recent_free_count: int = 3,
    free_cutoff_utc: pd.Timestamp,
) -> List[int]:
    """Select ``count`` representative rows spanning early-to-recent historical periods.

    Guarantees up to ``recent_free_count`` rows inside TradingView Free's ~52-day
    lookback window (when available) plus evenly stratified rows across earlier
    historical periods so warm-up, mid-history, and recent regimes are all covered.
    """
    if len(sub_df) <= count:
        return sub_df.index.tolist()

    times = pd.to_datetime(sub_df["signal_time_utc"], utc=True)
    in_free = sub_df.loc[times >= free_cutoff_utc]
    earlier = sub_df.loc[times < free_cutoff_utc]

    chosen: List[int] = []

    # 1. Pick evenly spaced recent signals inside TradingView Free window
    n_recent = min(recent_free_count, len(in_free), count)
    if n_recent > 0:
        pos = np.linspace(0, len(in_free) - 1, num=n_recent, dtype=int)
        for p in pos:
            idx = int(in_free.index[p])
            if idx not in chosen:
                chosen.append(idx)

    # 2. Fill remaining slots evenly across earlier historical periods
    remaining = count - len(chosen)
    if remaining > 0 and len(earlier) > 0:
        n_early = min(remaining, len(earlier))
        pos = np.linspace(0, len(earlier) - 1, num=n_early, dtype=int)
        for p in pos:
            idx = int(earlier.index[p])
            if idx not in chosen:
                chosen.append(idx)

    # 3. Fallback if still short (e.g., all signals fell in one bucket)
    if len(chosen) < count:
        for idx in sub_df.index.tolist():
            if idx not in chosen:
                chosen.append(idx)
            if len(chosen) == count:
                break

    return sorted(chosen)


def extract_stratified_parity_sample(
    signals_df: pd.DataFrame,
    *,
    buy_count: int = 10,
    sell_count: int = 10,
    recent_free_per_dir: int = 3,
    tv_symbol: str = "COINBASE:BTCUSD",
) -> List[Dict[str, Any]]:
    """Extract 10 BUY + 10 SELL representative historical signals across periods."""
    if signals_df.empty:
        return []

    df = signals_df.sort_values("signal_bar_index").reset_index(drop=True)
    times = pd.to_datetime(df["signal_time_utc"], utc=True)
    max_time = times.max()
    free_cutoff = max_time - pd.Timedelta(days=TV_FREE_LOOKBACK_DAYS)

    buys = df[df["direction"] == "BUY"]
    sells = df[df["direction"] == "SELL"]

    buy_idx = _select_stratified_indices(
        buys, count=buy_count, recent_free_count=recent_free_per_dir, free_cutoff_utc=free_cutoff
    )
    sell_idx = _select_stratified_indices(
        sells, count=sell_count, recent_free_count=recent_free_per_dir, free_cutoff_utc=free_cutoff
    )

    selected = df.loc[sorted(buy_idx + sell_idx)].copy()
    records: List[Dict[str, Any]] = []

    for _, row in selected.iterrows():
        sig_ts = pd.to_datetime(row["signal_time_utc"], utc=True)
        close_ts = (sig_ts + pd.Timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        in_free_window = bool(sig_ts >= free_cutoff)

        direction = str(row["direction"])
        # On a confirmed BUY EMA 9/21 crossover, 15M EMA9 > EMA21 (Bullish); inverse for SELL
        trend_15m = "Bullish" if direction == "BUY" else "Bearish"
        trend_1h = _trend_label(int(row["itf_trend"]))
        trend_4h = _trend_label(int(row["htf_trend"]))

        macd_l = float(row["macd_line_at_signal"])
        macd_s = float(row["macd_signal_at_signal"])
        macd_hist = round(macd_l - macd_s, 6)
        macd_status = "Bullish (MACD > Sig)" if macd_l > macd_s else ("Bearish (MACD < Sig)" if macd_l < macd_s else "Neutral")

        exit_time = row.get("exit_time_utc")
        exit_time_str = None if pd.isna(exit_time) else str(exit_time)

        records.append(
            {
                "setup_id": int(row["setup_id"]),
                "period_ym": str(row["signal_time_utc"])[:7],
                "signal_time_utc": str(row["signal_time_utc"]),
                "candle_close_utc": close_ts,
                "direction": direction,
                "entry_ref_close": round(float(row["entry_ref_close"]), 2),
                "sl": round(float(row["sl"]), 2),
                "t1": round(float(row["t1"]), 2),
                "t2": round(float(row["t2"]), 2),
                "t3": round(float(row["t3"]), 2),
                "risk_dist": round(float(row["risk_dist"]), 2),
                "trend_15m": trend_15m,
                "trend_1h": trend_1h,
                "trend_4h": trend_4h,
                "rsi_14": round(float(row["rsi_at_signal"]), 2),
                "macd_line": round(macd_l, 2),
                "macd_signal": round(macd_s, 2),
                "macd_hist": round(macd_hist, 2),
                "macd_status": macd_status,
                "atr_14": round(float(row["atr_at_signal"]), 2),
                "outcome_status": str(row["outcome_status"]),
                "exit_time_utc": exit_time_str,
                "bars_held": int(row["bars_held"]),
                "data_gap_affected": bool(row["data_gap_affected"]),
                "tv_symbol_for_parity": tv_symbol,
                "in_tv_free_52d_window": in_free_window,
                # Unverified manual TradingView comparison fields (never fabricated)
                "tv_signal": "",
                "tv_entry": "",
                "tv_sl": "",
                "tv_t1": "",
                "tv_t2": "",
                "tv_t3": "",
                "entry_diff": "",
                "sl_diff": "",
                "t1_diff": "",
                "t2_diff": "",
                "t3_diff": "",
                "parity_status": "UNVERIFIED",
                "tv_notes": "",
            }
        )

    return records


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract stratified 20-signal (10 BUY + 10 SELL) TradingView parity sample."
    )
    parser.add_argument(
        "--signals-csv",
        type=Path,
        default=_default_repo_root() / "data" / "processed" / "smarttrend_signals_log.csv",
        help="Input signals log CSV generated by backtesting.engine.",
    )
    parser.add_argument(
        "--out-json",
        type=Path,
        default=_default_repo_root() / "data" / "processed" / "smarttrend_parity_sample.json",
        help="Output parity sample JSON path.",
    )
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=_default_repo_root() / "data" / "processed" / "smarttrend_parity_template.csv",
        help="Output parity comparison template CSV path.",
    )
    args = parser.parse_args(argv)

    if not args.signals_csv.exists():
        raise FileNotFoundError(f"Signals CSV not found: {args.signals_csv}")

    signals_df = pd.read_csv(args.signals_csv)
    sample = extract_stratified_parity_sample(signals_df)

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(sample, indent=2), encoding="utf-8")
    pd.DataFrame(sample).to_csv(args.out_csv, index=False)

    print(
        json.dumps(
            {
                "total_selected": len(sample),
                "buy_selected": sum(1 for r in sample if r["direction"] == "BUY"),
                "sell_selected": sum(1 for r in sample if r["direction"] == "SELL"),
                "in_tv_free_window": sum(1 for r in sample if r["in_tv_free_52d_window"]),
                "distinct_months": sorted({r["period_ym"] for r in sample}),
                "out_json": str(args.out_json),
                "out_csv": str(args.out_csv),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
