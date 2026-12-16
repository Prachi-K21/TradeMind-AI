"""Backtest performance & diagnostics repository reusing B5 artifacts, B7, and B8.1 (Module B9.1).

Strictly guarantees:
- Reads persisted Module B5 corrected JSON artifacts under ``data/processed/b5_corrected/``
  without recalculating or overwriting them.
- Clearly labels every metric block by cost regime (``baseline_cost_adjusted`` vs ``zero_cost``)
  and evaluation scope (``full_history`` vs ``out_of_sample_descriptive_attribution``).
- Reuses Module B7 cached diagnostics service and Module B8.1 strategy attribution (never B8).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.diagnostics_service import (
    DEFAULT_DIAGNOSTICS_CSV,
    MissingDiagnosticsDatasetError,
    get_diagnostics_bundle,
)
from app.services.regime_service import get_regime_store
from backtesting.engine import EXIT_PROFILE_WEIGHTS
from ml.regime.persistence import DEFAULT_MODELS_DIR, LATEST_MODEL_FILENAME, RegimeModelNotFoundError
from research.schemas import (
    AccountPerformanceSummary,
    CostAssumptions,
    DataProvenance,
    PerformanceAccountSuite,
    ResearchPerformanceResponse,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_B5_DIR = REPO_ROOT / "data" / "processed" / "b5_corrected"

PERFORMANCE_LIMITATIONS: List[str] = [
    "Authoritative B5 metrics use independent $10,000 accounts (BUY-only, SELL-only, Combined) with a strict 1x spot notional cap reserving entry fees.",
    "Historical candles are Coinbase spot BTC-USD (COINBASE:BTC-USD), not TradingView composite CRYPTO:BTCUSD.",
    "SELL-only accounts model spot-style price return minus fees/slippage and do NOT include margin borrow or perpetual funding costs.",
    "Manual TradingView parity remains UNVERIFIED.",
    "B8.1 30% OOS regime attribution uses the chronological split whose metrics participated in B8.1 K-selection (per b8_1_final_validation_audit.md) and must be interpreted as descriptive attribution, not an independent holdout proof of profitability.",
]


class InvalidPerformanceQueryError(ValueError):
    """Raised when an unsupported exit_profile is requested."""


class MissingB5ArtifactError(FileNotFoundError):
    """Raised when the persisted Module B5 artifact JSON does not exist."""


def _parse_account_summary(
    raw_acct: Dict[str, Any],
    *,
    scope_key: str,
    cost_regime: str,
    exec_cfg: Dict[str, Any],
) -> AccountPerformanceSummary:
    cost_assumptions = CostAssumptions(
        initial_capital=float(exec_cfg.get("initial_capital", raw_acct.get("initial_capital", 10000.0))),
        risk_per_trade_pct=float(exec_cfg.get("risk_per_trade_pct", 0.01)),
        max_position_notional_pct=float(exec_cfg.get("max_position_notional_pct", 1.0)),
        entry_mode=str(exec_cfg.get("entry_mode", raw_acct.get("entry_mode", "next_open"))),
        fee_rate_per_side=float(raw_acct.get("fee_rate_per_side", exec_cfg.get("fee_rate_per_side", 0.0))),
        slippage_bps=float(raw_acct.get("slippage_bps", exec_cfg.get("slippage_bps", 0.0))),
        sl_extra_slippage_bps=float(raw_acct.get("sl_extra_slippage_bps", exec_cfg.get("sl_extra_slippage_bps", 0.0))),
        ambiguous_policy=str(exec_cfg.get("ambiguous_policy", raw_acct.get("ambiguous_policy", "conservative_sl"))),
        exit_profile=str(raw_acct.get("exit_profile", exec_cfg.get("exit_profile", "scaled_33_33_34"))),
    )
    return AccountPerformanceSummary(
        scope=scope_key,  # type: ignore[arg-type]
        accounting_mode=str(raw_acct.get("accounting_mode", "")),
        cost_regime=cost_regime,  # type: ignore[arg-type]
        evaluation_scope="full_history",
        initial_capital=float(raw_acct["initial_capital"]),
        final_equity=float(raw_acct["final_equity"]),
        net_pnl_usd=float(raw_acct["net_pnl_usd"]),
        net_return_pct=float(raw_acct["net_return_pct"]),
        gross_pnl_usd=float(raw_acct["gross_pnl_usd"]),
        total_fees_usd=float(raw_acct["total_fees_usd"]),
        total_slippage_usd=float(raw_acct["total_slippage_usd"]),
        profit_factor=float(raw_acct["profit_factor"]) if raw_acct.get("profit_factor") is not None else None,
        max_drawdown_usd=float(raw_acct["max_drawdown_usd"]),
        max_drawdown_pct=float(raw_acct["max_drawdown_pct"]),
        average_r_multiple=float(raw_acct["average_r_multiple"]),
        gross_average_r_multiple=float(raw_acct["gross_average_r_multiple"]),
        trades_executed=int(raw_acct["trades_executed"]),
        winning_trades=int(raw_acct["winning_trades"]),
        losing_trades=int(raw_acct["losing_trades"]),
        breakeven_trades=int(raw_acct.get("breakeven_trades", 0)),
        win_rate_pct=float(raw_acct["win_rate_pct"]),
        avg_actual_risk_pct=float(raw_acct.get("avg_actual_risk_pct", 0.0)),
        cap_bound_trades=int(raw_acct.get("cap_bound_trades", 0)),
        avg_bars_held=float(raw_acct.get("avg_bars_held", 0.0)),
        cost_assumptions=cost_assumptions,
    )


def _load_b5_suite(artifact_path: Path, *, cost_regime: str) -> PerformanceAccountSuite:
    raw = json.loads(artifact_path.read_text(encoding="utf-8"))
    accts = raw.get("layer2_execution_independent_accounts") or {}
    exec_cfg = raw.get("execution_config") or {}

    return PerformanceAccountSuite(
        cost_regime=cost_regime,  # type: ignore[arg-type]
        evaluation_scope="full_history",
        artifact_file=artifact_path.name,
        evaluated_bars=int(raw.get("evaluated_bars", 0)),
        first_ready_time_utc=raw.get("first_ready_time_utc"),
        last_bar_time_utc=raw.get("last_bar_time_utc"),
        buy_only=_parse_account_summary(
            accts["BUY_ONLY_ACCOUNT"],
            scope_key="BUY_ONLY",
            cost_regime=cost_regime,
            exec_cfg=exec_cfg,
        ),
        sell_only=_parse_account_summary(
            accts["SELL_ONLY_ACCOUNT"],
            scope_key="SELL_ONLY",
            cost_regime=cost_regime,
            exec_cfg=exec_cfg,
        ),
        combined=_parse_account_summary(
            accts["COMBINED_ACCOUNT"],
            scope_key="COMBINED",
            cost_regime=cost_regime,
            exec_cfg=exec_cfg,
        ),
    )


class PerformanceRepository:
    """Read-only repository aggregating persisted B5, cached B7, and B8.1 attribution."""

    def __init__(
        self,
        *,
        b5_dir: Path = DEFAULT_B5_DIR,
        csv_path: Path = DEFAULT_DIAGNOSTICS_CSV,
        models_dir: Path = DEFAULT_MODELS_DIR,
    ) -> None:
        self.b5_dir = b5_dir
        self.csv_path = csv_path
        self.models_dir = models_dir

    def get_performance(
        self,
        *,
        exit_profile: str = "scaled_33_33_34",
        include_diagnostics: bool = True,
        include_regime_attribution: bool = True,
    ) -> ResearchPerformanceResponse:
        profile = (exit_profile or "").strip()
        if profile not in EXIT_PROFILE_WEIGHTS:
            allowed = ", ".join(sorted(EXIT_PROFILE_WEIGHTS.keys()))
            raise InvalidPerformanceQueryError(
                f"Unsupported exit_profile '{exit_profile}'. Allowed values: {allowed}."
            )

        baseline_path = self.b5_dir / f"smarttrend_backtest_{profile}.json"
        if not baseline_path.exists():
            raise MissingB5ArtifactError(
                f"Persisted Module B5 artifact not found at '{baseline_path}'. "
                "Module B9.1 does not silently recalculate or fabricate B5 backtest outputs."
            )

        raw_baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        baseline_suite = _load_b5_suite(baseline_path, cost_regime="baseline_cost_adjusted")

        zero_cost_path = self.b5_dir / "zero_cost" / f"smarttrend_backtest_{profile}.json"
        zero_cost_suite: Optional[PerformanceAccountSuite] = None
        zero_cost_note: Optional[str] = None
        if zero_cost_path.exists():
            zero_cost_suite = _load_b5_suite(zero_cost_path, cost_regime="zero_cost")
        else:
            zero_cost_note = (
                f"No persisted zero-cost B5 artifact exists for exit_profile='{profile}' "
                "(persisted zero-cost baseline is available for 'scaled_33_33_34')."
            )

        diag_highlights: Optional[Dict[str, Any]] = None
        if include_diagnostics:
            try:
                bundle = get_diagnostics_bundle(csv_path=self.csv_path, exit_profile=profile)
                diag_highlights = {
                    "source_module": "Module B7 (Strategy Robustness & Performance Diagnostics)",
                    "evaluation_scope": "full_history",
                    "cost_sensitivity_scenarios": len(bundle.cost_sensitivity),
                    "cost_sensitivity": bundle.cost_sensitivity,
                    "stability_summary": {
                        "rolling_windows": len(bundle.stability.get("rolling_windows", [])),
                        "split_comparison": bundle.stability.get("split_comparison"),
                    },
                    "outlier_summary": bundle.trade_concentration.get("outlier_summary"),
                }
            except (MissingDiagnosticsDatasetError, FileNotFoundError):
                diag_highlights = {
                    "available": False,
                    "reason": "Historical dataset CSV unavailable for B7 diagnostics.",
                }

        b8_1_attr: Optional[Dict[str, Any]] = None
        if include_regime_attribution:
            artifact_path = self.models_dir / LATEST_MODEL_FILENAME
            if artifact_path.exists() and self.csv_path.exists():
                try:
                    perf = get_regime_store().get_strategy_performance(
                        csv_path=self.csv_path,
                        models_dir=self.models_dir,
                        exit_profile=profile,
                    )
                    meta = perf.get("metadata") or {}
                    if meta.get("model_version") == "B8.1":
                        b8_1_attr = {
                            "available": True,
                            "model_version": meta.get("model_version"),
                            "n_clusters": meta.get("n_clusters"),
                            "accounting_note": perf.get("accounting_note"),
                            "audit_scope_note": (
                                "Out-of-sample attribution covers the 30% chronological window used in B8.1 "
                                "K-selection; treat as descriptive attribution, not independent holdout validation."
                            ),
                            "full_history_descriptive": perf.get("full_history_descriptive"),
                            "out_of_sample_descriptive_attribution": perf.get("out_of_sample_test_window"),
                        }
                    else:
                        b8_1_attr = {
                            "available": False,
                            "reason": "Persisted regime artifact is not verified Module B8.1; legacy B8 fallback is forbidden.",
                        }
                except (RegimeModelNotFoundError, FileNotFoundError):
                    b8_1_attr = {
                        "available": False,
                        "reason": "Persisted B8.1 regime model artifact is unavailable.",
                    }
            else:
                b8_1_attr = {
                    "available": False,
                    "reason": "Persisted B8.1 regime model artifact or historical CSV is unavailable.",
                }

        source_label = str(raw_baseline.get("source_label", "COINBASE:BTC-USD"))
        prov = DataProvenance(
            source_module="Module B5 (Corrected Backtesting) + Module B7 (Diagnostics)",
            source_label=source_label,
            symbol="COINBASE:BTCUSD",
            timeframe="15m",
            dataset_file=Path(str(raw_baseline.get("dataset_path", "COINBASE_BTCUSD_15m.csv"))).name,
            artifact_file=baseline_path.name,
            is_exact_tradingview_crypto_btcusd=bool(
                raw_baseline.get("is_exact_tradingview_crypto_btcusd", False)
            ),
            verification_status="UNVERIFIED",
            notes=[
                "Metrics loaded verbatim from persisted B5 corrected JSON artifacts (never recalculated or overwritten).",
                "Zero-cost and baseline cost-adjusted suites are separated explicitly.",
            ],
        )

        return ResearchPerformanceResponse(
            exit_profile=profile,
            symbol="COINBASE:BTCUSD",
            data_source=source_label,
            timeframe="15m",
            baseline_cost_adjusted=baseline_suite,
            zero_cost=zero_cost_suite,
            zero_cost_availability_note=zero_cost_note,
            diagnostics_highlights=diag_highlights,
            b8_1_regime_attribution=b8_1_attr,
            provenance=prov,
            limitations=list(PERFORMANCE_LIMITATIONS),
        )
