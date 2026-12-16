"""K-Means Market Regime Detection, Chronological Validation & B5 Attribution (Module B8.1).

B8.1 Methodology Corrections (per b8_independent_audit.md):
- Uses the B8.1 11-feature causal set (``candle_wick_ratio`` removed; single-bar
  ``candle_body_ratio`` replaced with causal 8-bar ``candle_body_ratio_sma_8``).
- Data-driven multi-criteria ``select_optimal_k()`` evaluates k = 3, 4, 5 using
  OOS silhouette, Davies-Bouldin, cluster balance, self-transition percentage,
  mean regime persistence, and seed/prefix stability rather than defaulting
  blindly to k = 4 or optimizing silhouette alone.
- Strictly non-overlapping expanding-window validation anchored to an independent
  earliest [0..40%] reference model (``anchor_train_end_utc < fold.test_start_utc``
  for every fold), with zero contact with the production [0..70%] model.
- Explicitly distinguishes unsupervised clustering reproducibility from predictive
  accuracy and passes training-window persistence into cluster confidence scoring.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import (
    adjusted_mutual_info_score,
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)
from sklearn.preprocessing import StandardScaler

from backtesting.diagnostics import classify_causal_market_regimes
from backtesting.engine import ExecutionConfig, run_backtest
from backtesting.metrics import ExecutedTrade
from backtesting.signal_engine import SmartTrendConfig
from ml.regime.features import (
    FEATURE_DESCRIPTIONS,
    FEATURE_SET_VERSION,
    MODEL_FEATURE_NAMES,
    CausalFeatureBundle,
    build_causal_regime_features,
)
from ml.regime.interpretation import align_clusters_by_centroids, interpret_clusters

SILHOUETTE_MAX_SAMPLE = 8000
MODEL_VERSION = "B8.1"


def _safe_silhouette(x_scaled: np.ndarray, labels: np.ndarray, seed: int = 42) -> Optional[float]:
    n = len(labels)
    if n < 10 or len(np.unique(labels)) < 2:
        return None
    sample_size = min(n, SILHOUETTE_MAX_SAMPLE) if n > SILHOUETTE_MAX_SAMPLE else None
    val = silhouette_score(x_scaled, labels, sample_size=sample_size, random_state=seed)
    return round(float(val), 4) if math.isfinite(val) else None


def _compute_transition_stats(
    labels: np.ndarray,
    k: int,
    cluster_labels_map: Dict[int, str],
) -> Dict[str, Any]:
    """Compute transition counts, row-normalized probabilities, and mean persistence."""
    counts = np.zeros((k, k), dtype=np.int64)
    if len(labels) > 1:
        for a, b in zip(labels[:-1], labels[1:]):
            if 0 <= a < k and 0 <= b < k:
                counts[int(a), int(b)] += 1

    total_transitions = int(np.sum(counts))
    off_diag = total_transitions - int(np.trace(counts))
    transition_rate_pct = round((off_diag / total_transitions) * 100.0, 2) if total_transitions > 0 else 0.0
    self_transition_pct = round(100.0 - transition_rate_pct, 2) if total_transitions > 0 else 0.0

    # Mean consecutive run length per cluster and overall
    run_lengths: Dict[int, List[int]] = {cid: [] for cid in range(k)}
    if len(labels) > 0:
        cur = int(labels[0])
        run = 1
        for nxt in labels[1:]:
            nxt_i = int(nxt)
            if nxt_i == cur:
                run += 1
            else:
                if 0 <= cur < k:
                    run_lengths[cur].append(run)
                cur = nxt_i
                run = 1
        if 0 <= cur < k:
            run_lengths[cur].append(run)

    all_runs = [r for runs in run_lengths.values() for r in runs]
    mean_persistence_bars = round(float(np.mean(all_runs)), 2) if all_runs else 0.0

    matrix_rows: List[Dict[str, Any]] = []
    for i in range(k):
        row_sum = int(np.sum(counts[i]))
        probs = [round(float(counts[i, j] / row_sum) * 100.0, 2) if row_sum > 0 else 0.0 for j in range(k)]
        runs_i = run_lengths[i]
        matrix_rows.append(
            {
                "from_cluster_id": i,
                "from_label": cluster_labels_map.get(i, f"Cluster {i}"),
                "total_steps": row_sum,
                "mean_persistence_bars": round(float(np.mean(runs_i)), 2) if runs_i else 0.0,
                "self_transition_pct": probs[i],
                "probabilities_pct": probs,
                "counts": [int(counts[i, j]) for j in range(k)],
            }
        )

    return {
        "total_transitions": total_transitions,
        "regime_switches": off_diag,
        "transition_rate_pct": transition_rate_pct,
        "self_transition_pct": self_transition_pct,
        "mean_persistence_bars": mean_persistence_bars,
        "matrix": matrix_rows,
    }


def _evaluate_candidate_k(
    x_train_raw: np.ndarray,
    x_test_raw: np.ndarray,
    *,
    k: int,
    random_state: int = 42,
) -> Tuple[Dict[str, Any], StandardScaler, KMeans]:
    """Fit scaler strictly on X_train, train KMeans(k), and compute multi-criteria metrics."""
    scaler = StandardScaler()
    x_train = scaler.fit_transform(x_train_raw)
    x_test = scaler.transform(x_test_raw)

    km = KMeans(n_clusters=k, n_init=15, max_iter=300, random_state=random_state)
    train_labels = km.fit_predict(x_train)
    test_labels = km.predict(x_test)

    train_sil = _safe_silhouette(x_train, train_labels, seed=random_state)
    test_sil = _safe_silhouette(x_test, test_labels, seed=random_state)
    ch_score = (
        round(float(calinski_harabasz_score(x_train, train_labels)), 2)
        if len(np.unique(train_labels)) >= 2
        else None
    )
    db_score = (
        round(float(davies_bouldin_score(x_train, train_labels)), 4)
        if len(np.unique(train_labels)) >= 2
        else None
    )
    test_db_score = (
        round(float(davies_bouldin_score(x_test, test_labels)), 4)
        if len(np.unique(test_labels)) >= 2
        else None
    )

    train_counts = [int(np.sum(train_labels == cid)) for cid in range(k)]
    test_counts = [int(np.sum(test_labels == cid)) for cid in range(k)]
    n_tr = len(train_labels)
    n_te = len(test_labels)
    train_shares = [round((c / n_tr) * 100.0, 2) if n_tr > 0 else 0.0 for c in train_counts]
    test_shares = [round((c / n_te) * 100.0, 2) if n_te > 0 else 0.0 for c in test_counts]
    min_train_share = min(train_shares) if train_shares else 0.0
    min_test_share = min(test_shares) if test_shares else 0.0

    # Seed stability: compare against 2 alternate random seeds on X_train via ARI
    alt_aris: List[float] = []
    for alt_seed in (random_state + 17, random_state + 53):
        km_alt = KMeans(n_clusters=k, n_init=10, max_iter=300, random_state=alt_seed)
        alt_lbls = km_alt.fit_predict(x_train)
        alt_aris.append(float(adjusted_rand_score(train_labels, alt_lbls)))
    seed_stability_ari = round(float(np.mean(alt_aris)), 4)

    # Chronological prefix refit stability (train on first 75% of X_train, align centroids)
    sub_n = max(k * 10, int(len(x_train_raw) * 0.75))
    if sub_n < len(x_train_raw):
        sub_scaler = StandardScaler()
        x_sub = sub_scaler.fit_transform(x_train_raw[:sub_n])
        km_sub = KMeans(n_clusters=k, n_init=10, max_iter=300, random_state=random_state)
        km_sub.fit(x_sub)
        sub_centroids_raw = sub_scaler.inverse_transform(km_sub.cluster_centers_)
        sub_centroids_in_ref = scaler.transform(sub_centroids_raw)
        _, mean_shift, _ = align_clusters_by_centroids(km.cluster_centers_, sub_centroids_in_ref)
    else:
        mean_shift = 0.0

    trans_train = _compute_transition_stats(train_labels, k, {i: f"C{i}" for i in range(k)})
    trans_test = _compute_transition_stats(test_labels, k, {i: f"C{i}" for i in range(k)})

    train_self_rows = [r["self_transition_pct"] for r in trans_train["matrix"] if r["total_steps"] > 0]
    test_self_rows = [r["self_transition_pct"] for r in trans_test["matrix"] if r["total_steps"] > 0]
    min_train_self_trans = round(min(train_self_rows), 2) if train_self_rows else 0.0
    min_test_self_trans = round(min(test_self_rows), 2) if test_self_rows else 0.0
    excessive_switching_test = sum(
        1
        for r in trans_test["matrix"]
        if r["total_steps"] > 0 and (r["self_transition_pct"] < 65.0 or r["mean_persistence_bars"] < 3.0)
    )

    metrics = {
        "k": k,
        "inertia": round(float(km.inertia_), 2),
        "train_silhouette_score": train_sil,
        "test_silhouette_score": test_sil,
        "calinski_harabasz_score": ch_score,
        "davies_bouldin_score": db_score,
        "test_davies_bouldin_score": test_db_score,
        "seed_stability_ari": seed_stability_ari,
        "prefix_refit_centroid_shift": mean_shift,
        "train_cluster_sizes": train_counts,
        "train_cluster_shares_pct": train_shares,
        "test_cluster_sizes": test_counts,
        "test_cluster_shares_pct": test_shares,
        "min_train_cluster_share_pct": min_train_share,
        "min_test_cluster_share_pct": min_test_share,
        "train_mean_persistence_bars": trans_train["mean_persistence_bars"],
        "test_mean_persistence_bars": trans_test["mean_persistence_bars"],
        "train_transition_rate_pct": trans_train["transition_rate_pct"],
        "test_transition_rate_pct": trans_test["transition_rate_pct"],
        "train_self_transition_pct": trans_train["self_transition_pct"],
        "test_self_transition_pct": trans_test["self_transition_pct"],
        "min_train_self_transition_pct": min_train_self_trans,
        "min_test_self_transition_pct": min_test_self_trans,
        "excessive_switching_clusters_test": int(excessive_switching_test),
    }
    return metrics, scaler, km


def select_optimal_k(multi_k_rows: List[Dict[str, Any]]) -> Tuple[int, str]:
    """Data-driven multi-criteria selection across candidate k values.

    Evaluates six explicit statistical and practical regime criteria:
      1. OOS Silhouette score (weight 0.22) — cluster geometric separation
      2. Davies-Bouldin score (weight 0.15) — compactness vs. separation (lower better)
      3. Cluster balance (weight 0.15) — penalizes micro-clusters (< 5% OOS share)
      4. OOS self-transition % (weight 0.18) — overall and worst-cluster stability
      5. OOS mean regime persistence (weight 0.18) — penalizes excessive switching (< 4 bars)
      6. Seed & chronological prefix stability (weight 0.12) — reproducibility
    """
    if not multi_k_rows:
        raise ValueError("Cannot select optimal k from empty multi_k_rows.")

    for row in multi_k_rows:
        test_sil = float(row.get("test_silhouette_score") or 0.0)
        db_val = float(
            row.get("test_davies_bouldin_score")
            if row.get("test_davies_bouldin_score") is not None
            else (row.get("davies_bouldin_score") or 3.0)
        )
        min_test_share = float(row.get("min_test_cluster_share_pct") or 0.0)
        test_self_trans = float(row.get("test_self_transition_pct") or 0.0)
        min_test_self_trans = float(row.get("min_test_self_transition_pct") or 0.0)
        test_persist = float(row.get("test_mean_persistence_bars") or 0.0)
        excessive_sw = int(row.get("excessive_switching_clusters_test") or 0)
        seed_ari = float(row.get("seed_stability_ari") or 0.0)
        prefix_shift = float(row.get("prefix_refit_centroid_shift") or 0.0)

        sil_norm = max(0.0, min(1.0, (test_sil + 0.10) / 0.50))
        db_norm = max(0.0, min(1.0, (3.0 - db_val) / 2.0))

        bal_norm = min(1.0, min_test_share / 10.0)
        if min_test_share < 5.0:
            bal_norm = max(0.0, bal_norm - 0.30)

        self_trans_norm = (
            0.50 * max(0.0, min(1.0, (test_self_trans - 50.0) / 45.0))
            + 0.50 * max(0.0, min(1.0, (min_test_self_trans - 50.0) / 45.0))
        )

        persist_norm = min(1.0, test_persist / 15.0)
        if test_persist < 4.0:
            persist_norm = max(0.0, persist_norm - 0.25)
        if excessive_sw > 0:
            persist_norm = max(0.0, persist_norm - 0.15 * min(2, excessive_sw))

        stab_norm = 0.75 * max(0.0, min(1.0, seed_ari)) + 0.25 * max(
            0.0, 1.0 - min(1.0, prefix_shift / 1.5)
        )

        composite = (
            0.22 * sil_norm
            + 0.15 * db_norm
            + 0.15 * bal_norm
            + 0.18 * self_trans_norm
            + 0.18 * persist_norm
            + 0.12 * stab_norm
        )

        row["selection_score"] = round(float(composite), 4)
        row["selection_breakdown"] = {
            "silhouette_component": round(sil_norm, 4),
            "davies_bouldin_component": round(db_norm, 4),
            "balance_component": round(bal_norm, 4),
            "self_transition_component": round(self_trans_norm, 4),
            "persistence_component": round(persist_norm, 4),
            "stability_component": round(stab_norm, 4),
        }

    ranked = sorted(multi_k_rows, key=lambda r: (-r["selection_score"], r["k"]))
    best = ranked[0]
    best_k = int(best["k"])

    runner_up_text = ""
    if len(ranked) > 1:
        second = ranked[1]
        runner_up_text = (
            f" Runner-up k={second['k']} scored {second['selection_score']:.4f} "
            f"(OOS silhouette={second['test_silhouette_score']}, DB={second['davies_bouldin_score']}, "
            f"OOS self-transition={second['test_self_transition_pct']}%, "
            f"OOS persistence={second['test_mean_persistence_bars']} bars, "
            f"min OOS share={second['min_test_cluster_share_pct']}%)."
        )

    rationale = (
        f"Data-driven multi-criteria selection chose k={best_k} (composite score {best['selection_score']:.4f} "
        f"across k={[r['k'] for r in multi_k_rows]}): "
        f"OOS silhouette={best['test_silhouette_score']}, train DB={best['davies_bouldin_score']} "
        f"(OOS DB={best['test_davies_bouldin_score']}), min OOS cluster share={best['min_test_cluster_share_pct']}%, "
        f"OOS self-transition={best['test_self_transition_pct']}% (worst cluster={best['min_test_self_transition_pct']}%), "
        f"OOS mean persistence={best['test_mean_persistence_bars']} bars, "
        f"seed stability ARI={best['seed_stability_ari']}, prefix centroid shift={best['prefix_refit_centroid_shift']}."
        f"{runner_up_text}"
    )
    return best_k, rationale


def _run_expanding_chronological_validation(
    x_valid_raw: np.ndarray,
    times_valid: np.ndarray,
    *,
    k: int,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Strictly non-overlapping 3-fold expanding-window validation against an earlier [0..40%] anchor.

    Zero-overlap guarantee:
    - An independent anchor model is fit strictly on the earliest [0..40%] window.
    - Every expanding fold trains strictly before its own forward test window:
        * Fold 1: Train [0..50%]    -> Test [50..66.67%]
        * Fold 2: Train [0..66.67%] -> Test [66.67..83.33%]
        * Fold 3: Train [0..83.33%] -> Test [83.33..100%]
    - Because anchor_train_end_utc < fold.train_end_utc < fold.test_start_utc for EVERY fold,
      neither the anchor model nor any fold model has ever seen a single bar of the evaluated
      test window, and the production [0..70%] model is never referenced here.
    """
    n = len(x_valid_raw)
    if n < max(300, k * 40):
        return {
            "alignment_method": "Hungarian optimal Euclidean matching on standardized centroids vs. strictly earlier [0..40%] anchor",
            "reference_anchor": None,
            "strictly_non_overlapping_verified": True,
            "stability_metric_disclaimer": (
                "Reproducibility % and ARI measure unsupervised cluster-assignment consistency across chronological "
                "refits on unseen bars — NOT price-prediction accuracy or trading profitability."
            ),
            "folds": [],
            "summary": None,
        }

    anchor_end = int(n * 0.40)
    cut_points = [
        (int(n * 0.50), int(n * 0.6667)),
        (int(n * 0.6667), int(n * 0.8333)),
        (int(n * 0.8333), n),
    ]

    # Fit independent strictly-earlier [0..40%] anchor model (never touches bars >= 40%)
    anchor_scaler = StandardScaler()
    x_anchor_s = anchor_scaler.fit_transform(x_valid_raw[:anchor_end])
    anchor_km = KMeans(n_clusters=k, n_init=12, max_iter=300, random_state=random_state)
    anchor_km.fit(x_anchor_s)
    anchor_labels_map = {cid: f"Anchor Cluster {chr(65 + cid)}" for cid in range(k)}

    reference_anchor = {
        "train_ratio": 0.40,
        "train_start_utc": str(times_valid[0]),
        "train_end_utc": str(times_valid[anchor_end - 1]),
        "train_bars": int(anchor_end),
        "strictly_precedes_all_test_windows": True,
    }

    fold_rows: List[Dict[str, Any]] = []
    prev_scaler: StandardScaler = anchor_scaler
    prev_km: KMeans = anchor_km
    prev_mapping_to_anchor: Dict[int, int] = {cid: cid for cid in range(k)}
    prev_window_label = "Anchor [0..40%]"

    for fold_idx, (tr_end, te_end) in enumerate(cut_points, start=1):
        if tr_end <= anchor_end or tr_end < k * 10 or (te_end - tr_end) < k * 5:
            continue

        # Strict chronological non-overlap assertions
        assert anchor_end < tr_end < te_end, "Anchor must end strictly before fold train and test windows."
        assert str(times_valid[anchor_end - 1]) < str(times_valid[tr_end]), (
            "Anchor train end must strictly precede fold test start."
        )
        assert str(times_valid[tr_end - 1]) < str(times_valid[tr_end]), (
            "Fold train end must strictly precede fold test start."
        )

        f_scaler = StandardScaler()
        x_tr_s = f_scaler.fit_transform(x_valid_raw[:tr_end])
        x_te_raw = x_valid_raw[tr_end:te_end]
        x_te_s = f_scaler.transform(x_te_raw)

        f_km = KMeans(n_clusters=k, n_init=12, max_iter=300, random_state=random_state)
        f_km.fit(x_tr_s)

        # Align fold centroids to strictly earlier [0..40%] anchor centroids (in anchor standardized space)
        f_centroids_raw = f_scaler.inverse_transform(f_km.cluster_centers_)
        f_centroids_anchor_space = anchor_scaler.transform(f_centroids_raw)
        mapping, mean_shift, pair_shifts = align_clusters_by_centroids(
            anchor_km.cluster_centers_,
            f_centroids_anchor_space,
        )

        raw_oos_preds = f_km.predict(x_te_s)
        aligned_oos_preds = np.array([mapping[int(c)] for c in raw_oos_preds], dtype=np.int64)

        # Strictly earlier anchor's OOS predictions on this exact unseen test window
        anchor_oos_preds = anchor_km.predict(anchor_scaler.transform(x_te_raw))

        # Immediately preceding chronological model's OOS predictions on this unseen test window
        prev_raw_oos = prev_km.predict(prev_scaler.transform(x_te_raw))
        prev_aligned_oos = np.array([prev_mapping_to_anchor[int(c)] for c in prev_raw_oos], dtype=np.int64)

        oos_sil = _safe_silhouette(x_te_s, aligned_oos_preds, seed=random_state)
        ari_vs_anchor = round(float(adjusted_rand_score(anchor_oos_preds, aligned_oos_preds)), 4)
        repro_vs_anchor_pct = round(float(np.mean(anchor_oos_preds == aligned_oos_preds)) * 100.0, 2)
        ari_vs_prev = round(float(adjusted_rand_score(prev_aligned_oos, aligned_oos_preds)), 4)
        repro_vs_prev_pct = round(float(np.mean(prev_aligned_oos == aligned_oos_preds)) * 100.0, 2)

        trans = _compute_transition_stats(aligned_oos_preds, k, anchor_labels_map)
        oos_dist = {
            anchor_labels_map[cid]: round(float(np.mean(aligned_oos_preds == cid)) * 100.0, 2)
            for cid in range(k)
        }

        fold_rows.append(
            {
                "fold": fold_idx,
                "train_start_utc": str(times_valid[0]),
                "train_end_utc": str(times_valid[tr_end - 1]),
                "train_bars": int(tr_end),
                "test_start_utc": str(times_valid[tr_end]),
                "test_end_utc": str(times_valid[te_end - 1]),
                "test_bars": int(te_end - tr_end),
                "reference_model_train_end_utc": reference_anchor["train_end_utc"],
                "prior_window_label": prev_window_label,
                "zero_overlap_verified": True,
                "oos_silhouette_score": oos_sil,
                "mean_centroid_shift": mean_shift,
                "per_cluster_centroid_shift": pair_shifts,
                "label_mapping_applied": {str(src): int(dst) for src, dst in mapping.items()},
                "agreement_with_reference_ari": ari_vs_anchor,
                "aligned_label_exact_match_pct": repro_vs_anchor_pct,
                "prior_window_agreement_ari": ari_vs_prev,
                "prior_window_reproducibility_pct": repro_vs_prev_pct,
                "oos_transition_rate_pct": trans["transition_rate_pct"],
                "oos_self_transition_pct": trans["self_transition_pct"],
                "oos_mean_persistence_bars": trans["mean_persistence_bars"],
                "oos_regime_shares_pct": oos_dist,
            }
        )

        prev_scaler = f_scaler
        prev_km = f_km
        prev_mapping_to_anchor = mapping
        prev_window_label = f"Fold {fold_idx} [0..{round((tr_end / n) * 100.0, 1)}%]"

    sils = [r["oos_silhouette_score"] for r in fold_rows if r["oos_silhouette_score"] is not None]
    summary = {
        "folds_evaluated": len(fold_rows),
        "strictly_non_overlapping": True,
        "mean_oos_silhouette": round(float(np.mean(sils)), 4) if sils else None,
        "mean_centroid_shift": round(float(np.mean([r["mean_centroid_shift"] for r in fold_rows])), 4) if fold_rows else None,
        "mean_agreement_ari": round(float(np.mean([r["agreement_with_reference_ari"] for r in fold_rows])), 4) if fold_rows else None,
        "mean_aligned_exact_match_pct": round(float(np.mean([r["aligned_label_exact_match_pct"] for r in fold_rows])), 2) if fold_rows else None,
        "mean_prior_window_ari": round(float(np.mean([r["prior_window_agreement_ari"] for r in fold_rows])), 4) if fold_rows else None,
        "mean_prior_window_reproducibility_pct": round(float(np.mean([r["prior_window_reproducibility_pct"] for r in fold_rows])), 2) if fold_rows else None,
        "mean_oos_self_transition_pct": round(float(np.mean([r["oos_self_transition_pct"] for r in fold_rows])), 2) if fold_rows else None,
        "mean_oos_persistence_bars": round(float(np.mean([r["oos_mean_persistence_bars"] for r in fold_rows])), 2) if fold_rows else None,
    }
    return {
        "alignment_method": (
            "Hungarian optimal Euclidean matching (scipy.optimize.linear_sum_assignment) on standardized centroids "
            "against strictly earlier [0..40%] anchor model"
        ),
        "reference_anchor": reference_anchor,
        "strictly_non_overlapping_verified": True,
        "stability_metric_disclaimer": (
            "Clustering reproducibility % and ARI measure how consistently K-Means assigns the same clusters when "
            "refit on expanding historical windows (vs. the strictly earlier [0..40%] anchor). High reproducibility "
            "reflects structural stability of the clusters — NOT predictive accuracy or trading profitability."
        ),
        "folds": fold_rows,
        "summary": summary,
    }


def _compute_b7_comparison(
    ml_labels_full: np.ndarray,
    valid_mask: np.ndarray,
    b7_trend: List[str],
    b7_vol: List[str],
    b7_ready: np.ndarray,
    k: int,
    cluster_labels_map: Dict[int, str],
) -> Dict[str, Any]:
    """Cross-tabulate ML regimes against existing B7 rule-based Trend & Volatility regimes."""
    both_mask = valid_mask & b7_ready
    idxs = np.flatnonzero(both_mask)
    if len(idxs) == 0:
        return {
            "overlap_bars": 0,
            "trend_ami": None,
            "trend_ari": None,
            "volatility_ami": None,
            "volatility_ari": None,
            "ml_vs_b7_trend": [],
            "ml_vs_b7_volatility": [],
        }

    ml_arr = ml_labels_full[idxs]
    trend_names = ["Bullish Trend", "Bearish Trend", "Sideways / Choppy"]
    vol_names = ["High Volatility", "Low Volatility"]
    t_map = {name: i for i, name in enumerate(trend_names)}
    v_map = {name: i for i, name in enumerate(vol_names)}

    b7_t_codes = np.array([t_map.get(b7_trend[i], -1) for i in idxs], dtype=np.int64)
    b7_v_codes = np.array([v_map.get(b7_vol[i], -1) for i in idxs], dtype=np.int64)

    t_valid = b7_t_codes >= 0
    v_valid = b7_v_codes >= 0

    trend_ami = round(float(adjusted_mutual_info_score(b7_t_codes[t_valid], ml_arr[t_valid])), 4) if np.any(t_valid) else None
    trend_ari = round(float(adjusted_rand_score(b7_t_codes[t_valid], ml_arr[t_valid])), 4) if np.any(t_valid) else None
    vol_ami = round(float(adjusted_mutual_info_score(b7_v_codes[v_valid], ml_arr[v_valid])), 4) if np.any(v_valid) else None
    vol_ari = round(float(adjusted_rand_score(b7_v_codes[v_valid], ml_arr[v_valid])), 4) if np.any(v_valid) else None

    trend_rows = []
    vol_rows = []
    for cid in range(k):
        c_mask = ml_arr == cid
        c_total = int(np.sum(c_mask))
        t_counts = {
            name: int(np.sum(c_mask & (b7_t_codes == code)))
            for name, code in t_map.items()
        }
        t_pcts = {
            name: round((cnt / c_total) * 100.0, 2) if c_total > 0 else 0.0
            for name, cnt in t_counts.items()
        }
        trend_rows.append(
            {
                "cluster_id": cid,
                "label": cluster_labels_map[cid],
                "total_bars": c_total,
                "counts": t_counts,
                "shares_pct": t_pcts,
            }
        )

        v_counts = {
            name: int(np.sum(c_mask & (b7_v_codes == code)))
            for name, code in v_map.items()
        }
        v_pcts = {
            name: round((cnt / c_total) * 100.0, 2) if c_total > 0 else 0.0
            for name, cnt in v_counts.items()
        }
        vol_rows.append(
            {
                "cluster_id": cid,
                "label": cluster_labels_map[cid],
                "total_bars": c_total,
                "counts": v_counts,
                "shares_pct": v_pcts,
            }
        )

    return {
        "overlap_bars": int(len(idxs)),
        "trend_ami": trend_ami,
        "trend_ari": trend_ari,
        "volatility_ami": vol_ami,
        "volatility_ari": vol_ari,
        "ml_vs_b7_trend": trend_rows,
        "ml_vs_b7_volatility": vol_rows,
    }


def _aggregate_trades_for_cluster(
    trades: Sequence[ExecutedTrade],
    *,
    cluster_id: int,
    label: str,
    scope: str,
) -> Dict[str, Any]:
    active = sorted(
        (t for t in trades if not t.excluded),
        key=lambda t: (t.exit_bar_index, t.setup_id),
    )
    n = len(active)
    wins = [t for t in active if t.net_pnl_usd > 1e-9]
    losses = [t for t in active if t.net_pnl_usd < -1e-9]
    gross_pnl = sum(t.gross_pnl_usd for t in active)
    fees = sum(t.fees_usd for t in active)
    slip = sum(t.slippage_usd for t in active)
    net_pnl = sum(t.net_pnl_usd for t in active)
    sum_w = sum(t.net_pnl_usd for t in wins)
    sum_l = abs(sum(t.net_pnl_usd for t in losses))
    pf = round(sum_w / sum_l, 4) if sum_l > 1e-9 else None
    avg_r = round(sum(t.net_r_multiple for t in active) / n, 4) if n > 0 else 0.0
    gross_avg_r = round(sum(t.gross_r_multiple for t in active) / n, 4) if n > 0 else 0.0

    cum = 0.0
    peak = 0.0
    max_slice_dd = 0.0
    for t in active:
        cum += t.net_pnl_usd
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_slice_dd:
            max_slice_dd = dd

    return {
        "cluster_id": cluster_id,
        "label": label,
        "scope": scope,
        "trade_count": n,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate_pct": round((len(wins) / n) * 100.0, 2) if n > 0 else 0.0,
        "gross_pnl_usd": round(gross_pnl, 2),
        "total_costs_usd": round(fees + slip, 2),
        "net_pnl_usd": round(net_pnl, 2),
        "profit_factor": pf,
        "average_r_multiple": avg_r,
        "gross_average_r_multiple": gross_avg_r,
        "regime_slice_max_drawdown_usd": round(max_slice_dd, 2) if n >= 2 else None,
    }


def compute_b5_strategy_performance_by_regime(
    df: pd.DataFrame,
    *,
    ml_labels_full: np.ndarray,
    k: int,
    cluster_labels_map: Dict[int, str],
    oos_start_bar_index: int,
    exit_profile: str = "scaled_33_33_34",
    dataset_path: str = "COINBASE_BTCUSD_15m.csv",
) -> Dict[str, Any]:
    """Attribute authoritative B5 BUY/SELL/Combined trades to causal ML regimes."""
    exec_cfg = ExecutionConfig(exit_profile=exit_profile)
    report = run_backtest(
        df,
        signal_config=SmartTrendConfig(),
        execution_config=exec_cfg,
        dataset_path=dataset_path,
    )

    def _slice_report(min_bar: int, mode_label: str) -> Dict[str, Any]:
        buy_list = [t for t in report.buy_only_trades if t.signal_bar_index >= min_bar]
        sell_list = [t for t in report.sell_only_trades if t.signal_bar_index >= min_bar]
        comb_list = [t for t in report.trades if t.signal_bar_index >= min_bar]

        def _by_cluster(t_list: Sequence[ExecutedTrade], scope: str) -> List[Dict[str, Any]]:
            rows = []
            for cid in range(k):
                subset = [
                    t
                    for t in t_list
                    if 0 <= t.signal_bar_index < len(ml_labels_full)
                    and int(ml_labels_full[t.signal_bar_index]) == cid
                ]
                rows.append(_aggregate_trades_for_cluster(subset, cluster_id=cid, label=cluster_labels_map[cid], scope=scope))
            return rows

        return {
            "attribution_scope": mode_label,
            "buy_total_trades": len(buy_list),
            "sell_total_trades": len(sell_list),
            "combined_total_trades": len(comb_list),
            "buy": _by_cluster(buy_list, "BUY"),
            "sell": _by_cluster(sell_list, "SELL"),
            "combined": _by_cluster(comb_list, "COMBINED"),
        }

    return {
        "exit_profile": exit_profile,
        "accounting_note": (
            "Uses unmodified Module B5 independent account streams (BUY-only $10k, SELL-only $10k, Combined $10k). "
            "Per-regime Net P&L and slice drawdown are historical attribution slices, not standalone regime-filtered accounts."
        ),
        "full_history_descriptive": _slice_report(
            0,
            "DESCRIPTIVE HISTORICAL ATTRIBUTION (TRAIN + TEST COMBINED — NOT OUT-OF-SAMPLE)",
        ),
        "out_of_sample_test_window": _slice_report(
            oos_start_bar_index,
            "OUT-OF-SAMPLE CHRONOLOGICAL TEST WINDOW (UNSEEN BY SCALER AND K-MEANS)",
        ),
    }


@dataclass
class TrainedRegimeModelBundle:
    """Serializable trained ML regime model + complete research evaluation payload."""

    scaler: StandardScaler
    kmeans: KMeans
    feature_names: List[str]
    metadata: Dict[str, Any]
    cluster_profiles: List[Dict[str, Any]]
    multi_k_comparison: List[Dict[str, Any]]
    k_selection_rationale: str
    transition_train: Dict[str, Any]
    transition_test: Dict[str, Any]
    transition_full: Dict[str, Any]
    chronological_validation: Dict[str, Any]
    b7_comparison: Dict[str, Any]


def train_regime_model(
    df: pd.DataFrame,
    *,
    n_clusters: Optional[int] = None,
    compare_k: Sequence[int] = (3, 4, 5),
    train_ratio: float = 0.70,
    random_state: int = 42,
    dataset_name: str = "COINBASE_BTCUSD_15m.csv",
) -> Tuple[TrainedRegimeModelBundle, CausalFeatureBundle, np.ndarray]:
    """Train K-Means regime detector with strict chronological split, data-driven K selection, and zero leakage.

    When ``n_clusters`` is ``None`` (default in B8.1), evaluates ``compare_k`` and selects
    the winning k via ``select_optimal_k()``. When an explicit integer is passed, evaluates
    all candidates and uses that explicit k while recording ``recommended_k`` transparently.
    """
    if n_clusters is not None and not (2 <= n_clusters <= 8):
        raise ValueError("n_clusters must be between 2 and 8.")
    if not (0.50 <= train_ratio <= 0.85):
        raise ValueError("train_ratio must be in [0.50, 0.85].")

    k_candidates = sorted(
        {int(c) for c in compare_k if 2 <= int(c) <= 8}
        | ({int(n_clusters)} if n_clusters is not None else set())
    )
    if not k_candidates:
        raise ValueError("compare_k must include at least one valid cluster count in [2, 8].")
    max_k = max(k_candidates)

    feat_bundle = build_causal_regime_features(df)
    valid_indices = np.flatnonzero(feat_bundle.valid_mask)
    if len(valid_indices) < max(150, max_k * 25):
        raise ValueError(
            f"Insufficient valid post-warmup bars ({len(valid_indices)}) to evaluate up to k={max_k}."
        )

    x_valid_raw = feat_bundle.frame.loc[valid_indices, MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    times_valid = feat_bundle.frame.loc[valid_indices, "time"].to_numpy()

    split_pos = int(len(valid_indices) * train_ratio)
    split_pos = max(max_k * 15, min(len(valid_indices) - max_k * 10, split_pos))

    x_train_raw = x_valid_raw[:split_pos]
    x_test_raw = x_valid_raw[split_pos:]
    oos_start_bar_index = int(valid_indices[split_pos])

    # Evaluate every candidate k
    multi_k_rows: List[Dict[str, Any]] = []
    fitted_candidates: Dict[int, Tuple[StandardScaler, KMeans]] = {}

    for k_cand in k_candidates:
        m_row, sc, km = _evaluate_candidate_k(
            x_train_raw,
            x_test_raw,
            k=k_cand,
            random_state=random_state,
        )
        multi_k_rows.append(m_row)
        fitted_candidates[k_cand] = (sc, km)

    recommended_k, auto_rationale = select_optimal_k(multi_k_rows)
    selected_k = recommended_k if n_clusters is None else int(n_clusters)
    selection_mode = "auto_data_driven" if n_clusters is None else "manual_override"

    for row in multi_k_rows:
        row["is_recommended"] = row["k"] == recommended_k
        row["is_selected"] = row["k"] == selected_k

    chosen_scaler, chosen_km = fitted_candidates[selected_k]

    if selection_mode == "auto_data_driven":
        k_rationale = auto_rationale
    else:
        chosen_row = next(r for r in multi_k_rows if r["k"] == selected_k)
        k_rationale = (
            f"Manual override selected k={selected_k} (composite score {chosen_row['selection_score']:.4f}; "
            f"data-driven recommendation was k={recommended_k}). {auto_rationale}"
        )

    # Inference across all valid bars using strictly train-fitted scaler & K-Means
    x_train_scaled = chosen_scaler.transform(x_train_raw)
    x_test_scaled = chosen_scaler.transform(x_test_raw)
    train_labels = chosen_km.predict(x_train_scaled)
    test_labels = chosen_km.predict(x_test_scaled)

    ml_labels_full = np.full(len(df), -1, dtype=np.int64)
    ml_labels_full[valid_indices[:split_pos]] = train_labels
    ml_labels_full[valid_indices[split_pos:]] = test_labels

    # Compute training-window persistence BEFORE cluster interpretation so confidence reflects stability
    temp_map = {cid: f"Cluster {cid}" for cid in range(selected_k)}
    trans_train_raw = _compute_transition_stats(train_labels, selected_k, temp_map)
    train_self_trans_pcts = [r["self_transition_pct"] for r in trans_train_raw["matrix"]]
    train_mean_runs = [r["mean_persistence_bars"] for r in trans_train_raw["matrix"]]

    # Evidence-based interpretation using strictly TRAINING centroids & persistence
    centroids_scaled = chosen_km.cluster_centers_
    centroids_raw = chosen_scaler.inverse_transform(centroids_scaled)
    train_counts = [int(np.sum(train_labels == cid)) for cid in range(selected_k)]
    cluster_profiles = interpret_clusters(
        centroids_scaled=centroids_scaled,
        centroids_raw=centroids_raw,
        feature_names=MODEL_FEATURE_NAMES,
        train_counts=train_counts,
        train_self_transition_pcts=train_self_trans_pcts,
        train_mean_persistence_bars=train_mean_runs,
    )
    cluster_labels_map = {p["cluster_id"]: p["label"] for p in cluster_profiles}

    # Add OOS test counts & shares to each cluster profile
    n_test = len(test_labels)
    for p in cluster_profiles:
        cid = p["cluster_id"]
        tc = int(np.sum(test_labels == cid))
        p["test_bar_count"] = tc
        p["test_share_pct"] = round((tc / n_test) * 100.0, 2) if n_test > 0 else 0.0

    # Transition matrices with final interpreted labels
    trans_train = _compute_transition_stats(train_labels, selected_k, cluster_labels_map)
    trans_test = _compute_transition_stats(test_labels, selected_k, cluster_labels_map)
    trans_full = _compute_transition_stats(
        np.concatenate([train_labels, test_labels]),
        selected_k,
        cluster_labels_map,
    )

    # Strictly non-overlapping expanding-window validation against [0..40%] anchor
    chrono_val = _run_expanding_chronological_validation(
        x_valid_raw,
        times_valid,
        k=selected_k,
        random_state=random_state,
    )

    # Comparison against existing B7 causal rule-based regimes
    b7_trend, b7_vol, b7_ready = classify_causal_market_regimes(df)
    b7_comp = _compute_b7_comparison(
        ml_labels_full,
        feat_bundle.valid_mask,
        b7_trend,
        b7_vol,
        b7_ready,
        selected_k,
        cluster_labels_map,
    )

    source_label = (
        str(df["source"].iloc[0]) if ("source" in df.columns and len(df) > 0) else "COINBASE:BTC-USD"
    )
    metadata = {
        "model_version": MODEL_VERSION,
        "feature_set_version": FEATURE_SET_VERSION,
        "model_type": "KMeans",
        "scaler_type": "StandardScaler (fit strictly on chronological training window only)",
        "n_clusters": selected_k,
        "recommended_k": recommended_k,
        "selection_mode": selection_mode,
        "random_state": random_state,
        "trained_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_label": source_label,
        "is_exact_tradingview_crypto_btcusd": False,
        "dataset_file": dataset_name,
        "total_bars": feat_bundle.total_bars,
        "warmup_bars": feat_bundle.warmup_bars,
        "valid_bars": feat_bundle.valid_bars,
        "invalid_after_warmup": feat_bundle.invalid_after_warmup,
        "train_ratio": train_ratio,
        "train_bars": int(split_pos),
        "test_bars": int(len(valid_indices) - split_pos),
        "train_start_utc": str(times_valid[0]),
        "train_end_utc": str(times_valid[split_pos - 1]),
        "test_start_utc": str(times_valid[split_pos]),
        "test_end_utc": str(times_valid[-1]),
        "oos_start_bar_index": oos_start_bar_index,
        "feature_names": list(MODEL_FEATURE_NAMES),
        "feature_descriptions": FEATURE_DESCRIPTIONS,
        "tradingview_parity_status": "UNVERIFIED",
        "predictive_claim_disclaimer": (
            "Unsupervised K-Means clustering describes contemporaneous completed-candle market state only. "
            "It does NOT predict future Bitcoin price movements and is NOT an automated trading signal."
        ),
    }

    bundle = TrainedRegimeModelBundle(
        scaler=chosen_scaler,
        kmeans=chosen_km,
        feature_names=list(MODEL_FEATURE_NAMES),
        metadata=metadata,
        cluster_profiles=cluster_profiles,
        multi_k_comparison=multi_k_rows,
        k_selection_rationale=k_rationale,
        transition_train=trans_train,
        transition_test=trans_test,
        transition_full=trans_full,
        chronological_validation=chrono_val,
        b7_comparison=b7_comp,
    )
    return bundle, feat_bundle, ml_labels_full


def classify_historical_regimes(
    df: pd.DataFrame,
    bundle: TrainedRegimeModelBundle,
) -> Tuple[CausalFeatureBundle, np.ndarray]:
    """Classify completed historical candles using a persisted scaler + KMeans without refitting."""
    feat_bundle = build_causal_regime_features(df)
    n = len(df)
    labels = np.full(n, -1, dtype=np.int64)
    valid_indices = np.flatnonzero(feat_bundle.valid_mask)
    if len(valid_indices) == 0:
        return feat_bundle, labels

    x_raw = feat_bundle.frame.loc[valid_indices, bundle.feature_names].to_numpy(dtype=np.float64)
    x_scaled = bundle.scaler.transform(x_raw)
    labels[valid_indices] = bundle.kmeans.predict(x_scaled)
    return feat_bundle, labels
