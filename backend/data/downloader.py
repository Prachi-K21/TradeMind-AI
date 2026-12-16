"""Coinbase BTC-USD public 15-minute historical OHLCV downloader (Module B1).

Uses the official unauthenticated Coinbase Advanced Trade Public Market Data
endpoint:
    GET https://api.coinbase.com/api/v3/brokerage/market/products/BTC-USD/candles

Always labels rows explicitly as ``COINBASE:BTC-USD`` and records provenance
metadata clarifying that Coinbase spot data is NOT identical to TradingView's
proprietary ``CRYPTO:BTCUSD`` composite index.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional

import httpx
import pandas as pd

from data.validator import (
    EXPECTED_INTERVAL_SECONDS,
    EXPECTED_SOURCE_LABEL,
    ValidationReport,
    validate_ohlcv_dataframe,
)

COINBASE_CANDLES_URL: str = (
    "https://api.coinbase.com/api/v3/brokerage/market/products/BTC-USD/candles"
)
COINBASE_GRANULARITY: str = "FIFTEEN_MINUTE"
CANDLES_PER_REQUEST: int = 300  # Safe below Coinbase's 300-350 per-request cap
DEFAULT_HISTORY_DAYS: int = 730  # 2 full years (~70,080 closed 15m candles)


@dataclass
class DownloadResult:
    """Outcome summary returned by ``download_coinbase_btcusd_15m``."""

    csv_path: Path
    meta_path: Path
    row_count: int
    start_utc: Optional[str]
    end_utc: Optional[str]
    requests_made: int
    retries_triggered: int
    empty_chunks: int
    validation: ValidationReport


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _floor_to_interval(unix_ts: int, interval_seconds: int = EXPECTED_INTERVAL_SECONDS) -> int:
    return unix_ts - (unix_ts % interval_seconds)


def _request_chunk_with_retries(
    client: httpx.Client,
    *,
    start_ts: int,
    end_ts: int,
    max_retries: int,
    base_backoff: float,
) -> tuple[List[Dict[str, Any]], int]:
    """Fetch a single paginated window from Coinbase with exponential backoff."""
    params = {
        "start": str(start_ts),
        "end": str(end_ts),
        "granularity": COINBASE_GRANULARITY,
    }
    retries_used = 0
    last_error: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        try:
            response = client.get(COINBASE_CANDLES_URL, params=params)
            if response.status_code == 429 or response.status_code >= 500:
                retry_after_hdr = response.headers.get("Retry-After")
                wait_s = (
                    float(retry_after_hdr)
                    if retry_after_hdr and retry_after_hdr.replace(".", "", 1).isdigit()
                    else base_backoff * (2**attempt)
                )
                if attempt < max_retries:
                    retries_used += 1
                    time.sleep(min(wait_s, 30.0))
                    continue
                response.raise_for_status()

            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or "candles" not in payload:
                raise ValueError(f"Unexpected Coinbase response schema: keys={list(payload) if isinstance(payload, dict) else type(payload)}")
            candles = payload.get("candles") or []
            if not isinstance(candles, list):
                raise ValueError(f"Expected 'candles' list, got {type(candles)}")
            return candles, retries_used
        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError, ValueError) as exc:
            last_error = exc
            # Do not retry permanent 4xx client errors (other than 429 handled above)
            if isinstance(exc, httpx.HTTPStatusError) and 400 <= exc.response.status_code < 500 and exc.response.status_code != 429:
                raise
            if attempt < max_retries:
                retries_used += 1
                time.sleep(min(base_backoff * (2**attempt), 30.0))
                continue
            raise RuntimeError(
                f"Failed to fetch Coinbase candles for window [{start_ts}, {end_ts}] "
                f"after {max_retries + 1} attempts: {last_error}"
            ) from exc

    raise RuntimeError(f"Unexpected retry exhaustion for [{start_ts}, {end_ts}]: {last_error}")


def download_coinbase_btcusd_15m(
    *,
    days: int = DEFAULT_HISTORY_DAYS,
    output_csv: Optional[Path] = None,
    output_meta: Optional[Path] = None,
    request_delay: float = 0.12,
    max_retries: int = 5,
    base_backoff: float = 1.0,
    timeout_seconds: float = 20.0,
    end_utc: Optional[datetime] = None,
    http_client: Optional[httpx.Client] = None,
    show_progress: bool = True,
) -> DownloadResult:
    """Download historical closed 15m Coinbase BTC-USD candles, validate, and save."""
    if days <= 0:
        raise ValueError("days must be a positive integer.")

    repo_root = _default_repo_root()
    csv_path = output_csv or (repo_root / "data" / "raw" / "COINBASE_BTCUSD_15m.csv")
    meta_path = output_meta or (repo_root / "data" / "raw" / "COINBASE_BTCUSD_15m.meta.json")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.parent.mkdir(parents=True, exist_ok=True)

    now_utc = (end_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    # Exclude the currently forming 15-minute candle so every stored bar is confirmed closed
    current_open_ts = _floor_to_interval(int(now_utc.timestamp()), EXPECTED_INTERVAL_SECONDS)
    last_closed_open_ts = current_open_ts - EXPECTED_INTERVAL_SECONDS
    start_ts = last_closed_open_ts - (days * 86400)
    start_ts = _floor_to_interval(start_ts, EXPECTED_INTERVAL_SECONDS)

    chunk_span = CANDLES_PER_REQUEST * EXPECTED_INTERVAL_SECONDS
    windows: List[tuple[int, int]] = []
    cursor = start_ts
    while cursor <= last_closed_open_ts:
        # Inclusive chunk end capped at last_closed_open_ts
        chunk_end = min(cursor + chunk_span - EXPECTED_INTERVAL_SECONDS, last_closed_open_ts)
        windows.append((cursor, chunk_end))
        cursor = chunk_end + EXPECTED_INTERVAL_SECONDS

    own_client = http_client is None
    client = http_client or httpx.Client(
        timeout=httpx.Timeout(timeout_seconds),
        headers={
            "Accept": "application/json",
            "User-Agent": "TradeMind-AI-Research/1.0",
        },
        follow_redirects=True,
    )

    raw_rows: List[Dict[str, Any]] = []
    requests_made = 0
    retries_triggered = 0
    empty_chunks = 0

    try:
        total_chunks = len(windows)
        for idx, (win_start, win_end) in enumerate(windows, start=1):
            candles, retries_used = _request_chunk_with_retries(
                client,
                start_ts=win_start,
                end_ts=win_end,
                max_retries=max_retries,
                base_backoff=base_backoff,
            )
            requests_made += 1
            retries_triggered += retries_used

            if not candles:
                empty_chunks += 1
            else:
                for item in candles:
                    candle_ts = int(item["start"])
                    # Guard strictly against any incomplete bar or out-of-range candle
                    if candle_ts >= current_open_ts:
                        continue
                    raw_rows.append(
                        {
                            "_ts": candle_ts,
                            "open": float(item["open"]),
                            "high": float(item["high"]),
                            "low": float(item["low"]),
                            "close": float(item["close"]),
                            "volume": float(item["volume"]),
                        }
                    )

            if show_progress and (idx == 1 or idx % 25 == 0 or idx == total_chunks):
                print(
                    f"[Coinbase BTC-USD 15m] Chunk {idx}/{total_chunks} "
                    f"(candles collected so far: {len(raw_rows)})",
                    flush=True,
                )

            if request_delay > 0 and idx < total_chunks:
                time.sleep(request_delay)
    finally:
        if own_client:
            client.close()

    if not raw_rows:
        raise RuntimeError(
            "Coinbase API returned 0 closed candles across all requested windows. "
            "No CSV file was written."
        )

    df = pd.DataFrame(raw_rows)
    df = df.sort_values("_ts").drop_duplicates(subset=["_ts"], keep="last").reset_index(drop=True)
    df["time"] = pd.to_datetime(df["_ts"], unit="s", utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df["source"] = EXPECTED_SOURCE_LABEL
    out_df = df[["time", "open", "high", "low", "close", "volume", "source"]].copy()

    validation = validate_ohlcv_dataframe(out_df, expected_source=EXPECTED_SOURCE_LABEL)

    # Write dataset and explicit provenance sidecar
    out_df.to_csv(csv_path, index=False)

    metadata: Dict[str, Any] = {
        "module": "TradeMind AI - Module B1 (Free Historical Data Downloader & Validator)",
        "source_label": EXPECTED_SOURCE_LABEL,
        "exchange": "Coinbase",
        "product_id": "BTC-USD",
        "quote_currency": "USD",
        "market_type": "spot",
        "tradingview_matching_symbol": "COINBASE:BTCUSD",
        "is_exact_tradingview_crypto_btcusd": False,
        "provenance_note": (
            "Downloaded from the public Coinbase Advanced Trade market API (BTC-USD spot). "
            "Explicitly labeled COINBASE:BTC-USD and NOT substituted as exact TradingView "
            "CRYPTO:BTCUSD composite index data."
        ),
        "endpoint": COINBASE_CANDLES_URL,
        "granularity": COINBASE_GRANULARITY,
        "interval_seconds": EXPECTED_INTERVAL_SECONDS,
        "timezone": "UTC",
        "closed_candles_only": True,
        "downloaded_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "requested_days": days,
        "requested_start_utc": datetime.fromtimestamp(start_ts, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "requested_end_utc": datetime.fromtimestamp(last_closed_open_ts, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "requests_made": requests_made,
        "retries_triggered": retries_triggered,
        "empty_chunks": empty_chunks,
        "output_csv": str(csv_path),
        "validation": validation.to_dict(),
    }
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return DownloadResult(
        csv_path=csv_path,
        meta_path=meta_path,
        row_count=int(len(out_df)),
        start_utc=validation.start_utc,
        end_utc=validation.end_utc,
        requests_made=requests_made,
        retries_triggered=retries_triggered,
        empty_chunks=empty_chunks,
        validation=validation,
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download and validate historical 15m Coinbase BTC-USD OHLCV data."
    )
    parser.add_argument(
        "--days",
        type=int,
        default=DEFAULT_HISTORY_DAYS,
        help=f"Number of historical days to fetch (default: {DEFAULT_HISTORY_DAYS}).",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=None,
        help="Optional output CSV path (default: data/raw/COINBASE_BTCUSD_15m.csv).",
    )
    parser.add_argument(
        "--output-meta",
        type=Path,
        default=None,
        help="Optional output metadata JSON path (default: data/raw/COINBASE_BTCUSD_15m.meta.json).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.12,
        help="Seconds to pause between paginated API requests (default: 0.12).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=5,
        help="Maximum retry attempts per chunk on 429/5xx/network errors (default: 5).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress per-chunk progress updates.",
    )
    args = parser.parse_args(argv)

    result = download_coinbase_btcusd_15m(
        days=args.days,
        output_csv=args.output_csv,
        output_meta=args.output_meta,
        request_delay=args.delay,
        max_retries=args.max_retries,
        show_progress=not args.quiet,
    )

    summary = {
        "csv_path": str(result.csv_path),
        "meta_path": str(result.meta_path),
        "row_count": result.row_count,
        "start_utc": result.start_utc,
        "end_utc": result.end_utc,
        "requests_made": result.requests_made,
        "retries_triggered": result.retries_triggered,
        "empty_chunks": result.empty_chunks,
        "passed_hard_checks": result.validation.passed_hard_checks,
        "meets_warmup_requirement": result.validation.meets_warmup_requirement,
        "gap_events": result.validation.gap_events,
        "total_missing_candles": result.validation.total_missing_candles,
        "warnings": result.validation.warnings,
        "errors": result.validation.errors,
    }
    print(json.dumps(summary, indent=2))
    return 0 if result.validation.passed_hard_checks else 1


if __name__ == "__main__":
    sys.exit(main())
