"""Unit and integration tests for Module B6 Historical Signal Inspector API.

Covers:
- Exact timestamp lookup (and strict rejection of nearest-signal snapping)
- BUY and SELL results with Entry, SL, T1, T2, T3, 15M/1H/4H trends, RSI, MACD
- No signal at timestamp (explicit NO_SIGNAL)
- Invalid timestamp, unsupported symbol, and unsupported timeframe
- Missing historical data (missing gap candle, out-of-range timestamp, missing CSV)
- Zero future-data leakage under wild future price mutation
- Real Coinbase dataset & parity-samples endpoint verification
"""

from __future__ import annotations

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
import app.routes.signals as signals_route
from app.services.historical_signal_service import clear_historical_cache
from backtesting.signal_engine import replay_smarttrend_signals

client = TestClient(app)
COINBASE_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


def _make_directional_df(direction: str) -> pd.DataFrame:
    n = 3400
    t0 = pd.Timestamp("2025-01-01T00:00:00Z")
    times = [t0 + pd.Timedelta(minutes=15 * i) for i in range(n)]
    closes = np.empty(n, dtype=np.float64)

    if direction == "BUY":
        price = 50_000.0
        for i in range(n):
            if i < 3300:
                price += 12.0 + (4.0 if i % 2 == 0 else -2.0)
            elif i < 3320:
                price -= 85.0
            else:
                price += 110.0
            closes[i] = price
    else:
        price = 120_000.0
        for i in range(n):
            if i < 3300:
                price -= 12.0 + (4.0 if i % 2 == 0 else -2.0)
            elif i < 3320:
                price += 85.0
            else:
                price -= 110.0
            closes[i] = price

    opens = np.concatenate([[closes[0]], closes[:-1]])
    highs = np.maximum(opens, closes) + 45.0
    lows = np.minimum(opens, closes) - 45.0
    vols = np.full(n, 25.0, dtype=np.float64)
    return pd.DataFrame(
        {
            "time": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in times],
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": vols,
            "source": "COINBASE:BTC-USD",
        }
    )


def test_historical_api_exact_timestamp_buy_and_no_nearest_snapping(tmp_path: Path, monkeypatch) -> None:
    df = _make_directional_df("BUY")
    csv_file = tmp_path / "synthetic_buy.csv"
    df.to_csv(csv_file, index=False)

    replay = replay_smarttrend_signals(df)
    target = next(s for s in replay.setups if s.direction == "BUY")

    clear_historical_cache()
    monkeypatch.setattr(signals_route, "get_historical_csv_path", lambda: csv_file)

    # 1. Exact timestamp returns exact BUY signal
    resp = client.get(
        "/api/signals/historical",
        params={"symbol": "COINBASE:BTCUSD", "timeframe": "15m", "timestamp": target.signal_time_utc},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "HISTORICAL_INSPECTION"
    assert body["is_live_status"] is False
    assert body["status"] == "SIGNAL_FOUND"
    assert body["candle_found"] is True
    assert body["direction"] == "BUY"
    assert body["signal_timestamp_utc"] == target.signal_time_utc
    assert body["entry"] == target.entry_ref_close
    assert body["stop_loss"] == target.sl
    assert body["t1"] == target.t1
    assert body["t2"] == target.t2
    assert body["t3"] == target.t3
    assert body["trends"]["trend_15m"] == "Bullish"
    assert body["trends"]["trend_1h"] == "Bullish"
    assert body["trends"]["trend_4h"] == "Bullish"
    assert body["indicators"]["rsi_14"] > 50.0
    assert body["indicators"]["macd_line"] > body["indicators"]["macd_signal"]
    assert body["verification_status"] == "UNVERIFIED"
    assert body["source_dataset"]["is_exact_tradingview_crypto_btcusd"] is False
    assert len(body["data_limitations"]) >= 3

    # 2. Non-15m timestamp (+7m) MUST return NO_SIGNAL and NEVER snap to nearest signal
    off_grid_ts = (pd.Timestamp(target.signal_time_utc) + pd.Timedelta(minutes=7)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    resp_off = client.get(
        "/api/signals/historical",
        params={"symbol": "COINBASE:BTCUSD", "timeframe": "15m", "timestamp": off_grid_ts},
    )
    assert resp_off.status_code == 200
    off_body = resp_off.json()
    assert off_body["status"] == "NO_SIGNAL"
    assert off_body["candle_found"] is False
    assert off_body["direction"] is None
    assert off_body["entry"] is None


def test_historical_api_sell_signal_and_no_signal_on_non_trigger_bar(tmp_path: Path, monkeypatch) -> None:
    df = _make_directional_df("SELL")
    csv_file = tmp_path / "synthetic_sell.csv"
    df.to_csv(csv_file, index=False)

    replay = replay_smarttrend_signals(df)
    target = next(s for s in replay.setups if s.direction == "SELL")

    clear_historical_cache()
    monkeypatch.setattr(signals_route, "get_historical_csv_path", lambda: csv_file)

    # Exact SELL signal
    resp = client.get(
        "/api/signals/historical",
        params={"timestamp": target.signal_time_utc},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "SIGNAL_FOUND"
    assert body["direction"] == "SELL"
    assert body["stop_loss"] > body["entry"] > body["t1"] > body["t2"] > body["t3"] > 0
    assert body["trends"]["trend_15m"] == "Bearish"
    assert body["trends"]["trend_1h"] == "Bearish"
    assert body["trends"]["trend_4h"] == "Bearish"
    assert body["indicators"]["rsi_14"] < 50.0
    assert body["indicators"]["macd_line"] < body["indicators"]["macd_signal"]

    # Immediate next 15m bar (exact bar exists, trade active, NO signal on this bar)
    next_ts = str(df["time"].iloc[target.signal_bar_index + 1])
    resp_none = client.get("/api/signals/historical", params={"timestamp": next_ts})
    assert resp_none.status_code == 200
    none_body = resp_none.json()
    assert none_body["status"] == "NO_SIGNAL"
    assert none_body["candle_found"] is True
    assert none_body["direction"] is None
    assert none_body["entry"] is None
    assert none_body["stop_loss"] is None
    assert none_body["t1"] is None
    assert none_body["indicators"]["rsi_14"] is not None
    assert none_body["trends"]["trend_15m"] in ("Bullish", "Bearish", "Neutral")


def test_historical_api_invalid_timestamp_symbol_and_timeframe() -> None:
    # Missing required timestamp -> 422
    assert client.get("/api/signals/historical").status_code == 422

    # Malformed timestamps -> 400
    for bad_ts in ("not-a-timestamp", "2025-13-45T00:00:00Z", "2025-01-18 11:45:00", ""):
        r = client.get("/api/signals/historical", params={"timestamp": bad_ts})
        assert r.status_code == 400, f"Expected 400 for {bad_ts!r}, got {r.status_code}"

    # Unsupported symbol (must never silently substitute CRYPTO:BTCUSD) -> 400
    r_sym = client.get(
        "/api/signals/historical",
        params={"symbol": "CRYPTO:BTCUSD", "timestamp": "2025-01-18T11:45:00Z"},
    )
    assert r_sym.status_code == 400
    assert "not silently substituted" in r_sym.json()["detail"].lower()

    # Unsupported timeframe -> 400
    r_tf = client.get(
        "/api/signals/historical",
        params={"timeframe": "1h", "timestamp": "2025-01-18T11:45:00Z"},
    )
    assert r_tf.status_code == 400


def test_historical_api_missing_historical_data_gap_out_of_range_and_missing_file(
    tmp_path: Path, monkeypatch
) -> None:
    df = _make_directional_df("BUY")
    gap_idx = 3310
    missing_ts = str(df["time"].iloc[gap_idx])
    df_gap = pd.concat([df.iloc[:gap_idx], df.iloc[gap_idx + 4 :]], ignore_index=True)
    csv_file = tmp_path / "synthetic_gap.csv"
    df_gap.to_csv(csv_file, index=False)

    clear_historical_cache()
    monkeypatch.setattr(signals_route, "get_historical_csv_path", lambda: csv_file)

    # 1. Timestamp inside missing-candle maintenance gap
    r_gap = client.get("/api/signals/historical", params={"timestamp": missing_ts})
    assert r_gap.status_code == 200
    gap_body = r_gap.json()
    assert gap_body["status"] == "NO_SIGNAL"
    assert gap_body["candle_found"] is False
    assert "MISSING_HISTORICAL_DATA" in gap_body["reason"]
    assert gap_body["entry"] is None and gap_body["indicators"]["rsi_14"] is None

    # 2. Timestamp outside dataset date coverage
    r_oor = client.get("/api/signals/historical", params={"timestamp": "2023-06-01T00:00:00Z"})
    assert r_oor.status_code == 200
    assert r_oor.json()["status"] == "NO_SIGNAL"
    assert "MISSING_HISTORICAL_DATA" in r_oor.json()["reason"]

    # 3. Missing CSV dataset file on disk -> 503
    clear_historical_cache()
    monkeypatch.setattr(signals_route, "get_historical_csv_path", lambda: tmp_path / "does_not_exist.csv")
    r_503 = client.get("/api/signals/historical", params={"timestamp": "2025-01-18T11:45:00Z"})
    assert r_503.status_code == 503


def test_historical_api_zero_future_data_leakage(tmp_path: Path, monkeypatch) -> None:
    df = _make_directional_df("BUY")
    replay = replay_smarttrend_signals(df)
    target = next(s for s in replay.setups if s.direction == "BUY")

    csv_orig = tmp_path / "orig.csv"
    df.to_csv(csv_orig, index=False)

    clear_historical_cache()
    monkeypatch.setattr(signals_route, "get_historical_csv_path", lambda: csv_orig)
    orig_resp = client.get("/api/signals/historical", params={"timestamp": target.signal_time_utc})
    assert orig_resp.status_code == 200
    orig_body = orig_resp.json()

    # Mutate ALL candles strictly AFTER target.signal_bar_index
    df_mut = df.copy()
    after = slice(target.signal_bar_index + 1, None)
    df_mut.loc[after, ["open", "high", "low", "close"]] = df_mut.loc[
        after, ["open", "high", "low", "close"]
    ] * 0.2
    csv_mut = tmp_path / "mutated.csv"
    df_mut.to_csv(csv_mut, index=False)

    clear_historical_cache()
    monkeypatch.setattr(signals_route, "get_historical_csv_path", lambda: csv_mut)
    mut_resp = client.get("/api/signals/historical", params={"timestamp": target.signal_time_utc})
    assert mut_resp.status_code == 200
    mut_body = mut_resp.json()

    # Every analytical field at timestamp T must be bit-for-bit identical
    for key in (
        "status",
        "direction",
        "signal_timestamp_utc",
        "entry",
        "stop_loss",
        "t1",
        "t2",
        "t3",
        "risk_dist",
        "trends",
        "indicators",
    ):
        assert mut_body[key] == orig_body[key], f"Future data leaked into field {key}!"


def test_historical_api_real_coinbase_dataset_and_parity_samples() -> None:
    if not COINBASE_CSV.exists():
        return
    clear_historical_cache()

    # Real BUY setup #9 (2025-01-18T11:45:00Z)
    r_buy = client.get("/api/signals/historical", params={"timestamp": "2025-01-18T11:45:00Z"})
    assert r_buy.status_code == 200
    buy_body = r_buy.json()
    assert buy_body["status"] == "SIGNAL_FOUND"
    assert buy_body["direction"] == "BUY"
    assert buy_body["entry"] == 103538.57
    assert buy_body["stop_loss"] == 102966.12
    assert buy_body["t1"] == 104111.02
    assert buy_body["t2"] == 104683.47
    assert buy_body["t3"] == 105255.92

    # Real SELL setup #1 (2025-01-09T02:15:00Z)
    r_sell = client.get("/api/signals/historical", params={"timestamp": "2025-01-09T02:15:00Z"})
    assert r_sell.status_code == 200
    sell_body = r_sell.json()
    assert sell_body["status"] == "SIGNAL_FOUND"
    assert sell_body["direction"] == "SELL"
    assert sell_body["entry"] == 94417.38
    assert sell_body["stop_loss"] == 95089.17

    # Parity samples endpoint (all UNVERIFIED)
    r_par = client.get("/api/signals/parity-samples")
    assert r_par.status_code == 200
    par_body = r_par.json()
    assert len(par_body["samples"]) == 20
    assert all(s["parity_status"] == "UNVERIFIED" for s in par_body["samples"])
