"""Static Pine Script v6 audit and behavioral tests for Historical Signal Inspection.

Validates:
1. Structural integrity of ``tradingview/indicators/TradeMind_SmartTrend_v1.pine``
   (Pine v6 header, balanced delimiters, global-scope plots/alerts/bgcolor,
   non-repainting MTF security calls, market independence, table bounds, and
   read-only Historical Signal Inspection invariants).
2. Behavioral accuracy of ``backtesting.inspector.inspect_historical_bar`` across
   BUY signal bars, SELL signal bars, non-signal bars (including during active
   trades), missing-candle gaps, out-of-range timestamps, mid-candle timestamps,
   zero future data leakage, and real Coinbase dataset parity.
"""

from __future__ import annotations

from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from backtesting.inspector import inspect_historical_bar
from backtesting.signal_engine import SmartTrendConfig, replay_smarttrend_signals

PINE_PATH = REPO_ROOT / "tradingview" / "indicators" / "TradeMind_SmartTrend_v1.pine"
COINBASE_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


def _build_directional_df(direction: str = "BUY") -> pd.DataFrame:
    """Deterministic 15m OHLCV series that triggers a confirmed BUY or SELL signal."""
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
                price -= 85.0  # Pullback puts EMA9 < EMA21 while 1H/4H remain bullish
            else:
                price += 110.0  # Bullish resumption triggers EMA9 > EMA21 crossover
            closes[i] = price
    else:
        price = 120_000.0
        for i in range(n):
            if i < 3300:
                price -= 12.0 + (4.0 if i % 2 == 0 else -2.0)
            elif i < 3320:
                price += 85.0  # Bounce puts EMA9 > EMA21 while 1H/4H remain bearish
            else:
                price -= 110.0  # Bearish breakdown triggers EMA9 < EMA21 crossunder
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
            "source": "SYNTHETIC:TEST-BTC-USD",
        }
    )


# ---------------------------------------------------------------------------
# 1. Static Pine Script v6 Audit (Preserves All Existing Invariants + New Mode)
# ---------------------------------------------------------------------------


def test_pine_v6_static_integrity_and_historical_inspection_invariants() -> None:
    src = PINE_PATH.read_text(encoding="utf-8")
    lines = src.splitlines()

    # Core declaration & syntax hygiene
    assert "//@version=6" in src
    assert re.search(r"^\s*indicator\(", src, re.MULTILINE) is not None
    assert re.search(r"^\s*strategy\(", src, re.MULTILINE) is None

    # Balanced parentheses and brackets outside string literals and line comments
    code_only_lines = []
    for line in lines:
        no_str = re.sub(r'"[^"]*"|\'[^\']*\'', '""', line)
        no_comment = no_str.split("//", 1)[0]
        code_only_lines.append(no_comment)
    code_only = "\n".join(code_only_lines)
    assert code_only.count("(") == code_only.count(")")
    assert code_only.count("[") == code_only.count("]")

    # Global-scope-only calls must never be indented
    for idx, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        if stripped.startswith("//"):
            continue
        if re.match(r"^(plot|plotshape|alertcondition|bgcolor)\s*\(", stripped):
            assert line == stripped, f"Global-scope call indented at line {idx}: {line}"

    # Market independence (no hardcoded BTCUSDT or exchange names)
    for forbidden in ("BTCUSDT", "BINANCE", "COINBASE", "BYBIT", "OKX", "KRAKEN", "DERIBIT"):
        assert forbidden not in src.upper(), f"Forbidden hardcoded venue/symbol found: {forbidden}"

    # Non-repainting MTF calls preserved (exactly 2 request.security calls with lookahead_on + [1])
    sec_calls = re.findall(r"request\.security\(", src)
    assert len(sec_calls) == 2
    assert src.count("lookahead = barmerge.lookahead_on") == 2
    assert src.count("gaps = barmerge.gaps_off") == 2

    # All 8 alertcondition hooks and 6 Data-Window plots preserved verbatim
    assert len(re.findall(r"^alertcondition\(", src, re.MULTILINE)) == 8
    assert len(re.findall(r"display\s*=\s*display\.data_window", src)) == 6

    # Table cell bounds check (3 cols x 16 rows) in both Historical and Live branches
    cell_matches = re.findall(r"table\.cell\(\s*infoTable\s*,\s*(\d+)\s*,\s*(\d+)", src)
    assert len(cell_matches) == 68  # 34 cells in Historical mode + 34 cells in Live mode
    for col_s, row_s in cell_matches:
        assert 0 <= int(col_s) <= 2
        assert 0 <= int(row_s) <= 15

    # Historical Signal Inspection invariants
    assert 'GRP_INSPECT = "10. Historical Signal Inspection"' in src
    assert "bool enableHistInspect = input.bool(" in src
    assert re.search(r"enableHistInspect\s*=\s*input\.bool\(\s*defval\s*=\s*false", src) is not None
    assert "int inspectTimeUtc = input.time(" in src
    assert "confirm = true" not in src  # Never block chart loading when inspection is OFF
    assert 'str.format_time(histTimeMs, "yyyy-MM-dd HH:mm", "UTC")' in src
    assert "HISTORICAL INSPECTION" in src
    assert "NO SIGNAL ON SELECTED BAR" in src
    assert "HISTORICAL MODE · Live status hidden" in src
    assert "isInspectedBar  = enableHistInspect and barstate.isconfirmed" in src


# ---------------------------------------------------------------------------
# 2. Python Historical Signal Inspection Behavioral Tests
# ---------------------------------------------------------------------------


def test_historical_inspector_finds_buy_signal_with_full_fields() -> None:
    df = _build_directional_df("BUY")
    cfg = SmartTrendConfig()
    replay = replay_smarttrend_signals(df, config=cfg)
    buy_setups = [s for s in replay.setups if s.direction == "BUY"]
    assert len(buy_setups) >= 1
    target = buy_setups[0]

    res = inspect_historical_bar(df, target.signal_time_utc, config=cfg)

    assert res.mode == "HISTORICAL_INSPECTION"
    assert res.is_live_status is False
    assert res.bar_found is True
    assert res.signal_status == "BUY"
    assert res.direction == "BUY"
    assert res.bar_time_utc == target.signal_time_utc
    assert res.bar_index == target.signal_bar_index
    assert res.entry == target.entry_ref_close
    assert res.sl == target.sl
    assert res.t1 == target.t1
    assert res.t2 == target.t2
    assert res.t3 == target.t3
    assert res.sl < res.entry < res.t1 < res.t2 < res.t3
    assert res.trend_15m == "Bullish"
    assert res.trend_1h == "Bullish"
    assert res.trend_4h == "Bullish"
    assert res.rsi is not None and res.rsi > 50.0
    assert res.macd_line is not None and res.macd_signal is not None
    assert res.macd_status == "Bullish"
    assert res.data_ready is True


def test_historical_inspector_finds_sell_signal_with_full_fields() -> None:
    df = _build_directional_df("SELL")
    cfg = SmartTrendConfig()
    replay = replay_smarttrend_signals(df, config=cfg)
    sell_setups = [s for s in replay.setups if s.direction == "SELL"]
    assert len(sell_setups) >= 1
    target = sell_setups[0]

    res = inspect_historical_bar(df, target.signal_time_utc, config=cfg)

    assert res.mode == "HISTORICAL_INSPECTION"
    assert res.is_live_status is False
    assert res.bar_found is True
    assert res.signal_status == "SELL"
    assert res.direction == "SELL"
    assert res.entry == target.entry_ref_close
    assert res.sl == target.sl
    assert res.t1 == target.t1
    assert res.t2 == target.t2
    assert res.t3 == target.t3
    assert res.sl > res.entry > res.t1 > res.t2 > res.t3 > 0.0
    assert res.trend_15m == "Bearish"
    assert res.trend_1h == "Bearish"
    assert res.trend_4h == "Bearish"
    assert res.rsi is not None and res.rsi < 50.0
    assert res.macd_status == "Bearish"


def test_historical_inspector_no_signal_on_selected_bar_never_leaks_active_levels() -> None:
    df = _build_directional_df("BUY")
    cfg = SmartTrendConfig()
    replay = replay_smarttrend_signals(df, config=cfg)
    first_buy = [s for s in replay.setups if s.direction == "BUY"][0]

    # Pick the bar immediately AFTER the BUY signal (while the trade is still active,
    # NOT a signal generation candle itself).
    next_bar_idx = first_buy.signal_bar_index + 1
    next_bar_time = str(df["time"].iloc[next_bar_idx])

    res = inspect_historical_bar(df, next_bar_time, config=cfg)

    assert res.bar_found is True
    assert res.bar_index == next_bar_idx
    assert res.signal_status == "NO SIGNAL ON SELECTED BAR"
    assert res.direction is None
    assert res.entry is None
    assert res.sl is None
    assert res.t1 is None
    assert res.t2 is None
    assert res.t3 is None
    # Indicator state at that historical candle is still truthfully reported
    assert res.trend_15m in ("Bullish", "Bearish", "Neutral")
    assert res.trend_1h in ("Bullish", "Bearish", "Neutral")
    assert res.trend_4h in ("Bullish", "Bearish", "Neutral")
    assert res.rsi is not None
    assert res.macd_line is not None


def test_historical_inspector_never_snaps_across_missing_gap_or_out_of_range() -> None:
    df = _build_directional_df("BUY")
    # Remove 4 candles to create a 1-hour missing-candle gap
    gap_idx = 3310
    missing_time = str(df["time"].iloc[gap_idx])
    df_with_gap = pd.concat([df.iloc[:gap_idx], df.iloc[gap_idx + 4 :]], ignore_index=True)

    res_gap = inspect_historical_bar(df_with_gap, missing_time)
    assert res_gap.bar_found is False
    assert res_gap.signal_status == "NO SIGNAL ON SELECTED BAR"
    assert res_gap.entry is None and res_gap.sl is None and res_gap.rsi is None

    # Timestamp strictly before dataset start and strictly after dataset end
    res_before = inspect_historical_bar(df_with_gap, "2024-01-01T00:00:00Z")
    res_after = inspect_historical_bar(df_with_gap, "2028-01-01T00:00:00Z")
    assert res_before.bar_found is False and res_before.signal_status == "NO SIGNAL ON SELECTED BAR"
    assert res_after.bar_found is False and res_after.signal_status == "NO SIGNAL ON SELECTED BAR"


def test_historical_inspector_zero_future_leakage_and_mid_candle_containment() -> None:
    df = _build_directional_df("BUY")
    cfg = SmartTrendConfig()
    replay = replay_smarttrend_signals(df, config=cfg)
    target = [s for s in replay.setups if s.direction == "BUY"][0]

    # Baseline inspection at exact bar open
    res_base = inspect_historical_bar(df, target.signal_time_utc, config=cfg)

    # Mid-candle timestamp (+7m) and UNIX milliseconds must resolve to the exact same bar
    mid_ts = (pd.Timestamp(target.signal_time_utc) + pd.Timedelta(minutes=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    res_mid = inspect_historical_bar(df, mid_ts, config=cfg)
    unix_ms = int(pd.Timestamp(target.signal_time_utc).timestamp() * 1000)
    res_ms = inspect_historical_bar(df, unix_ms, config=cfg)
    assert res_mid.bar_index == res_base.bar_index and res_mid.entry == res_base.entry
    assert res_ms.bar_index == res_base.bar_index and res_ms.entry == res_base.entry

    # Wildly mutate ALL candles strictly AFTER target.signal_bar_index
    df_mutated = df.copy()
    after_slice = slice(target.signal_bar_index + 1, None)
    df_mutated.loc[after_slice, "close"] = df_mutated.loc[after_slice, "close"] * 0.25
    df_mutated.loc[after_slice, "open"] = df_mutated.loc[after_slice, "open"] * 0.25
    df_mutated.loc[after_slice, "high"] = df_mutated.loc[after_slice, "high"] * 0.25
    df_mutated.loc[after_slice, "low"] = df_mutated.loc[after_slice, "low"] * 0.25

    res_mutated = inspect_historical_bar(df_mutated, target.signal_time_utc, config=cfg)
    assert res_mutated.to_dict() == res_base.to_dict()


def test_historical_inspector_on_real_coinbase_dataset_if_present() -> None:
    if not COINBASE_CSV.exists():
        return
    df = pd.read_csv(COINBASE_CSV)
    replay = replay_smarttrend_signals(df)
    assert len(replay.setups) == 553  # Confirms zero drift in signal engine results

    # Verify one real BUY setup and one real SELL setup
    first_buy = next(s for s in replay.setups if s.direction == "BUY")
    first_sell = next(s for s in replay.setups if s.direction == "SELL")

    res_buy = inspect_historical_bar(df, first_buy.signal_time_utc, replay_result=replay)
    assert res_buy.bar_found is True
    assert res_buy.signal_status == "BUY"
    assert res_buy.entry == first_buy.entry_ref_close
    assert res_buy.sl == first_buy.sl
    assert res_buy.t1 == first_buy.t1
    assert res_buy.t2 == first_buy.t2
    assert res_buy.t3 == first_buy.t3
    assert res_buy.trend_15m == "Bullish"
    assert res_buy.trend_1h == "Bullish"
    assert res_buy.trend_4h == "Bullish"

    res_sell = inspect_historical_bar(df, first_sell.signal_time_utc, replay_result=replay)
    assert res_sell.bar_found is True
    assert res_sell.signal_status == "SELL"
    assert res_sell.entry == first_sell.entry_ref_close
    assert res_sell.sl == first_sell.sl
    assert res_sell.t1 == first_sell.t1
    assert res_sell.t2 == first_sell.t2
    assert res_sell.t3 == first_sell.t3
    assert res_sell.trend_15m == "Bearish"
    assert res_sell.trend_1h == "Bearish"
    assert res_sell.trend_4h == "Bearish"
