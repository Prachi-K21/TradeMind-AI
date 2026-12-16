"""Strict OHLCV data-quality validator for TradeMind AI (Module B1).

Validates 15-minute Bitcoin USD historical candle datasets before any research
backtesting is permitted. Never invents, interpolates, or silently repairs
corrupted price data.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

EXPECTED_INTERVAL_SECONDS: int = 900  # 15 minutes
WARMUP_4H_EMA200_CANDLES: int = 3200  # 200 x 4H = 800h = 33.33 days = 3,200 15m bars
EXPECTED_SOURCE_LABEL: str = "COINBASE:BTC-USD"
REQUIRED_COLUMNS: tuple[str, ...] = (
    "time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "source",
)


@dataclass
class ValidationReport:
    """Structured audit report produced by the Module B1 OHLCV validator."""

    passed_hard_checks: bool
    meets_warmup_requirement: bool
    row_count: int
    start_utc: Optional[str]
    end_utc: Optional[str]
    span_days: float
    post_warmup_candles: int
    post_warmup_days: float
    expected_source: str
    observed_sources: List[str]
    missing_columns: List[str] = field(default_factory=list)
    unparseable_timestamps: int = 0
    unaligned_timestamps: int = 0
    out_of_order_timestamps: int = 0
    duplicate_timestamps: int = 0
    conflicting_duplicate_timestamps: int = 0
    missing_ohlcv_values: int = 0
    non_finite_ohlcv_values: int = 0
    non_positive_prices: int = 0
    negative_volumes: int = 0
    high_low_violations: int = 0
    gap_events: int = 0
    total_missing_candles: int = 0
    max_consecutive_missing_candles: int = 0
    large_open_gaps: int = 0
    suspicious_intrabar_spikes: int = 0
    suspicious_close_jumps: int = 0
    sample_gaps: List[Dict[str, Any]] = field(default_factory=list)
    sample_spikes: List[Dict[str, Any]] = field(default_factory=list)
    sample_open_gaps: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate_ohlcv_dataframe(
    df: pd.DataFrame,
    *,
    expected_source: str = EXPECTED_SOURCE_LABEL,
    interval_seconds: int = EXPECTED_INTERVAL_SECONDS,
    warmup_candles: int = WARMUP_4H_EMA200_CANDLES,
    max_open_gap_pct: float = 0.05,
    max_bar_range_pct: float = 0.20,
    max_close_jump_pct: float = 0.15,
    max_samples: int = 25,
) -> ValidationReport:
    """Validate a 15-minute OHLCV DataFrame against strict quantitative standards."""
    errors: List[str] = []
    warnings: List[str] = []

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        errors.append(f"Missing required columns: {', '.join(missing_cols)}")
        return ValidationReport(
            passed_hard_checks=False,
            meets_warmup_requirement=False,
            row_count=int(len(df)),
            start_utc=None,
            end_utc=None,
            span_days=0.0,
            post_warmup_candles=0,
            post_warmup_days=0.0,
            expected_source=expected_source,
            observed_sources=[],
            missing_columns=missing_cols,
            errors=errors,
            warnings=warnings,
        )

    row_count = int(len(df))
    if row_count == 0:
        errors.append("Dataset is empty (0 rows).")
        return ValidationReport(
            passed_hard_checks=False,
            meets_warmup_requirement=False,
            row_count=0,
            start_utc=None,
            end_utc=None,
            span_days=0.0,
            post_warmup_candles=0,
            post_warmup_days=0.0,
            expected_source=expected_source,
            observed_sources=[],
            errors=errors,
            warnings=warnings,
        )

    work = df.copy()

    # 1. Source provenance verification (never allow silent mislabeling as CRYPTO:BTCUSD)
    source_series = work["source"].fillna("").astype(str).str.strip()
    observed_sources = sorted(source_series.unique().tolist())
    bad_source_count = int((source_series != expected_source).sum())
    if bad_source_count > 0:
        errors.append(
            f"Source provenance mismatch: expected '{expected_source}' for all rows, "
            f"observed {observed_sources} ({bad_source_count} non-matching rows)."
        )

    # 2. UTC timestamp parsing, 900s alignment, monotonicity, duplicates
    parsed_dt = pd.to_datetime(work["time"], utc=True, errors="coerce")
    unparseable = int(parsed_dt.isna().sum())
    if unparseable > 0:
        errors.append(f"Found {unparseable} unparseable UTC timestamps.")

    valid_dt_mask = parsed_dt.notna()
    ts_seconds = pd.Series(index=work.index, dtype="float64")
    if valid_dt_mask.any():
        # Convert datetime64[ns/us/s, UTC] accurately to integer Unix seconds
        ts_ns = parsed_dt.loc[valid_dt_mask].astype("int64")
        unit = str(parsed_dt.dtype)
        if "ns" in unit:
            ts_seconds.loc[valid_dt_mask] = (ts_ns // 10**9).astype("float64")
        elif "us" in unit:
            ts_seconds.loc[valid_dt_mask] = (ts_ns // 10**6).astype("float64")
        elif "ms" in unit:
            ts_seconds.loc[valid_dt_mask] = (ts_ns // 10**3).astype("float64")
        else:
            ts_seconds.loc[valid_dt_mask] = ts_ns.astype("float64")

    valid_ts = ts_seconds.dropna().astype("int64")
    unaligned = int((valid_ts % interval_seconds != 0).sum()) if len(valid_ts) else 0
    if unaligned > 0:
        errors.append(
            f"Found {unaligned} timestamps not aligned to {interval_seconds}-second boundaries."
        )

    out_of_order = int((valid_ts.diff().dropna() < 0).sum()) if len(valid_ts) > 1 else 0
    if out_of_order > 0:
        errors.append(f"Found {out_of_order} out-of-order timestamps (not ascending).")

    duplicate_timestamps = int(valid_ts.duplicated().sum()) if len(valid_ts) else 0
    conflicting_duplicates = 0
    if duplicate_timestamps > 0:
        errors.append(f"Found {duplicate_timestamps} duplicate timestamps.")
        dup_df = work.loc[valid_dt_mask].copy()
        dup_df["_ts"] = valid_ts.values
        dup_only = dup_df[dup_df["_ts"].duplicated(keep=False)]
        if not dup_only.empty:
            nunique = dup_only.groupby("_ts")[["open", "high", "low", "close", "volume"]].nunique(
                dropna=False
            )
            conflicting_duplicates = int((nunique > 1).any(axis=1).sum())
            if conflicting_duplicates > 0:
                errors.append(
                    f"Found {conflicting_duplicates} duplicate timestamps with conflicting OHLCV values."
                )

    # 3. Numeric OHLCV validation
    ohlcv_cols = ["open", "high", "low", "close", "volume"]
    price_cols = ["open", "high", "low", "close"]
    numeric = pd.DataFrame(index=work.index)
    for col in ohlcv_cols:
        numeric[col] = pd.to_numeric(work[col], errors="coerce")

    missing_ohlcv = int(numeric[ohlcv_cols].isna().sum().sum())
    if missing_ohlcv > 0:
        errors.append(f"Found {missing_ohlcv} missing or non-numeric OHLCV cells.")

    finite_mask = np.isfinite(numeric[ohlcv_cols].to_numpy(dtype="float64", na_value=np.nan))
    non_finite = int((~finite_mask & numeric[ohlcv_cols].notna().to_numpy()).sum())
    if non_finite > 0:
        errors.append(f"Found {non_finite} infinite OHLCV values.")

    non_positive_prices = int((numeric[price_cols] <= 0).any(axis=1).sum())
    if non_positive_prices > 0:
        errors.append(f"Found {non_positive_prices} rows with non-positive (<= 0) prices.")

    negative_volumes = int((numeric["volume"] < 0).sum())
    if negative_volumes > 0:
        errors.append(f"Found {negative_volumes} rows with negative volume.")

    # 4. High/Low consistency checks
    finite_price_rows = numeric[price_cols].notna().all(axis=1)
    fp = numeric.loc[finite_price_rows]
    bad_hl = (fp["high"] < fp["low"]) | (fp["high"] < fp[["open", "close"]].max(axis=1)) | (
        fp["low"] > fp[["open", "close"]].min(axis=1)
    )
    high_low_violations = int(bad_hl.sum())
    if high_low_violations > 0:
        errors.append(f"Found {high_low_violations} rows violating OHLC high/low consistency.")

    # 5. Missing-candle gap analysis & price jump / spike audit on sorted unique valid rows
    start_utc: Optional[str] = None
    end_utc: Optional[str] = None
    span_days = 0.0
    gap_events = 0
    total_missing_candles = 0
    max_consecutive_missing = 0
    large_open_gaps = 0
    suspicious_spikes = 0
    suspicious_close_jumps = 0
    sample_gaps: List[Dict[str, Any]] = []
    sample_spikes: List[Dict[str, Any]] = []
    sample_open_gaps: List[Dict[str, Any]] = []

    if len(valid_ts) > 0:
        ordered = work.loc[valid_dt_mask].copy()
        ordered["_ts"] = valid_ts.values
        for col in ohlcv_cols:
            ordered[col] = numeric.loc[valid_dt_mask, col].values
        ordered = ordered.sort_values("_ts").drop_duplicates(subset=["_ts"], keep="last").reset_index(drop=True)

        start_ts_int = int(ordered["_ts"].iloc[0])
        end_ts_int = int(ordered["_ts"].iloc[-1])
        start_utc = pd.to_datetime(start_ts_int, unit="s", utc=True).strftime("%Y-%m-%dT%H:%M:%SZ")
        end_utc = pd.to_datetime(end_ts_int, unit="s", utc=True).strftime("%Y-%m-%dT%H:%M:%SZ")
        span_days = round((end_ts_int - start_ts_int) / 86400.0, 2)

        # Missing candle gaps
        diffs = ordered["_ts"].diff()
        gap_mask = diffs > interval_seconds
        if gap_mask.any():
            gap_indices = ordered.index[gap_mask].tolist()
            gap_events = len(gap_indices)
            missing_counts = ((diffs.loc[gap_mask] // interval_seconds) - 1).astype(int)
            total_missing_candles = int(missing_counts.sum())
            max_consecutive_missing = int(missing_counts.max())
            warnings.append(
                f"Detected {gap_events} missing-candle gap event(s) totaling {total_missing_candles} "
                f"missing 15m candle(s) (largest gap: {max_consecutive_missing} candles / "
                f"{max_consecutive_missing * (interval_seconds // 60)} min)."
            )
            for idx in gap_indices[:max_samples]:
                prev_ts = int(ordered.loc[idx - 1, "_ts"])
                cur_ts = int(ordered.loc[idx, "_ts"])
                miss = int((cur_ts - prev_ts) // interval_seconds - 1)
                sample_gaps.append(
                    {
                        "from_utc": pd.to_datetime(prev_ts, unit="s", utc=True).strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        ),
                        "to_utc": pd.to_datetime(cur_ts, unit="s", utc=True).strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        ),
                        "missing_candles": miss,
                        "duration_minutes": miss * (interval_seconds // 60),
                    }
                )

        # Intrabar range spikes: (high - low) / low > max_bar_range_pct
        valid_pos = (ordered["low"] > 0) & ordered["high"].notna() & ordered["low"].notna()
        bar_range_pct = pd.Series(np.nan, index=ordered.index, dtype="float64")
        bar_range_pct.loc[valid_pos] = (
            ordered.loc[valid_pos, "high"] - ordered.loc[valid_pos, "low"]
        ) / ordered.loc[valid_pos, "low"]
        spike_mask = bar_range_pct > max_bar_range_pct
        suspicious_spikes = int(spike_mask.sum())
        if suspicious_spikes > 0:
            warnings.append(
                f"Detected {suspicious_spikes} candle(s) with intrabar range > {max_bar_range_pct * 100:.1f}%."
            )
            for idx in ordered.index[spike_mask].tolist()[:max_samples]:
                sample_spikes.append(
                    {
                        "time_utc": pd.to_datetime(
                            int(ordered.loc[idx, "_ts"]), unit="s", utc=True
                        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "open": float(ordered.loc[idx, "open"]),
                        "high": float(ordered.loc[idx, "high"]),
                        "low": float(ordered.loc[idx, "low"]),
                        "close": float(ordered.loc[idx, "close"]),
                        "range_pct": round(float(bar_range_pct.loc[idx]) * 100.0, 2),
                    }
                )

        # Consecutive close-to-open price gaps and close-to-close jumps
        prev_close = ordered["close"].shift(1)
        valid_prev = prev_close.notna() & (prev_close > 0) & ordered["open"].notna() & ordered["close"].notna()
        open_gap_pct = pd.Series(np.nan, index=ordered.index, dtype="float64")
        close_jump_pct = pd.Series(np.nan, index=ordered.index, dtype="float64")
        open_gap_pct.loc[valid_prev] = (
            (ordered.loc[valid_prev, "open"] - prev_close.loc[valid_prev]).abs()
            / prev_close.loc[valid_prev]
        )
        close_jump_pct.loc[valid_prev] = (
            (ordered.loc[valid_prev, "close"] - prev_close.loc[valid_prev]).abs()
            / prev_close.loc[valid_prev]
        )

        open_gap_mask = open_gap_pct > max_open_gap_pct
        large_open_gaps = int(open_gap_mask.sum())
        if large_open_gaps > 0:
            warnings.append(
                f"Detected {large_open_gaps} candle(s) with open price gap > {max_open_gap_pct * 100:.1f}% from prior close."
            )
            for idx in ordered.index[open_gap_mask].tolist()[:max_samples]:
                sample_open_gaps.append(
                    {
                        "time_utc": pd.to_datetime(
                            int(ordered.loc[idx, "_ts"]), unit="s", utc=True
                        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "prev_close": float(prev_close.loc[idx]),
                        "open": float(ordered.loc[idx, "open"]),
                        "gap_pct": round(float(open_gap_pct.loc[idx]) * 100.0, 2),
                    }
                )

        close_jump_mask = close_jump_pct > max_close_jump_pct
        suspicious_close_jumps = int(close_jump_mask.sum())
        if suspicious_close_jumps > 0:
            warnings.append(
                f"Detected {suspicious_close_jumps} candle(s) with close-to-close jump > {max_close_jump_pct * 100:.1f}%."
            )

    # 6. Minimum historical coverage for 4H EMA 200 warm-up
    unique_valid_rows = row_count - duplicate_timestamps - unparseable
    meets_warmup = (unique_valid_rows > warmup_candles) and (
        span_days >= (warmup_candles * interval_seconds) / 86400.0
    )
    post_warmup_candles = max(0, unique_valid_rows - warmup_candles)
    post_warmup_days = round((post_warmup_candles * interval_seconds) / 86400.0, 2)
    if not meets_warmup:
        warnings.append(
            f"Insufficient warm-up coverage: need > {warmup_candles} 15m candles "
            f"(~33.33 days for 4H EMA 200), found {unique_valid_rows} valid candles ({span_days} days)."
        )

    passed_hard_checks = len(errors) == 0

    return ValidationReport(
        passed_hard_checks=passed_hard_checks,
        meets_warmup_requirement=meets_warmup,
        row_count=row_count,
        start_utc=start_utc,
        end_utc=end_utc,
        span_days=span_days,
        post_warmup_candles=post_warmup_candles,
        post_warmup_days=post_warmup_days,
        expected_source=expected_source,
        observed_sources=observed_sources,
        missing_columns=missing_cols,
        unparseable_timestamps=unparseable,
        unaligned_timestamps=unaligned,
        out_of_order_timestamps=out_of_order,
        duplicate_timestamps=duplicate_timestamps,
        conflicting_duplicate_timestamps=conflicting_duplicates,
        missing_ohlcv_values=missing_ohlcv,
        non_finite_ohlcv_values=non_finite,
        non_positive_prices=non_positive_prices,
        negative_volumes=negative_volumes,
        high_low_violations=high_low_violations,
        gap_events=gap_events,
        total_missing_candles=total_missing_candles,
        max_consecutive_missing_candles=max_consecutive_missing,
        large_open_gaps=large_open_gaps,
        suspicious_intrabar_spikes=suspicious_spikes,
        suspicious_close_jumps=suspicious_close_jumps,
        sample_gaps=sample_gaps,
        sample_spikes=sample_spikes,
        sample_open_gaps=sample_open_gaps,
        errors=errors,
        warnings=warnings,
    )


def validate_csv_file(
    csv_path: Path,
    *,
    expected_source: str = EXPECTED_SOURCE_LABEL,
    interval_seconds: int = EXPECTED_INTERVAL_SECONDS,
    warmup_candles: int = WARMUP_4H_EMA200_CANDLES,
) -> ValidationReport:
    """Load an OHLCV CSV file from disk and run full validation."""
    if not csv_path.exists():
        raise FileNotFoundError(f"OHLCV CSV file not found: {csv_path}")
    df = pd.read_csv(csv_path)
    return validate_ohlcv_dataframe(
        df,
        expected_source=expected_source,
        interval_seconds=interval_seconds,
        warmup_candles=warmup_candles,
    )


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a downloaded 15-minute Bitcoin USD OHLCV CSV dataset."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=_default_repo_root() / "data" / "raw" / "COINBASE_BTCUSD_15m.csv",
        help="Path to the OHLCV CSV file to validate.",
    )
    parser.add_argument(
        "--expected-source",
        type=str,
        default=EXPECTED_SOURCE_LABEL,
        help="Expected value of the 'source' provenance column (default: COINBASE:BTC-USD).",
    )
    parser.add_argument(
        "--update-meta",
        type=Path,
        default=None,
        help="Optional path to provenance .meta.json file to update with validation results.",
    )
    args = parser.parse_args(argv)

    report = validate_csv_file(args.csv, expected_source=args.expected_source)

    if args.update_meta is not None and args.update_meta.exists():
        meta = json.loads(args.update_meta.read_text(encoding="utf-8"))
        meta["validation"] = report.to_dict()
        args.update_meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(json.dumps(report.to_dict(), indent=2))
    return 0 if report.passed_hard_checks else 1


if __name__ == "__main__":
    sys.exit(main())
