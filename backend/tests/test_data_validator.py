"""Unit tests for Module B1: OHLCV data validator and Coinbase 15m downloader."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest

from data.downloader import download_coinbase_btcusd_15m
from data.validator import (
    EXPECTED_SOURCE_LABEL,
    WARMUP_4H_EMA200_CANDLES,
    validate_csv_file,
    validate_ohlcv_dataframe,
)


def _make_clean_df(n_rows: int = 50, start_ts: int = 1704067200, price: float = 42000.0) -> pd.DataFrame:
    timestamps = [start_ts + i * 900 for i in range(n_rows)]
    times = [
        datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for ts in timestamps
    ]
    return pd.DataFrame(
        {
            "time": times,
            "open": [price] * n_rows,
            "high": [price + 100.0] * n_rows,
            "low": [price - 100.0] * n_rows,
            "close": [price + 20.0] * n_rows,
            "volume": [12.5] * n_rows,
            "source": [EXPECTED_SOURCE_LABEL] * n_rows,
        }
    )


def test_clean_dataset_passes_hard_checks_and_warmup() -> None:
    df = _make_clean_df(n_rows=WARMUP_4H_EMA200_CANDLES + 100)
    report = validate_ohlcv_dataframe(df)

    assert report.passed_hard_checks is True
    assert report.meets_warmup_requirement is True
    assert report.row_count == WARMUP_4H_EMA200_CANDLES + 100
    assert report.post_warmup_candles == 100
    assert report.gap_events == 0
    assert report.total_missing_candles == 0
    assert report.errors == []
    assert report.warnings == []


def test_insufficient_warmup_flags_warning_not_hard_error() -> None:
    df = _make_clean_df(n_rows=200)
    report = validate_ohlcv_dataframe(df)

    assert report.passed_hard_checks is True
    assert report.meets_warmup_requirement is False
    assert report.post_warmup_candles == 0
    assert any("warm-up" in w.lower() for w in report.warnings)


def test_detects_missing_candles_and_gap_duration() -> None:
    df = _make_clean_df(n_rows=20)
    # Remove rows 5, 6, 7 -> 3 consecutive missing 15m candles (45 min gap)
    df_gapped = df.drop(index=[5, 6, 7]).reset_index(drop=True)
    report = validate_ohlcv_dataframe(df_gapped)

    assert report.passed_hard_checks is True
    assert report.gap_events == 1
    assert report.total_missing_candles == 3
    assert report.max_consecutive_missing_candles == 3
    assert len(report.sample_gaps) == 1
    assert report.sample_gaps[0]["missing_candles"] == 3
    assert report.sample_gaps[0]["duration_minutes"] == 45


def test_detects_duplicate_and_conflicting_timestamps() -> None:
    df = _make_clean_df(n_rows=10)
    dup_row = df.iloc[[3]].copy()
    dup_row["close"] = 99999.0  # Conflicting close price on identical timestamp
    df_dup = pd.concat([df.iloc[:4], dup_row, df.iloc[4:]], ignore_index=True)

    report = validate_ohlcv_dataframe(df_dup)
    assert report.passed_hard_checks is False
    assert report.duplicate_timestamps == 1
    assert report.conflicting_duplicate_timestamps == 1


def test_detects_unaligned_900s_timestamps_and_out_of_order() -> None:
    df = _make_clean_df(n_rows=10)
    df.loc[2, "time"] = "2024-01-01T00:35:00Z"  # Not on 15m (900s) grid
    # Swap rows 6 and 7 to make timestamps non-monotonic
    df.iloc[[6, 7]] = df.iloc[[7, 6]].values

    report = validate_ohlcv_dataframe(df)
    assert report.passed_hard_checks is False
    assert report.unaligned_timestamps == 1
    assert report.out_of_order_timestamps >= 1


def test_detects_missing_invalid_non_positive_and_high_low_violations() -> None:
    df = _make_clean_df(n_rows=12)
    df.loc[1, "open"] = np.nan
    df.loc[2, "close"] = 0.0
    df.loc[3, "low"] = -50.0
    df.loc[4, "volume"] = -1.0
    # High/low violation: high < max(open, close)
    df.loc[5, "high"] = 41950.0
    # High/low violation: low > min(open, close)
    df.loc[6, "low"] = 42050.0

    report = validate_ohlcv_dataframe(df)
    assert report.passed_hard_checks is False
    assert report.missing_ohlcv_values == 1
    assert report.non_positive_prices >= 2
    assert report.negative_volumes == 1
    assert report.high_low_violations >= 2


def test_detects_large_price_gaps_and_suspicious_spikes() -> None:
    df = _make_clean_df(n_rows=15, price=50000.0)
    # Row 5: huge intrabar range > 20% ((65000 - 48000) / 48000 = 35.4%)
    df.loc[5, "low"] = 48000.0
    df.loc[5, "high"] = 65000.0
    # Row 9: large open gap > 5% and close jump > 15% from prior close (50020 -> 60000)
    df.loc[9, "open"] = 60000.0
    df.loc[9, "high"] = 60500.0
    df.loc[9, "low"] = 59500.0
    df.loc[9, "close"] = 60200.0

    report = validate_ohlcv_dataframe(df)
    assert report.passed_hard_checks is True
    assert report.suspicious_intrabar_spikes >= 1
    assert report.large_open_gaps >= 1
    assert report.suspicious_close_jumps >= 1
    assert len(report.sample_spikes) >= 1
    assert len(report.sample_open_gaps) >= 1


def test_rejects_mislabeled_source_provenance() -> None:
    df = _make_clean_df(n_rows=10)
    # Never allow Coinbase data to be silently labeled as CRYPTO:BTCUSD
    df["source"] = "CRYPTO:BTCUSD"

    report = validate_ohlcv_dataframe(df, expected_source=EXPECTED_SOURCE_LABEL)
    assert report.passed_hard_checks is False
    assert any("provenance" in err.lower() for err in report.errors)


def test_validate_csv_file_roundtrip(tmp_path: Path) -> None:
    df = _make_clean_df(n_rows=20)
    csv_file = tmp_path / "COINBASE_BTCUSD_15m.csv"
    df.to_csv(csv_file, index=False)

    report = validate_csv_file(csv_file)
    assert report.passed_hard_checks is True
    assert report.row_count == 20


def test_downloader_pagination_retry_dedup_and_provenance(tmp_path: Path) -> None:
    # End time is 2024-01-10T00:07:30Z -> current forming bar starts at 00:00:00Z,
    # so last closed bar opens at 2024-01-09T23:45:00Z (1704843900).
    fixed_end = datetime(2024, 1, 10, 0, 7, 30, tzinfo=timezone.utc)
    current_open_ts = 1704844800  # 2024-01-10T00:00:00Z (incomplete -> must be excluded)
    call_counter = {"n": 0}

    def mock_handler(request: httpx.Request) -> httpx.Response:
        call_counter["n"] += 1
        # Simulate transient 429 rate-limit response on the very first call
        if call_counter["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})

        start = int(request.url.params["start"])
        end = int(request.url.params["end"])
        candles = []
        ts = end
        # Deliberately include an incomplete bar on the last window to test exclusion
        if end + 900 == current_open_ts:
            candles.append(
                {
                    "start": str(current_open_ts),
                    "open": "46000.0",
                    "high": "46100.0",
                    "low": "45900.0",
                    "close": "46050.0",
                    "volume": "5.0",
                }
            )
        while ts >= start:
            candles.append(
                {
                    "start": str(ts),
                    "open": "45000.0",
                    "high": "45100.0",
                    "low": "44900.0",
                    "close": "45050.0",
                    "volume": "10.0",
                }
            )
            ts -= 900
        return httpx.Response(200, json={"candles": candles})

    transport = httpx.MockTransport(mock_handler)
    csv_out = tmp_path / "COINBASE_BTCUSD_15m.csv"
    meta_out = tmp_path / "COINBASE_BTCUSD_15m.meta.json"

    with httpx.Client(transport=transport) as client:
        result = download_coinbase_btcusd_15m(
            days=5,  # Spans 2 paginated chunks (5 * 96 = 480 > 300)
            output_csv=csv_out,
            output_meta=meta_out,
            request_delay=0.0,
            base_backoff=0.0,
            end_utc=fixed_end,
            http_client=client,
            show_progress=False,
        )

    assert result.requests_made == 2
    assert result.retries_triggered == 1
    assert result.validation.passed_hard_checks is True
    assert result.validation.duplicate_timestamps == 0
    assert result.validation.gap_events == 0
    assert result.end_utc == "2024-01-09T23:45:00Z"  # Incomplete bar excluded

    saved_df = pd.read_csv(csv_out)
    assert set(saved_df["source"].unique()) == {"COINBASE:BTC-USD"}
    assert "2024-01-10T00:00:00Z" not in set(saved_df["time"])

    saved_meta = json.loads(meta_out.read_text(encoding="utf-8"))
    assert saved_meta["source_label"] == "COINBASE:BTC-USD"
    assert saved_meta["is_exact_tradingview_crypto_btcusd"] is False


def test_downloader_raises_on_persistent_network_failure(tmp_path: Path) -> None:
    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("simulated network outage")

    transport = httpx.MockTransport(failing_handler)
    csv_out = tmp_path / "COINBASE_BTCUSD_15m.csv"
    meta_out = tmp_path / "COINBASE_BTCUSD_15m.meta.json"

    with httpx.Client(transport=transport) as client:
        with pytest.raises(RuntimeError, match="Failed to fetch Coinbase candles"):
            download_coinbase_btcusd_15m(
                days=1,
                output_csv=csv_out,
                output_meta=meta_out,
                request_delay=0.0,
                max_retries=2,
                base_backoff=0.0,
                http_client=client,
                show_progress=False,
            )

    assert not csv_out.exists()
    assert not meta_out.exists()
