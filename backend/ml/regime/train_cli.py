"""CLI runner for reproducible Module B8.1 ML Market Regime model training."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

import pandas as pd

from ml.regime.model import compute_b5_strategy_performance_by_regime, train_regime_model
from ml.regime.persistence import DEFAULT_MODELS_DIR, save_regime_model


def _default_csv() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Train and persist TradeMind Module B8.1 ML Market Regime K-Means model."
    )
    parser.add_argument("--csv", type=Path, default=_default_csv())
    parser.add_argument(
        "--n-clusters",
        type=int,
        default=None,
        help="Optional explicit K override; omit for data-driven selection across k=3,4,5.",
    )
    parser.add_argument("--train-ratio", type=float, default=0.70)
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    parser.add_argument(
        "--summary-out",
        type=Path,
        default=None,
        help="Optional UTF-8 JSON file path to save the complete training summary.",
    )
    args = parser.parse_args(argv)

    if not args.csv.exists():
        raise FileNotFoundError(f"Input CSV not found: {args.csv}")

    df = pd.read_csv(args.csv)
    bundle, _, ml_labels = train_regime_model(
        df,
        n_clusters=args.n_clusters,
        compare_k=(3, 4, 5),
        train_ratio=args.train_ratio,
        random_state=args.random_state,
        dataset_name=args.csv.name,
    )
    latest_path, meta_path = save_regime_model(bundle, models_dir=args.models_dir)

    selected_k = int(bundle.metadata["n_clusters"])
    cluster_map = {p["cluster_id"]: p["label"] for p in bundle.cluster_profiles}
    strat_perf = compute_b5_strategy_performance_by_regime(
        df,
        ml_labels_full=ml_labels,
        k=selected_k,
        cluster_labels_map=cluster_map,
        oos_start_bar_index=int(bundle.metadata["oos_start_bar_index"]),
        dataset_path=args.csv.name,
    )

    summary = {
        "artifact_path": str(latest_path),
        "versioned_artifact_path": str(args.models_dir / f"smarttrend_regime_v8_1_kmeans_k{selected_k}.joblib"),
        "meta_path": str(meta_path),
        "metadata": bundle.metadata,
        "cluster_profiles": bundle.cluster_profiles,
        "multi_k_comparison": bundle.multi_k_comparison,
        "k_selection_rationale": bundle.k_selection_rationale,
        "transition_train": bundle.transition_train,
        "transition_test": bundle.transition_test,
        "chronological_validation": bundle.chronological_validation,
        "b7_comparison": bundle.b7_comparison,
        "strategy_performance": strat_perf,
    }
    text = json.dumps(summary, indent=2)
    if args.summary_out is not None:
        args.summary_out.parent.mkdir(parents=True, exist_ok=True)
        args.summary_out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
