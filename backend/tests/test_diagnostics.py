"""Comprehensive unit and API tests for Module B7 Strategy Robustness & Diagnostics Lab.

Covers:
1. Calendar-complete monthly aggregation (including zero-trade months)
2. Yearly aggregation and equity continuity
3. Independent BUY / SELL / Combined B5 separation & extended streak/extrema metrics
4. Trading cost sensitivity & separate fee vs. slippage attribution
5. Strictly causal market regime classification + zero-lookahead proof
6. Trade concentration & DIAGNOSTIC ONLY outlier analysis
7. Fixed-rule chronological stability evaluation
8. Empty dataset resilience
9. Invalid query inputs (400) & missing CSV dataset (503)
10. All 6 /api/diagnostics/* FastAPI endpoints & B5 baseline exact-match verification
"""

from __future__ import annotations

import json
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
import app.routes.diagnostics as diag_route
from app.services.diagnostics_service import clear_diagnostics_cache
from backtesting.diagnostics import (
    classify_causal_market_regimes,
    compute_monthly_and_yearly_breakdown,
    compute_trade_concentration_analysis,
    run_full_diagnostics,
)
from backtesting.metrics import ExecutedTrade

client = TestClient(app)
COINBASE_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"
B5_BASELINE_JSON = REPO_ROOT / "data" / "processed" / "b5_corrected" / "smarttrend_backtest_scaled_33_33_34.json"
B5_ZERO_COST_JSON = REPO_ROOT / "data" / "processed" / "b5_corrected" / "zero_cost" / "smarttrend_backtest_scaled_33_33_34.json"


def _make_trade(
    setup_id: int,
    direction: str,
    exit_time_utc: str,
    exit_bar: int,
    net_pnl: float,
    gross_pnl: float | None = None,
    fees: float = 10.0,
    slip: float = 5.0,
    net_r: float = 0.0,
) -> ExecutedTrade:
    return ExecutedTrade(
        setup_id=setup_id,
        direction=direction,
        signal_bar_index=max(0, exit_bar - 4),
        signal_time_utc=exit_time_utc,
        entry_bar_index=max(0, exit_bar - 3),
        entry_time_utc=exit_time_utc,
        exit_bar_index=exit_bar,
        exit_time_utc=exit_time_utc,
        entry_raw_price=100_000.0,
        entry_fill_price=100_020.0,
        sl=99_500.0 if direction == "BUY" else 100_500.0,
        t1=100_500.0 if direction == "BUY" else 99_500.0,
        t2=101_000.0 if direction == "BUY" else 99_000.0,
        t3=101_500.0 if direction == "BUY" else 98_500.0,
        quantity=0.1,
        initial_risk_usd=50.0,
        gross_pnl_usd=net_pnl + fees + slip if gross_pnl is None else gross_pnl,
        fees_usd=fees,
        slippage_usd=slip,
        net_pnl_usd=net_pnl,
        gross_r_multiple=net_r + 0.3,
        net_r_multiple=net_r,
        exit_reason="SL HIT" if net_pnl < 0 else "CLOSED: T3 HIT",
        bars_held=4,
        data_gap_affected=False,
        ambiguous_hit=False,
    )


def _make_synthetic_ohlcv(n: int = 3800) -> pd.DataFrame:
    t0 = pd.Timestamp("2025-01-01T00:00:00Z")
    times = [t0 + pd.Timedelta(minutes=15 * i) for i in range(n)]
    closes = np.empty(n, dtype=np.float64)
    price = 60_000.0
    for i in range(n):
        if i < 3300:
            price += 10.0 + (3.0 if i % 2 == 0 else -1.5)
        elif i < 3320:
            price -= 75.0
        elif i < 3420:
            price += 95.0
        elif i < 3550:
            price += (45.0 if i % 2 == 0 else -45.0)  # Choppy sideways
        else:
            price -= 90.0
        closes[i] = max(1_000.0, price)

    opens = np.concatenate([[closes[0]], closes[:-1]])
    highs = np.maximum(opens, closes) + 40.0
    lows = np.minimum(opens, closes) - 40.0
    return pd.DataFrame(
        {
            "time": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in times],
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": np.full(n, 20.0),
            "source": "COINBASE:BTC-USD",
        }
    )


def test_monthly_and_yearly_aggregation_preserves_zero_trade_months() -> None:
    trades = [
        _make_trade(1, "BUY", "2025-11-10T12:00:00Z", 10, net_pnl=-500.0, net_r=-1.0),
        _make_trade(2, "SELL", "2025-11-20T12:00:00Z", 20, net_pnl=200.0, net_r=0.5),
        # 2025-12 intentionally has ZERO trades!
        _make_trade(3, "SELL", "2026-01-15T12:00:00Z", 30, net_pnl=-300.0, net_r=-0.8),
        _make_trade(4, "BUY", "2026-02-15T12:00:00Z", 40, net_pnl=-200.0, net_r=-0.6),
    ]

    cal = compute_monthly_and_yearly_breakdown(
        trades,
        initial_capital=10_000.0,
        start_time_utc="2025-11-01T00:00:00Z",
        end_time_utc="2026-02-28T23:45:00Z",
    )

    periods = [r["period"] for r in cal["monthly"]]
    assert periods == ["2025-11", "2025-12", "2026-01", "2026-02"]

    # Zero-trade month must be preserved with 0 trades and flat equity continuity
    dec = cal["monthly"][1]
    assert dec["trade_count"] == 0
    assert dec["start_equity"] == 9700.0
    assert dec["end_equity"] == 9700.0
    assert dec["return_pct"] == 0.0

    # Yearly continuity: 2025 ends at 9700.0, 2026 starts at 9700.0 and ends at 9200.0
    assert [y["year"] for y in cal["yearly"]] == ["2025", "2026"]
    assert cal["yearly"][0]["end_equity"] == 9700.0
    assert cal["yearly"][1]["start_equity"] == 9700.0
    assert cal["yearly"][1]["end_equity"] == 9200.0
    assert cal["summary"]["zero_trade_months"] == 1
    assert cal["summary"]["max_consecutive_negative_months"] == 2  # 2026-01 and 2026-02


def test_trade_concentration_and_outlier_analysis_marked_diagnostic_only() -> None:
    trades = [
        _make_trade(1, "BUY", "2025-01-10T00:00:00Z", 10, net_pnl=300.0, net_r=1.5),
        _make_trade(2, "BUY", "2025-01-11T00:00:00Z", 20, net_pnl=100.0, net_r=0.5),
        _make_trade(3, "SELL", "2025-01-12T00:00:00Z", 30, net_pnl=-600.0, net_r=-1.5),
        _make_trade(4, "SELL", "2025-01-13T00:00:00Z", 40, net_pnl=-200.0, net_r=-1.0),
        _make_trade(5, "SELL", "2025-01-14T00:00:00Z", 50, net_pnl=-150.0, net_r=-0.8),
        _make_trade(6, "SELL", "2025-01-15T00:00:00Z", 60, net_pnl=-100.0, net_r=-0.5),
        _make_trade(7, "SELL", "2025-01-16T00:00:00Z", 70, net_pnl=-50.0, net_r=-0.3),
        _make_trade(8, "SELL", "2025-01-17T00:00:00Z", 80, net_pnl=-40.0, net_r=-0.2),
    ]

    conc = compute_trade_concentration_analysis(trades, initial_capital=10_000.0, top_n=2)
    assert conc["total_trades"] == 8
    assert conc["top_winning_trades"][0]["setup_id"] == 1
    assert conc["largest_losing_trades"][0]["setup_id"] == 3
    assert "DIAGNOSTIC ONLY" in conc["diagnostic_disclaimer"]

    rows = conc["outlier_excluded_diagnostics"]
    assert rows[0]["diagnostic_only"] is False  # Actual baseline
    assert all(r["diagnostic_only"] is True for r in rows[1:])
    assert all("DIAGNOSTIC ONLY" in r["scenario"] for r in rows[1:])


def test_causal_market_regime_classification_has_zero_lookahead() -> None:
    df = _make_synthetic_ohlcv(3800)
    t_orig, v_orig, r_orig = classify_causal_market_regimes(df)
    assert len(t_orig) == len(df) and len(v_orig) == len(df)

    # Check bar k = 3450, then wildly mutate all candles strictly AFTER bar k
    k = 3450
    df_mut = df.copy()
    df_mut.loc[k + 1 :, ["open", "high", "low", "close"]] = (
        df_mut.loc[k + 1 :, ["open", "high", "low", "close"]] * 3.5
    )
    t_mut, v_mut, r_mut = classify_causal_market_regimes(df_mut)

    # Every bar <= k must have IDENTICAL trend regime, volatility regime, and readiness
    assert t_mut[: k + 1] == t_orig[: k + 1]
    assert v_mut[: k + 1] == v_orig[: k + 1]
    assert np.array_equal(r_mut[: k + 1], r_orig[: k + 1])


def test_empty_dataset_handled_cleanly() -> None:
    empty_df = pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume", "source"])
    bundle = run_full_diagnostics(empty_df, exit_profile="scaled_33_33_34")

    assert bundle.overview["accounts"]["combined"]["total_trades"] == 0
    assert bundle.monthly["combined"]["monthly"] == []
    assert bundle.monthly["combined"]["yearly"] == []
    assert bundle.cost_sensitivity["scenarios"] == []
    assert bundle.market_regimes["evaluated_bars"] == 0
    assert bundle.trade_concentration["combined"]["total_trades"] == 0
    assert bundle.stability["quarterly_windows"] == []


def test_diagnostics_api_invalid_inputs_and_missing_dataset(tmp_path: Path, monkeypatch) -> None:
    # Invalid exit_profile -> HTTP 400 on every endpoint
    for ep in ("overview", "monthly", "cost-sensitivity", "market-regimes", "trade-concentration", "stability"):
        resp = client.get(f"/api/diagnostics/{ep}", params={"exit_profile": "invalid_profile"})
        assert resp.status_code == 400

    # Missing CSV file -> HTTP 503
    clear_diagnostics_cache()
    monkeypatch.setattr(diag_route, "get_diagnostics_csv_path", lambda: tmp_path / "missing.csv")
    resp_503 = client.get("/api/diagnostics/overview")
    assert resp_503.status_code == 503


def test_diagnostics_api_full_coinbase_matches_authoritative_b5_baseline() -> None:
    if not COINBASE_CSV.exists() or not B5_BASELINE_JSON.exists():
        return

    clear_diagnostics_cache()
    b5_ref = json.loads(B5_BASELINE_JSON.read_text(encoding="utf-8"))
    b5_zero = json.loads(B5_ZERO_COST_JSON.read_text(encoding="utf-8"))

    # 1. Overview matches B5 independent BUY, SELL, and Combined accounts to the exact cent
    r_ov = client.get("/api/diagnostics/overview", params={"exit_profile": "scaled_33_33_34"})
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["source_provenance"]["is_exact_tradingview_crypto_btcusd"] is False
    assert ov["source_provenance"]["tradingview_parity_status"] == "UNVERIFIED"

    for scope_key, b5_key in (("buy", "BUY"), ("sell", "SELL"), ("combined", "COMBINED")):
        acct = ov["accounts"][scope_key]
        ref = b5_ref["layer2_execution"][b5_key]
        assert acct["final_equity"] == ref["final_equity"]
        assert acct["net_return_pct"] == ref["net_return_pct"]
        assert acct["profit_factor"] == ref["profit_factor"]
        assert acct["max_drawdown_pct"] == ref["max_drawdown_pct"]
        assert acct["total_trades"] == ref["trades_executed"]
        assert acct["max_consecutive_losses"] >= 1
        assert len(acct["equity_drawdown_curve"]) == acct["total_trades"] + 1

    # 2. Monthly & Yearly endpoint
    r_m = client.get("/api/diagnostics/monthly")
    assert r_m.status_code == 200
    m = r_m.json()
    assert len(m["combined"]["monthly"]) == 24  # 2025-01 through 2026-12 inclusive
    assert [y["year"] for y in m["combined"]["yearly"]] == ["2025", "2026"]

    # 3. Cost Sensitivity endpoint (Zero-cost matches B5 zero-cost JSON; monotonic drag)
    r_c = client.get("/api/diagnostics/cost-sensitivity")
    assert r_c.status_code == 200
    c = r_c.json()
    by_id = {s["id"]: s for s in c["scenarios"]}
    assert set(by_id.keys()) == {
        "zero_cost",
        "fees_only_b5",
        "slippage_only_b5",
        "lower_cost",
        "b5_baseline",
        "higher_cost",
    }
    assert by_id["zero_cost"]["combined"]["final_equity"] == b5_zero["layer2_execution"]["COMBINED"]["final_equity"]
    assert by_id["b5_baseline"]["combined"]["final_equity"] == b5_ref["layer2_execution"]["COMBINED"]["final_equity"]
    assert (
        by_id["zero_cost"]["combined"]["net_return_pct"]
        > by_id["lower_cost"]["combined"]["net_return_pct"]
        > by_id["b5_baseline"]["combined"]["net_return_pct"]
        > by_id["higher_cost"]["combined"]["net_return_pct"]
    )
    assert c["cost_drag_attribution"]["b5_fee_share_of_costs_pct"] > 50.0

    # 4. Market Regimes endpoint
    r_reg = client.get("/api/diagnostics/market-regimes")
    assert r_reg.status_code == 200
    reg = r_reg.json()
    assert reg["evaluated_bars"] > 60_000
    assert sum(b["trade_count"] for b in reg["trend_regimes"]) == 552
    assert sum(b["trade_count"] for b in reg["volatility_regimes"]) == 552

    # 5. Trade Concentration endpoint
    r_conc = client.get("/api/diagnostics/trade-concentration")
    assert r_conc.status_code == 200
    conc = r_conc.json()
    assert conc["combined"]["total_trades"] == 552
    assert len(conc["combined"]["top_winning_trades"]) == 5
    assert len(conc["combined"]["largest_losing_trades"]) == 5
    assert conc["combined"]["concentration_metrics"]["removing_outliers_changes_conclusion"] is False

    # 6. Chronological Stability endpoint
    r_st = client.get("/api/diagnostics/stability")
    assert r_st.status_code == 200
    st = r_st.json()
    assert st["evaluation_type"] == "CHRONOLOGICAL_STABILITY_FIXED_RULES"
    assert st["has_trainable_parameters"] is False
    split = st["chronological_split"]
    assert split["in_sample_reference"]["end_utc"] < split["out_of_sample_holdout"]["start_utc"]
    assert len(st["quarterly_windows"]) == 8  # 2025-Q1 .. 2026-Q4
