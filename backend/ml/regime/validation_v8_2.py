"""Isolated Module B8.2 Three-Way Chronological Validation Engine.

Implements the Stage 6.1 leakage-resistant validation design without modifying
Module B8.1 code, APIs, or persisted artifacts:

1. Strict 3-way chronological partition on post-warmup completed candles
   (preserving the 199-bar causal EMA(200) warm-up):
     - Inner Train:           [0% .. 50%)   -> candidate K scaler & K-Means fit
     - Chronological Val:     [50% .. 70%)  -> candidate K multi-criteria selection
     - Development Combined:  [0% .. 70%)   -> final single refit after K is frozen
     - Locked Final Holdout:  [70% .. 100%) -> single-pass transform/predict ONLY
2. Hard programmatic holdout isolation:
     - Model selection functions physically never receive holdout arrays.
     - Internal expanding-window stability runs strictly inside Development [0..70%).
     - Cluster interpretation (centroids, counts, persistence, confidence) uses
       strictly Development [0..70%) data.
     - ``evaluate_frozen_model_on_holdout()`` runs ONLY ``.transform()`` and
       ``.predict()`` on the frozen scaler and K-Means model.
3. Descriptive research scope only:
     - Unsupervised K-Means clustering describes contemporaneous completed-candle
       states and does NOT predict future Bitcoin prices or guarantee profitability.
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
from ml.regime.model import (
    _aggregate_trades_for_cluster,
    _compute_b7_comparison,
    _compute_transition_stats,
)

MODEL_VERSION_V8_2 = "B8.2"
DEFAULT_INNER_TRAIN_RATIO = 0.50
DEFAULT_VALIDATION_RATIO = 0.20
DEFAULT_HOLDOUT_RATIO = 0.30
DEFAULT_COMPARE_K = (3, 4, 5)
EXACT_SILHOUETTE_MAX_ROWS = 15000
SUBSAMPLE_SILHOUETTE_ROWS = 8000


def _fmt_pct_ratio(ratio: float) -> str:
    """Format a [0, 1] split ratio cleanly as a percentage label (e.g., 0.50 -> '50%')."""
    return f"{round(float(ratio) * 100.0, 2):g}%"


def _parse_utc_timestamp(raw_ts: str, *, field_name: str) -> pd.Timestamp:
    """Parse a timezone-aware UTC ISO timestamp strictly, rejecting naive or invalid values."""
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        raise ValueError(f"{field_name} must be a non-empty UTC ISO-8601 timestamp string.")
    try:
        ts = pd.Timestamp(raw_ts.strip())
    except Exception as exc:
        raise ValueError(f"Invalid UTC timestamp for {field_name}: '{raw_ts}'.") from exc
    if pd.isna(ts):
        raise ValueError(f"Invalid NaT timestamp for {field_name}: '{raw_ts}'.")
    if ts.tzinfo is None:
        raise ValueError(
            f"{field_name} ('{raw_ts}') must be timezone-aware UTC (e.g. ending in 'Z' or '+00:00')."
        )
    return ts.tz_convert("UTC")


def _validate_strictly_monotonic_utc(times: Sequence[Any], *, context: str) -> pd.DatetimeIndex:
    """Parse all timestamps in UTC and reject invalid, duplicate, or unsorted rows."""
    try:
        parsed = pd.to_datetime(pd.Index(times), utc=True, errors="raise")
    except Exception as exc:
        raise ValueError(f"{context}: contains invalid or unparseable timestamps.") from exc
    if parsed.isna().any():
        raise ValueError(f"{context}: contains missing (NaT) timestamps.")
    ts_int = parsed.asi8
    if len(ts_int) > 1 and not bool(np.all(ts_int[:-1] < ts_int[1:])):
        bad_idx = int(np.flatnonzero(ts_int[:-1] >= ts_int[1:])[0])
        raise ValueError(
            f"{context}: timestamps must be strictly monotonically increasing with no duplicates "
            f"(violation at index {bad_idx} -> {bad_idx + 1}: "
            f"'{times[bad_idx]}' >= '{times[bad_idx + 1]}')."
        )
    return parsed


def _safe_silhouette_v8_2(
    x_scaled: np.ndarray,
    labels: np.ndarray,
    *,
    seed: int = 42,
) -> Optional[float]:
    """Deterministic silhouette: exact up to 15,000 rows, 3-seed averaged subsample above."""
    n = len(labels)
    if n < 10 or len(np.unique(labels)) < 2:
        return None
    if n <= EXACT_SILHOUETTE_MAX_ROWS:
        val = silhouette_score(x_scaled, labels)
        return round(float(val), 4) if math.isfinite(val) else None

    vals: List[float] = []
    for s in (seed, seed + 101, seed + 211):
        v = float(
            silhouette_score(
                x_scaled,
                labels,
                sample_size=SUBSAMPLE_SILHOUETTE_ROWS,
                random_state=s,
            )
        )
        if math.isfinite(v):
            vals.append(v)
    return round(float(np.mean(vals)), 4) if vals else None


@dataclass(frozen=True)
class ChronologicalSplitSpec:
    """Validated three-way chronological index and timestamp boundaries."""

    total_bars: int
    warmup_bars: int
    valid_bars: int
    inner_train_ratio: float
    val_ratio: float
    holdout_ratio: float
    # Positions within valid_indices (0 .. valid_bars)
    inner_train_end_pos: int
    dev_end_pos: int
    # Bar counts
    inner_train_bars: int
    val_bars: int
    dev_bars: int
    holdout_bars: int
    # Raw DataFrame indices
    inner_train_start_raw_idx: int
    inner_train_end_raw_idx: int
    val_start_raw_idx: int
    val_end_raw_idx: int
    holdout_start_raw_idx: int
    holdout_end_raw_idx: int
    # Exact UTC boundary timestamps
    inner_train_start_utc: str
    inner_train_end_utc: str
    val_start_utc: str
    val_end_utc: str
    dev_start_utc: str
    dev_end_utc: str
    holdout_start_utc: str
    holdout_end_utc: str

    def to_metadata_dict(self) -> Dict[str, Any]:
        return {
            "inner_train_ratio": self.inner_train_ratio,
            "val_ratio": self.val_ratio,
            "dev_ratio": round(self.inner_train_ratio + self.val_ratio, 6),
            "holdout_ratio": self.holdout_ratio,
            "inner_train_bars": self.inner_train_bars,
            "val_bars": self.val_bars,
            "dev_bars": self.dev_bars,
            "holdout_bars": self.holdout_bars,
            "inner_train_start_raw_idx": self.inner_train_start_raw_idx,
            "inner_train_end_raw_idx": self.inner_train_end_raw_idx,
            "val_start_raw_idx": self.val_start_raw_idx,
            "val_end_raw_idx": self.val_end_raw_idx,
            "holdout_start_raw_idx": self.holdout_start_raw_idx,
            "holdout_end_raw_idx": self.holdout_end_raw_idx,
            "inner_train_start_utc": self.inner_train_start_utc,
            "inner_train_end_utc": self.inner_train_end_utc,
            "val_start_utc": self.val_start_utc,
            "val_end_utc": self.val_end_utc,
            "dev_start_utc": self.dev_start_utc,
            "dev_end_utc": self.dev_end_utc,
            "holdout_start_utc": self.holdout_start_utc,
            "holdout_end_utc": self.holdout_end_utc,
        }


def validate_split_ratios(
    inner_train_ratio: float,
    val_ratio: float,
    holdout_ratio: float,
) -> Tuple[float, float, float]:
    """Validate 3-way chronological split ratios strictly before touching any data."""
    ratios = (inner_train_ratio, val_ratio, holdout_ratio)
    if any(isinstance(r, bool) or not isinstance(r, (int, float)) for r in ratios):
        raise ValueError("Split ratios must be finite numeric values.")

    tr, va, ho = float(inner_train_ratio), float(val_ratio), float(holdout_ratio)
    if not (math.isfinite(tr) and math.isfinite(va) and math.isfinite(ho)):
        raise ValueError("Split ratios must be finite (NaN/inf rejected).")
    if tr <= 0.0 or va <= 0.0 or ho <= 0.0:
        raise ValueError("All split ratios (inner_train, val, holdout) must be strictly positive.")
    if not (0.35 <= tr <= 0.70):
        raise ValueError("inner_train_ratio must be in [0.35, 0.70].")
    if not (0.10 <= va <= 0.35):
        raise ValueError("val_ratio must be in [0.10, 0.35].")
    if not (0.15 <= ho <= 0.45):
        raise ValueError("holdout_ratio must be in [0.15, 0.45].")
    if abs((tr + va + ho) - 1.0) > 1e-6:
        raise ValueError(
            f"Split ratios must sum to 1.0 (got {tr} + {va} + {ho} = {tr + va + ho:.6f})."
        )
    return tr, va, ho


def compute_three_way_chronological_split(
    valid_indices: np.ndarray,
    times_valid: np.ndarray,
    *,
    total_bars: int,
    warmup_bars: int,
    inner_train_ratio: float = DEFAULT_INNER_TRAIN_RATIO,
    val_ratio: float = DEFAULT_VALIDATION_RATIO,
    holdout_ratio: float = DEFAULT_HOLDOUT_RATIO,
    max_k: int = 5,
) -> ChronologicalSplitSpec:
    """Compute and strictly validate non-overlapping 3-way chronological boundaries."""
    tr, va, ho = validate_split_ratios(inner_train_ratio, val_ratio, holdout_ratio)

    n = int(len(valid_indices))
    if n != len(times_valid):
        raise ValueError("valid_indices and times_valid must have equal length.")

    min_tr = max(max_k * 15, 50)
    min_va = max(max_k * 10, 30)
    min_ho = max(max_k * 10, 30)
    if n < (min_tr + min_va + min_ho):
        raise ValueError(
            f"Insufficient valid post-warmup bars ({n}) for 3-way split up to k={max_k} "
            f"(minimum required: {min_tr + min_va + min_ho})."
        )

    inner_train_end_pos = int(n * tr)
    dev_end_pos = int(n * (tr + va))

    inner_train_bars = inner_train_end_pos
    val_bars = dev_end_pos - inner_train_end_pos
    dev_bars = dev_end_pos
    holdout_bars = n - dev_end_pos

    if inner_train_bars < min_tr or val_bars < min_va or holdout_bars < min_ho:
        raise ValueError(
            f"Split partition too small for k={max_k}: "
            f"inner_train={inner_train_bars} (min {min_tr}), "
            f"val={val_bars} (min {min_va}), holdout={holdout_bars} (min {min_ho})."
        )

    if inner_train_bars + val_bars + holdout_bars != n:
        raise AssertionError("Partition counts must sum exactly to valid_bars.")

    # Verify strict UTC monotonicity across EVERY adjacent valid timestamp (rejects duplicates & unsorted interior rows)
    parsed_valid = _validate_strictly_monotonic_utc(
        times_valid,
        context="compute_three_way_chronological_split",
    )

    tr_start_utc = parsed_valid[0].strftime("%Y-%m-%dT%H:%M:%SZ")
    tr_end_utc = parsed_valid[inner_train_end_pos - 1].strftime("%Y-%m-%dT%H:%M:%SZ")
    va_start_utc = parsed_valid[inner_train_end_pos].strftime("%Y-%m-%dT%H:%M:%SZ")
    va_end_utc = parsed_valid[dev_end_pos - 1].strftime("%Y-%m-%dT%H:%M:%SZ")
    ho_start_utc = parsed_valid[dev_end_pos].strftime("%Y-%m-%dT%H:%M:%SZ")
    ho_end_utc = parsed_valid[-1].strftime("%Y-%m-%dT%H:%M:%SZ")

    if not (
        parsed_valid[0]
        < parsed_valid[inner_train_end_pos - 1]
        < parsed_valid[inner_train_end_pos]
        < parsed_valid[dev_end_pos - 1]
        < parsed_valid[dev_end_pos]
        < parsed_valid[-1]
    ):
        raise ValueError(
            "Timestamps must be strictly monotonically increasing across "
            "inner_train, validation, and final_holdout partitions."
        )

    return ChronologicalSplitSpec(
        total_bars=int(total_bars),
        warmup_bars=int(warmup_bars),
        valid_bars=n,
        inner_train_ratio=tr,
        val_ratio=va,
        holdout_ratio=ho,
        inner_train_end_pos=inner_train_end_pos,
        dev_end_pos=dev_end_pos,
        inner_train_bars=inner_train_bars,
        val_bars=val_bars,
        dev_bars=dev_bars,
        holdout_bars=holdout_bars,
        inner_train_start_raw_idx=int(valid_indices[0]),
        inner_train_end_raw_idx=int(valid_indices[inner_train_end_pos - 1]),
        val_start_raw_idx=int(valid_indices[inner_train_end_pos]),
        val_end_raw_idx=int(valid_indices[dev_end_pos - 1]),
        holdout_start_raw_idx=int(valid_indices[dev_end_pos]),
        holdout_end_raw_idx=int(valid_indices[-1]),
        inner_train_start_utc=tr_start_utc,
        inner_train_end_utc=tr_end_utc,
        val_start_utc=va_start_utc,
        val_end_utc=va_end_utc,
        dev_start_utc=tr_start_utc,
        dev_end_utc=va_end_utc,
        holdout_start_utc=ho_start_utc,
        holdout_end_utc=ho_end_utc,
    )


def _evaluate_candidate_k_on_validation(
    x_inner_train_raw: np.ndarray,
    x_val_raw: np.ndarray,
    *,
    k: int,
    random_state: int = 42,
) -> Tuple[Dict[str, Any], StandardScaler, KMeans]:
    """Fit scaler and K-Means strictly on Inner Train; score strictly on Validation.

    Holdout arrays are NOT accepted by this function.
    """
    scaler = StandardScaler()
    x_train = scaler.fit_transform(x_inner_train_raw)
    x_val = scaler.transform(x_val_raw)

    km = KMeans(n_clusters=k, n_init=15, max_iter=300, random_state=random_state)
    train_labels = km.fit_predict(x_train)
    val_labels = km.predict(x_val)

    train_sil = _safe_silhouette_v8_2(x_train, train_labels, seed=random_state)
    val_sil = _safe_silhouette_v8_2(x_val, val_labels, seed=random_state)

    train_ch = (
        round(float(calinski_harabasz_score(x_train, train_labels)), 2)
        if len(np.unique(train_labels)) >= 2
        else None
    )
    train_db = (
        round(float(davies_bouldin_score(x_train, train_labels)), 4)
        if len(np.unique(train_labels)) >= 2
        else None
    )
    val_db = (
        round(float(davies_bouldin_score(x_val, val_labels)), 4)
        if len(np.unique(val_labels)) >= 2
        else None
    )

    train_counts = [int(np.sum(train_labels == cid)) for cid in range(k)]
    val_counts = [int(np.sum(val_labels == cid)) for cid in range(k)]
    n_tr = len(train_labels)
    n_va = len(val_labels)
    train_shares = [round((c / n_tr) * 100.0, 2) if n_tr > 0 else 0.0 for c in train_counts]
    val_shares = [round((c / n_va) * 100.0, 2) if n_va > 0 else 0.0 for c in val_counts]
    min_train_share = min(train_shares) if train_shares else 0.0
    min_val_share = min(val_shares) if val_shares else 0.0

    # Seed stability strictly on Inner Train
    alt_aris: List[float] = []
    for alt_seed in (random_state + 17, random_state + 53):
        km_alt = KMeans(n_clusters=k, n_init=10, max_iter=300, random_state=alt_seed)
        alt_lbls = km_alt.fit_predict(x_train)
        alt_aris.append(float(adjusted_rand_score(train_labels, alt_lbls)))
    seed_stability_ari = round(float(np.mean(alt_aris)), 4)

    # Prefix refit stability strictly within Inner Train (first 75% of Inner Train)
    sub_n = max(k * 10, int(len(x_inner_train_raw) * 0.75))
    if sub_n < len(x_inner_train_raw):
        sub_scaler = StandardScaler()
        x_sub = sub_scaler.fit_transform(x_inner_train_raw[:sub_n])
        km_sub = KMeans(n_clusters=k, n_init=10, max_iter=300, random_state=random_state)
        km_sub.fit(x_sub)
        sub_centroids_raw = sub_scaler.inverse_transform(km_sub.cluster_centers_)
        sub_centroids_in_ref = scaler.transform(sub_centroids_raw)
        _, mean_shift, _ = align_clusters_by_centroids(km.cluster_centers_, sub_centroids_in_ref)
    else:
        mean_shift = 0.0

    trans_train = _compute_transition_stats(train_labels, k, {i: f"C{i}" for i in range(k)})
    trans_val = _compute_transition_stats(val_labels, k, {i: f"C{i}" for i in range(k)})

    train_self_rows = [r["self_transition_pct"] for r in trans_train["matrix"] if r["total_steps"] > 0]
    val_self_rows = [r["self_transition_pct"] for r in trans_val["matrix"] if r["total_steps"] > 0]
    min_train_self_trans = round(min(train_self_rows), 2) if train_self_rows else 0.0
    min_val_self_trans = round(min(val_self_rows), 2) if val_self_rows else 0.0
    excessive_switching_val = sum(
        1
        for r in trans_val["matrix"]
        if r["total_steps"] > 0 and (r["self_transition_pct"] < 65.0 or r["mean_persistence_bars"] < 3.0)
    )

    metrics = {
        "k": k,
        "inertia": round(float(km.inertia_), 2),
        "inner_train_silhouette_score": train_sil,
        "val_silhouette_score": val_sil,
        "inner_train_calinski_harabasz_score": train_ch,
        "inner_train_davies_bouldin_score": train_db,
        "val_davies_bouldin_score": val_db,
        "seed_stability_ari": seed_stability_ari,
        "prefix_refit_centroid_shift": mean_shift,
        "inner_train_cluster_sizes": train_counts,
        "inner_train_cluster_shares_pct": train_shares,
        "val_cluster_sizes": val_counts,
        "val_cluster_shares_pct": val_shares,
        "min_inner_train_cluster_share_pct": min_train_share,
        "min_val_cluster_share_pct": min_val_share,
        "inner_train_mean_persistence_bars": trans_train["mean_persistence_bars"],
        "val_mean_persistence_bars": trans_val["mean_persistence_bars"],
        "inner_train_transition_rate_pct": trans_train["transition_rate_pct"],
        "val_transition_rate_pct": trans_val["transition_rate_pct"],
        "inner_train_self_transition_pct": trans_train["self_transition_pct"],
        "val_self_transition_pct": trans_val["self_transition_pct"],
        "min_inner_train_self_transition_pct": min_train_self_trans,
        "min_val_self_transition_pct": min_val_self_trans,
        "excessive_switching_clusters_val": int(excessive_switching_val),
    }
    return metrics, scaler, km


def select_optimal_k_v8_2(multi_k_rows: List[Dict[str, Any]]) -> Tuple[int, str]:
    """Select optimal k using strictly Validation and Inner-Train stability metrics.

    Zero holdout data enters any component of this selection objective:
      1. Validation silhouette score (weight 0.22)
      2. Validation Davies-Bouldin score (weight 0.15)
      3. Validation cluster balance (weight 0.15)
      4. Validation self-transition % (weight 0.18)
      5. Validation mean persistence (weight 0.18)
      6. Inner-Train seed & prefix stability (weight 0.12)
    """
    if not multi_k_rows:
        raise ValueError("Cannot select optimal k from empty multi_k_rows.")

    for row in multi_k_rows:
        val_sil = float(row.get("val_silhouette_score") or 0.0)
        db_val = float(
            row.get("val_davies_bouldin_score")
            if row.get("val_davies_bouldin_score") is not None
            else (row.get("inner_train_davies_bouldin_score") or 3.0)
        )
        min_val_share = float(row.get("min_val_cluster_share_pct") or 0.0)
        val_self_trans = float(row.get("val_self_transition_pct") or 0.0)
        min_val_self_trans = float(row.get("min_val_self_transition_pct") or 0.0)
        val_persist = float(row.get("val_mean_persistence_bars") or 0.0)
        excessive_sw = int(row.get("excessive_switching_clusters_val") or 0)
        seed_ari = float(row.get("seed_stability_ari") or 0.0)
        prefix_shift = float(row.get("prefix_refit_centroid_shift") or 0.0)

        sil_norm = max(0.0, min(1.0, (val_sil + 0.10) / 0.50))
        db_norm = max(0.0, min(1.0, (3.0 - db_val) / 2.0))

        bal_norm = min(1.0, min_val_share / 10.0)
        if min_val_share < 5.0:
            bal_norm = max(0.0, bal_norm - 0.30)

        self_trans_norm = (
            0.50 * max(0.0, min(1.0, (val_self_trans - 50.0) / 45.0))
            + 0.50 * max(0.0, min(1.0, (min_val_self_trans - 50.0) / 45.0))
        )

        persist_norm = min(1.0, val_persist / 15.0)
        if val_persist < 4.0:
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
            "val_silhouette_component": round(sil_norm, 4),
            "val_davies_bouldin_component": round(db_norm, 4),
            "val_balance_component": round(bal_norm, 4),
            "val_self_transition_component": round(self_trans_norm, 4),
            "val_persistence_component": round(persist_norm, 4),
            "inner_train_stability_component": round(stab_norm, 4),
        }

    ranked = sorted(multi_k_rows, key=lambda r: (-r["selection_score"], r["k"]))
    best = ranked[0]
    best_k = int(best["k"])

    runner_up_text = ""
    if len(ranked) > 1:
        second = ranked[1]
        runner_up_text = (
            f" Runner-up k={second['k']} scored {second['selection_score']:.4f} "
            f"(val silhouette={second['val_silhouette_score']}, val DB={second['val_davies_bouldin_score']}, "
            f"val self-transition={second['val_self_transition_pct']}%, "
            f"val persistence={second['val_mean_persistence_bars']} bars, "
            f"min val share={second['min_val_cluster_share_pct']}%)."
        )

    rationale = (
        f"Holdout-isolated selection on Inner Train + Validation chose k={best_k} "
        f"(composite score {best['selection_score']:.4f} across k={[r['k'] for r in multi_k_rows]}; "
        f"0% holdout data used): "
        f"val silhouette={best['val_silhouette_score']}, inner-train DB={best['inner_train_davies_bouldin_score']} "
        f"(val DB={best['val_davies_bouldin_score']}), min val share={best['min_val_cluster_share_pct']}%, "
        f"val self-transition={best['val_self_transition_pct']}% (worst cluster={best['min_val_self_transition_pct']}%), "
        f"val mean persistence={best['val_mean_persistence_bars']} bars, "
        f"inner-train seed ARI={best['seed_stability_ari']}, prefix shift={best['prefix_refit_centroid_shift']}."
        f"{runner_up_text}"
    )
    return best_k, rationale


def _select_model_on_development(
    x_inner_train_raw: np.ndarray,
    x_val_raw: np.ndarray,
    *,
    k_candidates: Sequence[int],
    n_clusters: Optional[int],
    random_state: int,
) -> Tuple[int, int, str, str, List[Dict[str, Any]], Dict[int, Tuple[StandardScaler, KMeans]]]:
    """Run Stage A model selection strictly inside Development (Inner Train + Validation).

    Physically receives NO holdout data.
    """
    multi_k_rows: List[Dict[str, Any]] = []
    inner_models: Dict[int, Tuple[StandardScaler, KMeans]] = {}

    for k_cand in k_candidates:
        m_row, sc, km = _evaluate_candidate_k_on_validation(
            x_inner_train_raw,
            x_val_raw,
            k=k_cand,
            random_state=random_state,
        )
        multi_k_rows.append(m_row)
        inner_models[k_cand] = (sc, km)

    recommended_k, auto_rationale = select_optimal_k_v8_2(multi_k_rows)
    selected_k = recommended_k if n_clusters is None else int(n_clusters)
    selection_mode = "auto_data_driven_val_only" if n_clusters is None else "manual_override"

    for row in multi_k_rows:
        row["is_recommended"] = row["k"] == recommended_k
        row["is_selected"] = row["k"] == selected_k

    if selection_mode == "auto_data_driven_val_only":
        k_rationale = auto_rationale
    else:
        chosen_row = next(r for r in multi_k_rows if r["k"] == selected_k)
        k_rationale = (
            f"Manual override selected k={selected_k} (validation score {chosen_row['selection_score']:.4f}; "
            f"validation recommendation was k={recommended_k}). {auto_rationale}"
        )

    return recommended_k, selected_k, selection_mode, k_rationale, multi_k_rows, inner_models


def _run_internal_development_stability(
    x_dev_raw: np.ndarray,
    times_dev: np.ndarray,
    *,
    k: int,
    dev_ratio: float = DEFAULT_INNER_TRAIN_RATIO + DEFAULT_VALIDATION_RATIO,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Run strictly non-overlapping expanding-window stability INSIDE Development only.

    Holdout arrays are NOT accepted by this function.
    Partitions inside Development (length n_dev = dev_ratio of valid dataset):
      - Reference Anchor: [0 .. 50% of Dev)
      - DevFold 1:        Train [0 .. 57.14% of Dev) -> Eval [57.14% .. 78.57% of Dev)
      - DevFold 2:        Train [0 .. 78.57% of Dev) -> Eval [78.57% .. 100% of Dev)
    """
    dev_pct = _fmt_pct_ratio(dev_ratio)
    dev_range_lbl = f"[0..{dev_pct})"
    n_dev = len(x_dev_raw)
    if n_dev < max(200, k * 35):
        return {
            "scope": "development_only_strictly_prior_to_holdout",
            "dev_ratio": round(float(dev_ratio), 6),
            "dev_range_label": dev_range_lbl,
            "alignment_method": (
                "Hungarian optimal Euclidean matching on standardized centroids vs. "
                f"earlier [0..50% of Dev] anchor (strictly within Development {dev_range_lbl})"
            ),
            "reference_anchor": None,
            "strictly_within_development_verified": True,
            "strictly_non_overlapping_verified": True,
            "stability_metric_disclaimer": (
                "Internal development reproducibility % and ARI measure cluster-assignment consistency "
                f"across chronological refits strictly inside the {dev_range_lbl} development partition — "
                "NOT holdout evaluation and NOT price-prediction accuracy."
            ),
            "folds": [],
            "summary": None,
        }

    anchor_frac = 0.50
    fold1_tr_frac = 40.0 / 70.0
    fold1_ev_frac = 55.0 / 70.0
    anchor_end = int(n_dev * anchor_frac)
    cut_points = [
        (int(n_dev * fold1_tr_frac), int(n_dev * fold1_ev_frac)),
        (int(n_dev * fold1_ev_frac), n_dev),
    ]

    anchor_scaler = StandardScaler()
    x_anchor_s = anchor_scaler.fit_transform(x_dev_raw[:anchor_end])
    anchor_km = KMeans(n_clusters=k, n_init=12, max_iter=300, random_state=random_state)
    anchor_km.fit(x_anchor_s)
    anchor_labels_map = {cid: f"DevAnchor Cluster {chr(65 + cid)}" for cid in range(k)}

    reference_anchor = {
        "dev_fraction": anchor_frac,
        "dataset_fraction_approx": round(dev_ratio * anchor_frac, 4),
        "train_start_utc": str(times_dev[0]),
        "train_end_utc": str(times_dev[anchor_end - 1]),
        "train_bars": int(anchor_end),
        "strictly_precedes_all_dev_folds": True,
    }

    fold_rows: List[Dict[str, Any]] = []
    prev_scaler: StandardScaler = anchor_scaler
    prev_km: KMeans = anchor_km
    prev_mapping_to_anchor: Dict[int, int] = {cid: cid for cid in range(k)}
    prev_window_label = "DevAnchor [0..50% of Dev]"

    for fold_idx, (tr_end, ev_end) in enumerate(cut_points, start=1):
        if tr_end <= anchor_end or tr_end < k * 10 or (ev_end - tr_end) < k * 5:
            continue

        assert anchor_end < tr_end < ev_end <= n_dev, (
            "Internal stability fold must stay strictly inside Development with non-overlapping anchor."
        )
        assert str(times_dev[anchor_end - 1]) < str(times_dev[tr_end])
        assert str(times_dev[tr_end - 1]) < str(times_dev[tr_end])

        f_scaler = StandardScaler()
        x_tr_s = f_scaler.fit_transform(x_dev_raw[:tr_end])
        x_ev_raw = x_dev_raw[tr_end:ev_end]
        x_ev_s = f_scaler.transform(x_ev_raw)

        f_km = KMeans(n_clusters=k, n_init=12, max_iter=300, random_state=random_state)
        f_km.fit(x_tr_s)

        f_centroids_raw = f_scaler.inverse_transform(f_km.cluster_centers_)
        f_centroids_anchor_space = anchor_scaler.transform(f_centroids_raw)
        mapping, mean_shift, pair_shifts = align_clusters_by_centroids(
            anchor_km.cluster_centers_,
            f_centroids_anchor_space,
        )

        raw_ev_preds = f_km.predict(x_ev_s)
        aligned_ev_preds = np.array([mapping[int(c)] for c in raw_ev_preds], dtype=np.int64)
        anchor_ev_preds = anchor_km.predict(anchor_scaler.transform(x_ev_raw))

        prev_raw_ev = prev_km.predict(prev_scaler.transform(x_ev_raw))
        prev_aligned_ev = np.array([prev_mapping_to_anchor[int(c)] for c in prev_raw_ev], dtype=np.int64)

        ev_sil = _safe_silhouette_v8_2(x_ev_s, aligned_ev_preds, seed=random_state)
        ari_vs_anchor = round(float(adjusted_rand_score(anchor_ev_preds, aligned_ev_preds)), 4)
        repro_vs_anchor_pct = round(float(np.mean(anchor_ev_preds == aligned_ev_preds)) * 100.0, 2)
        ari_vs_prev = round(float(adjusted_rand_score(prev_aligned_ev, aligned_ev_preds)), 4)
        repro_vs_prev_pct = round(float(np.mean(prev_aligned_ev == aligned_ev_preds)) * 100.0, 2)

        trans = _compute_transition_stats(aligned_ev_preds, k, anchor_labels_map)
        ev_dist = {
            anchor_labels_map[cid]: round(float(np.mean(aligned_ev_preds == cid)) * 100.0, 2)
            for cid in range(k)
        }

        fold_rows.append(
            {
                "fold": fold_idx,
                "train_start_utc": str(times_dev[0]),
                "train_end_utc": str(times_dev[tr_end - 1]),
                "train_bars": int(tr_end),
                "train_dev_fraction": round(tr_end / n_dev, 4),
                "eval_start_utc": str(times_dev[tr_end]),
                "eval_end_utc": str(times_dev[ev_end - 1]),
                "eval_bars": int(ev_end - tr_end),
                "eval_dev_fraction": round((ev_end - tr_end) / n_dev, 4),
                "reference_model_train_end_utc": reference_anchor["train_end_utc"],
                "prior_window_label": prev_window_label,
                "zero_overlap_verified": True,
                "strictly_within_development": True,
                "eval_silhouette_score": ev_sil,
                "mean_centroid_shift": mean_shift,
                "per_cluster_centroid_shift": pair_shifts,
                "label_mapping_applied": {str(src): int(dst) for src, dst in mapping.items()},
                "agreement_with_anchor_ari": ari_vs_anchor,
                "aligned_label_exact_match_pct": repro_vs_anchor_pct,
                "prior_window_agreement_ari": ari_vs_prev,
                "prior_window_reproducibility_pct": repro_vs_prev_pct,
                "eval_transition_rate_pct": trans["transition_rate_pct"],
                "eval_self_transition_pct": trans["self_transition_pct"],
                "eval_mean_persistence_bars": trans["mean_persistence_bars"],
                "eval_regime_shares_pct": ev_dist,
            }
        )

        prev_scaler = f_scaler
        prev_km = f_km
        prev_mapping_to_anchor = mapping
        prev_window_label = f"DevFold {fold_idx} [0..{round((tr_end / n_dev) * 100.0, 1)}% of Dev]"

    sils = [r["eval_silhouette_score"] for r in fold_rows if r["eval_silhouette_score"] is not None]
    summary = {
        "folds_evaluated": len(fold_rows),
        "strictly_within_development": True,
        "strictly_non_overlapping": True,
        "dev_ratio": round(float(dev_ratio), 6),
        "dev_range_label": dev_range_lbl,
        "mean_eval_silhouette": round(float(np.mean(sils)), 4) if sils else None,
        "mean_centroid_shift": round(float(np.mean([r["mean_centroid_shift"] for r in fold_rows])), 4) if fold_rows else None,
        "mean_agreement_ari": round(float(np.mean([r["agreement_with_anchor_ari"] for r in fold_rows])), 4) if fold_rows else None,
        "mean_aligned_exact_match_pct": round(float(np.mean([r["aligned_label_exact_match_pct"] for r in fold_rows])), 2) if fold_rows else None,
        "mean_prior_window_ari": round(float(np.mean([r["prior_window_agreement_ari"] for r in fold_rows])), 4) if fold_rows else None,
        "mean_prior_window_reproducibility_pct": round(float(np.mean([r["prior_window_reproducibility_pct"] for r in fold_rows])), 2) if fold_rows else None,
        "mean_eval_self_transition_pct": round(float(np.mean([r["eval_self_transition_pct"] for r in fold_rows])), 2) if fold_rows else None,
        "mean_eval_persistence_bars": round(float(np.mean([r["eval_mean_persistence_bars"] for r in fold_rows])), 2) if fold_rows else None,
    }
    return {
        "scope": "development_only_strictly_prior_to_holdout",
        "dev_ratio": round(float(dev_ratio), 6),
        "dev_range_label": dev_range_lbl,
        "alignment_method": (
            "Hungarian optimal Euclidean matching (scipy.optimize.linear_sum_assignment) on standardized centroids "
            f"against earlier [0..50% of Dev] anchor model (strictly within Development {dev_range_lbl})"
        ),
        "reference_anchor": reference_anchor,
        "strictly_within_development_verified": True,
        "strictly_non_overlapping_verified": True,
        "stability_metric_disclaimer": (
            "Internal development reproducibility % and ARI measure cluster-assignment consistency "
            f"across chronological refits strictly inside the {dev_range_lbl} development partition — "
            "NOT holdout evaluation and NOT price-prediction accuracy."
        ),
        "folds": fold_rows,
        "summary": summary,
    }


def evaluate_frozen_model_on_holdout(
    frozen_scaler: Any,
    frozen_kmeans: Any,
    *,
    x_holdout_raw: np.ndarray,
    times_holdout: np.ndarray,
    cluster_labels_map: Dict[int, str],
    random_state: int = 42,
    holdout_provenance: str = "retrospective_historical_holdout_algorithmically_locked",
    inner_train_model: Optional[Tuple[Any, Any]] = None,
    split_spec: Optional[ChronologicalSplitSpec] = None,
) -> Tuple[Dict[str, Any], np.ndarray]:
    """Single-pass read-only evaluation on locked holdout using strictly transform() and predict().

    NEVER fits scalers, NEVER fits K-Means, NEVER selects K, and NEVER updates
    interpretation thresholds or labels.
    """
    if len(x_holdout_raw) == 0:
        raise ValueError("x_holdout_raw must contain at least one row for holdout evaluation.")
    if len(x_holdout_raw) != len(times_holdout):
        raise ValueError("x_holdout_raw and times_holdout must have equal length.")

    k = int(frozen_kmeans.n_clusters)
    x_holdout_scaled = frozen_scaler.transform(x_holdout_raw)
    holdout_labels = np.asarray(frozen_kmeans.predict(x_holdout_scaled), dtype=np.int64)

    holdout_sil = _safe_silhouette_v8_2(x_holdout_scaled, holdout_labels, seed=random_state)
    holdout_db = (
        round(float(davies_bouldin_score(x_holdout_scaled, holdout_labels)), 4)
        if len(np.unique(holdout_labels)) >= 2
        else None
    )
    holdout_ch = (
        round(float(calinski_harabasz_score(x_holdout_scaled, holdout_labels)), 2)
        if len(np.unique(holdout_labels)) >= 2
        else None
    )

    n_ho = len(holdout_labels)
    counts = [int(np.sum(holdout_labels == cid)) for cid in range(k)]
    shares = [round((c / n_ho) * 100.0, 2) if n_ho > 0 else 0.0 for c in counts]
    min_share = min(shares) if shares else 0.0

    trans_holdout = _compute_transition_stats(holdout_labels, k, cluster_labels_map)
    self_rows = [r["self_transition_pct"] for r in trans_holdout["matrix"] if r["total_steps"] > 0]
    min_self_trans = round(min(self_rows), 2) if self_rows else 0.0

    # Optional forward-drift check comparing inner-train model vs frozen development model
    # on the identical holdout rows, aligned strictly via training centroids (no holdout fitting).
    forward_drift: Optional[Dict[str, Any]] = None
    if inner_train_model is not None:
        inner_scaler, inner_km = inner_train_model
        inner_centroids_raw = inner_scaler.inverse_transform(inner_km.cluster_centers_)
        inner_centroids_dev_space = frozen_scaler.transform(inner_centroids_raw)
        mapping, mean_shift, pair_shifts = align_clusters_by_centroids(
            frozen_kmeans.cluster_centers_,
            inner_centroids_dev_space,
        )
        inner_ho_raw = np.asarray(
            inner_km.predict(inner_scaler.transform(x_holdout_raw)),
            dtype=np.int64,
        )
        inner_ho_aligned = np.array([mapping[int(c)] for c in inner_ho_raw], dtype=np.int64)
        drift_ari = round(float(adjusted_rand_score(holdout_labels, inner_ho_aligned)), 4)
        drift_repro_pct = round(float(np.mean(holdout_labels == inner_ho_aligned)) * 100.0, 2)
        if split_spec is not None:
            inner_pct = _fmt_pct_ratio(split_spec.inner_train_ratio)
            dev_pct = _fmt_pct_ratio(split_spec.inner_train_ratio + split_spec.val_ratio)
            comp_label = (
                f"Inner-Train [0..{inner_pct}) vs. Frozen Development [0..{dev_pct}) "
                f"evaluated on Locked Holdout [{dev_pct}..100%)"
            )
            drift_boundaries: Dict[str, Any] = {
                "inner_train_start_utc": split_spec.inner_train_start_utc,
                "inner_train_end_utc": split_spec.inner_train_end_utc,
                "development_start_utc": split_spec.dev_start_utc,
                "development_end_utc": split_spec.dev_end_utc,
                "holdout_start_utc": str(times_holdout[0]),
                "holdout_end_utc": str(times_holdout[-1]),
            }
        else:
            comp_label = "Inner-Train model vs. Frozen Development model evaluated on Locked Holdout"
            drift_boundaries = {
                "holdout_start_utc": str(times_holdout[0]),
                "holdout_end_utc": str(times_holdout[-1]),
            }
        forward_drift = {
            "scope": "forward_drift_transform_and_predict_only",
            "comparison": comp_label,
            "alignment_basis": "Training centroids only (Hungarian optimal Euclidean matching)",
            **drift_boundaries,
            "mean_centroid_shift": mean_shift,
            "per_cluster_centroid_shift": pair_shifts,
            "agreement_ari": drift_ari,
            "aligned_label_exact_match_pct": drift_repro_pct,
        }

    report = {
        "evaluation_mode": "transform_and_predict_only_zero_fitting",
        "holdout_provenance": holdout_provenance,
        "holdout_start_utc": str(times_holdout[0]),
        "holdout_end_utc": str(times_holdout[-1]),
        "holdout_bars": int(n_ho),
        "n_clusters": k,
        "silhouette_score": holdout_sil,
        "davies_bouldin_score": holdout_db,
        "calinski_harabasz_score": holdout_ch,
        "cluster_sizes": counts,
        "cluster_shares_pct": shares,
        "min_cluster_share_pct": min_share,
        "self_transition_pct": trans_holdout["self_transition_pct"],
        "min_cluster_self_transition_pct": min_self_trans,
        "transition_rate_pct": trans_holdout["transition_rate_pct"],
        "mean_persistence_bars": trans_holdout["mean_persistence_bars"],
        "transition_matrix": trans_holdout,
        "forward_drift_vs_inner_train": forward_drift,
    }
    return report, holdout_labels


@dataclass
class TrainedRegimeModelBundleV82:
    """Serializable B8.2 model bundle with strict 3-way split reporting."""

    scaler: StandardScaler
    kmeans: KMeans
    feature_names: List[str]
    metadata: Dict[str, Any]
    split_spec: Dict[str, Any]
    cluster_profiles: List[Dict[str, Any]]
    multi_k_comparison: List[Dict[str, Any]]
    k_selection_rationale: str
    development_metrics: Dict[str, Any]
    validation_metrics: Dict[str, Any]
    holdout_evaluation: Dict[str, Any]
    transition_development: Dict[str, Any]
    transition_holdout: Dict[str, Any]
    internal_development_stability: Dict[str, Any]
    b7_comparison_by_split: Dict[str, Any]


def train_regime_model_v8_2(
    df: pd.DataFrame,
    *,
    n_clusters: Optional[int] = None,
    compare_k: Sequence[int] = DEFAULT_COMPARE_K,
    inner_train_ratio: float = DEFAULT_INNER_TRAIN_RATIO,
    val_ratio: float = DEFAULT_VALIDATION_RATIO,
    holdout_ratio: float = DEFAULT_HOLDOUT_RATIO,
    random_state: int = 42,
    dataset_name: str = "COINBASE_BTCUSD_15m.csv",
    holdout_provenance: str = "retrospective_historical_holdout_algorithmically_locked",
) -> Tuple[TrainedRegimeModelBundleV82, CausalFeatureBundle, np.ndarray]:
    """Train B8.2 K-Means regime detector with strict 3-way chronological isolation.

    Execution sequence:
      Stage A: Select K on Inner Train [0..50%) + Validation [50..70%) ONLY (0% holdout).
      Stage B: Run internal expanding-window stability strictly inside Development [0..70%).
      Stage C: Refit StandardScaler + KMeans(selected_k) ONCE on full Development [0..70%)
               and compute cluster interpretations using strictly Development statistics.
      Stage D: Evaluate the frozen model ONCE on Locked Final Holdout [70..100%) using
               strictly transform() and predict().
    """
    if n_clusters is not None and not (2 <= n_clusters <= 8):
        raise ValueError("n_clusters must be between 2 and 8.")

    validate_split_ratios(inner_train_ratio, val_ratio, holdout_ratio)

    k_candidates = sorted(
        {int(c) for c in compare_k if 2 <= int(c) <= 8}
        | ({int(n_clusters)} if n_clusters is not None else set())
    )
    if not k_candidates:
        raise ValueError("compare_k must include at least one valid cluster count in [2, 8].")
    max_k = max(k_candidates)

    # Causal feature engineering preserving the 199-bar warm-up
    feat_bundle = build_causal_regime_features(df)
    valid_indices = np.flatnonzero(feat_bundle.valid_mask)
    times_valid = feat_bundle.frame.loc[valid_indices, "time"].to_numpy()
    x_valid_raw = feat_bundle.frame.loc[valid_indices, MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)

    split_spec = compute_three_way_chronological_split(
        valid_indices,
        times_valid,
        total_bars=feat_bundle.total_bars,
        warmup_bars=feat_bundle.warmup_bars,
        inner_train_ratio=inner_train_ratio,
        val_ratio=val_ratio,
        holdout_ratio=holdout_ratio,
        max_k=max_k,
    )

    # Physical partition slicing — holdout is withheld from Stages A, B, and C
    x_inner_train_raw = x_valid_raw[: split_spec.inner_train_end_pos]
    x_val_raw = x_valid_raw[split_spec.inner_train_end_pos : split_spec.dev_end_pos]
    x_dev_raw = x_valid_raw[: split_spec.dev_end_pos]
    times_dev = times_valid[: split_spec.dev_end_pos]

    # Stage A: Model selection strictly on Inner Train + Validation (ZERO holdout data)
    (
        recommended_k,
        selected_k,
        selection_mode,
        k_rationale,
        multi_k_rows,
        inner_models,
    ) = _select_model_on_development(
        x_inner_train_raw,
        x_val_raw,
        k_candidates=k_candidates,
        n_clusters=n_clusters,
        random_state=random_state,
    )

    # Stage B: Internal expanding-window stability strictly inside Development
    dev_ratio = round(split_spec.inner_train_ratio + split_spec.val_ratio, 6)
    dev_pct = _fmt_pct_ratio(dev_ratio)
    inner_pct = _fmt_pct_ratio(split_spec.inner_train_ratio)
    val_pct = _fmt_pct_ratio(split_spec.val_ratio)
    ho_pct = _fmt_pct_ratio(split_spec.holdout_ratio)

    internal_stability = _run_internal_development_stability(
        x_dev_raw,
        times_dev,
        k=selected_k,
        dev_ratio=dev_ratio,
        random_state=random_state,
    )

    # Stage C: Final single Development refit on [0..70%) after K and thresholds are frozen
    dev_scaler = StandardScaler()
    x_dev_scaled = dev_scaler.fit_transform(x_dev_raw)
    dev_km = KMeans(n_clusters=selected_k, n_init=15, max_iter=300, random_state=random_state)
    dev_labels = np.asarray(dev_km.fit_predict(x_dev_scaled), dtype=np.int64)

    temp_map = {cid: f"Cluster {cid}" for cid in range(selected_k)}
    trans_dev_raw = _compute_transition_stats(dev_labels, selected_k, temp_map)
    dev_self_trans_pcts = [r["self_transition_pct"] for r in trans_dev_raw["matrix"]]
    dev_mean_runs = [r["mean_persistence_bars"] for r in trans_dev_raw["matrix"]]

    centroids_scaled = dev_km.cluster_centers_
    centroids_raw = dev_scaler.inverse_transform(centroids_scaled)
    dev_counts = [int(np.sum(dev_labels == cid)) for cid in range(selected_k)]

    # Cluster interpretation uses STRICTLY Development data (never holdout)
    cluster_profiles = interpret_clusters(
        centroids_scaled=centroids_scaled,
        centroids_raw=centroids_raw,
        feature_names=MODEL_FEATURE_NAMES,
        train_counts=dev_counts,
        train_self_transition_pcts=dev_self_trans_pcts,
        train_mean_persistence_bars=dev_mean_runs,
    )
    cluster_labels_map = {p["cluster_id"]: p["label"] for p in cluster_profiles}

    trans_dev = _compute_transition_stats(dev_labels, selected_k, cluster_labels_map)
    dev_sil = _safe_silhouette_v8_2(x_dev_scaled, dev_labels, seed=random_state)
    dev_db = (
        round(float(davies_bouldin_score(x_dev_scaled, dev_labels)), 4)
        if len(np.unique(dev_labels)) >= 2
        else None
    )
    dev_ch = (
        round(float(calinski_harabasz_score(x_dev_scaled, dev_labels)), 2)
        if len(np.unique(dev_labels)) >= 2
        else None
    )
    dev_shares = [round((c / len(dev_labels)) * 100.0, 2) for c in dev_counts]

    development_metrics = {
        "scope": "in_sample_development_fit",
        "start_utc": split_spec.dev_start_utc,
        "end_utc": split_spec.dev_end_utc,
        "bars": split_spec.dev_bars,
        "silhouette_score": dev_sil,
        "davies_bouldin_score": dev_db,
        "calinski_harabasz_score": dev_ch,
        "cluster_sizes": dev_counts,
        "cluster_shares_pct": dev_shares,
        "min_cluster_share_pct": min(dev_shares) if dev_shares else 0.0,
        "self_transition_pct": trans_dev["self_transition_pct"],
        "transition_rate_pct": trans_dev["transition_rate_pct"],
        "mean_persistence_bars": trans_dev["mean_persistence_bars"],
    }

    selected_val_row = next(r for r in multi_k_rows if r["k"] == selected_k)
    validation_metrics = {
        "scope": "chronological_validation_model_selection",
        "start_utc": split_spec.val_start_utc,
        "end_utc": split_spec.val_end_utc,
        "bars": split_spec.val_bars,
        "selected_k": selected_k,
        "selection_score": selected_val_row["selection_score"],
        "silhouette_score": selected_val_row["val_silhouette_score"],
        "davies_bouldin_score": selected_val_row["val_davies_bouldin_score"],
        "cluster_sizes": selected_val_row["val_cluster_sizes"],
        "cluster_shares_pct": selected_val_row["val_cluster_shares_pct"],
        "min_cluster_share_pct": selected_val_row["min_val_cluster_share_pct"],
        "self_transition_pct": selected_val_row["val_self_transition_pct"],
        "min_cluster_self_transition_pct": selected_val_row["min_val_self_transition_pct"],
        "mean_persistence_bars": selected_val_row["val_mean_persistence_bars"],
    }

    # Stage D: Single-pass read-only evaluation on Locked Final Holdout
    x_holdout_raw = x_valid_raw[split_spec.dev_end_pos :]
    times_holdout = times_valid[split_spec.dev_end_pos :]

    holdout_eval, holdout_labels = evaluate_frozen_model_on_holdout(
        dev_scaler,
        dev_km,
        x_holdout_raw=x_holdout_raw,
        times_holdout=times_holdout,
        cluster_labels_map=cluster_labels_map,
        random_state=random_state,
        holdout_provenance=holdout_provenance,
        inner_train_model=inner_models[selected_k],
        split_spec=split_spec,
    )

    ml_labels_full = np.full(len(df), -1, dtype=np.int64)
    ml_labels_full[valid_indices[: split_spec.dev_end_pos]] = dev_labels
    ml_labels_full[valid_indices[split_spec.dev_end_pos :]] = holdout_labels

    # Separate per-split B7 comparisons (explicitly enforcing Dev/Holdout mask disjointness)
    b7_trend, b7_vol, b7_ready = classify_causal_market_regimes(df)
    mask_dev = np.zeros(len(df), dtype=bool)
    mask_dev[valid_indices[: split_spec.dev_end_pos]] = True
    mask_val = np.zeros(len(df), dtype=bool)
    mask_val[valid_indices[split_spec.inner_train_end_pos : split_spec.dev_end_pos]] = True
    mask_ho = np.zeros(len(df), dtype=bool)
    mask_ho[valid_indices[split_spec.dev_end_pos :]] = True

    assert not bool(np.any(mask_dev & mask_ho)), "Development and Final Holdout B7 masks must be disjoint."
    assert not bool(np.any(mask_val & mask_ho)), "Validation and Final Holdout B7 masks must be disjoint."

    b7_comparison_by_split = {
        "development": {
            "split_scope": f"in_sample_development [0..{dev_pct})",
            "split_pct": round(dev_ratio * 100.0, 2),
            "start_utc": split_spec.dev_start_utc,
            "end_utc": split_spec.dev_end_utc,
            "label_source": "final_development_refit_model_in_sample",
            "is_in_sample_for_final_model": True,
            **_compute_b7_comparison(
                ml_labels_full, mask_dev, b7_trend, b7_vol, b7_ready, selected_k, cluster_labels_map
            ),
        },
        "validation": {
            "split_scope": f"validation_window_refit_labels [{inner_pct}..{dev_pct})",
            "split_pct": round(split_spec.val_ratio * 100.0, 2),
            "start_utc": split_spec.val_start_utc,
            "end_utc": split_spec.val_end_utc,
            "label_source": "final_development_refit_model_in_sample",
            "is_in_sample_for_final_model": True,
            "scope_note": (
                "Uses cluster labels from the final Development-refitted model (in-sample on this "
                "validation window — NOT out-of-sample validation predictions)."
            ),
            **_compute_b7_comparison(
                ml_labels_full, mask_val, b7_trend, b7_vol, b7_ready, selected_k, cluster_labels_map
            ),
        },
        "final_holdout": {
            "split_scope": f"locked_final_holdout [{dev_pct}..100%)",
            "split_pct": round(split_spec.holdout_ratio * 100.0, 2),
            "start_utc": split_spec.holdout_start_utc,
            "end_utc": split_spec.holdout_end_utc,
            "label_source": "frozen_development_model_transform_predict_only",
            "is_in_sample_for_final_model": False,
            "holdout_provenance": holdout_provenance,
            **_compute_b7_comparison(
                ml_labels_full, mask_ho, b7_trend, b7_vol, b7_ready, selected_k, cluster_labels_map
            ),
        },
    }

    source_label = (
        str(df["source"].iloc[0]) if ("source" in df.columns and len(df) > 0) else "COINBASE:BTC-USD"
    )
    metadata = {
        "model_version": MODEL_VERSION_V8_2,
        "feature_set_version": FEATURE_SET_VERSION,
        "model_type": "KMeans",
        "scaler_type": (
            f"StandardScaler (candidate fit on Inner Train [0..{inner_pct}) only; "
            f"final refit once on Development [0..{dev_pct}) only)"
        ),
        "split_summary_label": f"Inner Train {inner_pct} / Validation {val_pct} / Locked Final Holdout {ho_pct}",
        "n_clusters": selected_k,
        "recommended_k": recommended_k,
        "selection_mode": selection_mode,
        "holdout_used_in_k_selection": False,
        "holdout_provenance": holdout_provenance,
        "random_state": random_state,
        "trained_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_label": source_label,
        "is_exact_tradingview_crypto_btcusd": False,
        "dataset_file": dataset_name,
        "total_bars": feat_bundle.total_bars,
        "warmup_bars": feat_bundle.warmup_bars,
        "valid_bars": feat_bundle.valid_bars,
        "invalid_after_warmup": feat_bundle.invalid_after_warmup,
        **split_spec.to_metadata_dict(),
        "feature_names": list(MODEL_FEATURE_NAMES),
        "feature_descriptions": FEATURE_DESCRIPTIONS,
        "tradingview_parity_status": "UNVERIFIED",
        "predictive_claim_disclaimer": (
            "Unsupervised K-Means clustering describes contemporaneous completed-candle market state only. "
            "It does NOT predict future Bitcoin price movements and is NOT an automated trading signal."
        ),
    }

    bundle = TrainedRegimeModelBundleV82(
        scaler=dev_scaler,
        kmeans=dev_km,
        feature_names=list(MODEL_FEATURE_NAMES),
        metadata=metadata,
        split_spec=split_spec.to_metadata_dict(),
        cluster_profiles=cluster_profiles,
        multi_k_comparison=multi_k_rows,
        k_selection_rationale=k_rationale,
        development_metrics=development_metrics,
        validation_metrics=validation_metrics,
        holdout_evaluation=holdout_eval,
        transition_development=trans_dev,
        transition_holdout=holdout_eval["transition_matrix"],
        internal_development_stability=internal_stability,
        b7_comparison_by_split=b7_comparison_by_split,
    )
    return bundle, feat_bundle, ml_labels_full


def classify_historical_regimes_v8_2(
    df: pd.DataFrame,
    bundle: TrainedRegimeModelBundleV82,
) -> Tuple[CausalFeatureBundle, np.ndarray]:
    """Read-only inference using a frozen B8.2 scaler and KMeans (zero refitting)."""
    feat_bundle = build_causal_regime_features(df)
    labels = np.full(len(df), -1, dtype=np.int64)
    valid_indices = np.flatnonzero(feat_bundle.valid_mask)
    if len(valid_indices) == 0:
        return feat_bundle, labels

    x_raw = feat_bundle.frame.loc[valid_indices, bundle.feature_names].to_numpy(dtype=np.float64)
    x_scaled = bundle.scaler.transform(x_raw)
    labels[valid_indices] = bundle.kmeans.predict(x_scaled)
    return feat_bundle, labels


def evaluate_prospective_holdout_v8_2(
    df_with_history: pd.DataFrame,
    bundle: TrainedRegimeModelBundleV82,
    *,
    prospective_start_utc: str,
    random_state: int = 42,
) -> Tuple[Dict[str, Any], np.ndarray]:
    """Evaluate a frozen B8.2 bundle strictly on future bars > holdout_end_utc without refitting."""
    prosp_ts = _parse_utc_timestamp(prospective_start_utc, field_name="prospective_start_utc")
    holdout_end_raw = bundle.metadata.get("holdout_end_utc") or bundle.split_spec.get("holdout_end_utc")
    holdout_end_ts = _parse_utc_timestamp(str(holdout_end_raw or ""), field_name="bundle.holdout_end_utc")

    if prosp_ts <= holdout_end_ts:
        raise ValueError(
            f"prospective_start_utc ({prosp_ts.strftime('%Y-%m-%dT%H:%M:%SZ')}) must be strictly "
            f"after the model's existing holdout_end_utc ({holdout_end_ts.strftime('%Y-%m-%dT%H:%M:%SZ')}). "
            "Retrospective historical timestamps must never be labeled 'prospective_untouched_holdout'."
        )

    feat_bundle = build_causal_regime_features(df_with_history)
    valid_indices = np.flatnonzero(feat_bundle.valid_mask)
    times_valid = feat_bundle.frame.loc[valid_indices, "time"].to_numpy()
    parsed_valid = _validate_strictly_monotonic_utc(
        times_valid,
        context="evaluate_prospective_holdout_v8_2",
    )

    prospective_mask = np.asarray(parsed_valid >= prosp_ts, dtype=bool)
    prospective_valid_indices = valid_indices[prospective_mask]
    if len(prospective_valid_indices) == 0:
        raise ValueError(
            f"No valid post-warmup bars found at or after '{prosp_ts.strftime('%Y-%m-%dT%H:%M:%SZ')}'."
        )

    x_prosp_raw = feat_bundle.frame.loc[prospective_valid_indices, bundle.feature_names].to_numpy(
        dtype=np.float64
    )
    times_prosp = feat_bundle.frame.loc[prospective_valid_indices, "time"].to_numpy()
    cluster_labels_map = {p["cluster_id"]: p["label"] for p in bundle.cluster_profiles}

    return evaluate_frozen_model_on_holdout(
        bundle.scaler,
        bundle.kmeans,
        x_holdout_raw=x_prosp_raw,
        times_holdout=times_prosp,
        cluster_labels_map=cluster_labels_map,
        random_state=random_state,
        holdout_provenance="prospective_untouched_holdout",
        inner_train_model=None,
    )


def compute_b5_strategy_performance_by_regime_v8_2(
    df: pd.DataFrame,
    *,
    ml_labels_full: np.ndarray,
    bundle: TrainedRegimeModelBundleV82,
    exit_profile: str = "scaled_33_33_34",
    dataset_path: str = "COINBASE_BTCUSD_15m.csv",
) -> Dict[str, Any]:
    """Attribute unmodified B5 BUY/SELL/Combined trades separately across Train, Validation, and Holdout."""
    exec_cfg = ExecutionConfig(exit_profile=exit_profile)
    report = run_backtest(
        df,
        signal_config=SmartTrendConfig(),
        execution_config=exec_cfg,
        dataset_path=dataset_path,
    )
    k = int(bundle.metadata["n_clusters"])
    cluster_labels_map = {p["cluster_id"]: p["label"] for p in bundle.cluster_profiles}
    sp = bundle.split_spec
    val_start = int(sp["val_start_raw_idx"])
    ho_start = int(sp["holdout_start_raw_idx"])

    inner_ratio = float(sp["inner_train_ratio"])
    val_ratio = float(sp["val_ratio"])
    dev_ratio = float(sp.get("dev_ratio", round(inner_ratio + val_ratio, 6)))
    ho_ratio = float(sp["holdout_ratio"])

    inner_pct = _fmt_pct_ratio(inner_ratio)
    dev_pct = _fmt_pct_ratio(dev_ratio)

    def _slice_range(
        lo: int,
        hi: Optional[int],
        *,
        mode_label: str,
        start_utc: str,
        end_utc: str,
        split_pct: float,
    ) -> Dict[str, Any]:
        def _in_range(t: ExecutedTrade) -> bool:
            return t.signal_bar_index >= lo and (hi is None or t.signal_bar_index < hi)

        buy_list = [t for t in report.buy_only_trades if _in_range(t)]
        sell_list = [t for t in report.sell_only_trades if _in_range(t)]
        comb_list = [t for t in report.trades if _in_range(t)]

        def _by_cluster(t_list: Sequence[ExecutedTrade], scope: str) -> List[Dict[str, Any]]:
            rows = []
            for cid in range(k):
                subset = [
                    t
                    for t in t_list
                    if 0 <= t.signal_bar_index < len(ml_labels_full)
                    and int(ml_labels_full[t.signal_bar_index]) == cid
                ]
                rows.append(
                    _aggregate_trades_for_cluster(
                        subset,
                        cluster_id=cid,
                        label=cluster_labels_map[cid],
                        scope=scope,
                    )
                )
            return rows

        return {
            "attribution_scope": mode_label,
            "start_utc": start_utc,
            "end_utc": end_utc,
            "split_pct": round(float(split_pct), 2),
            "assignment_rule": "signal_bar_index",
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
            "Trades are assigned to splits and regimes strictly by signal_bar_index on frozen post-hoc cluster labels. "
            "A trade opened near the end of Validation may close during the opening bars of the Holdout period; "
            "this is a trade-lifecycle accounting boundary and does NOT represent ML model leakage. "
            "Per-regime slices are descriptive historical attributions, not standalone regime-filtered accounts."
        ),
        "inner_train": _slice_range(
            0,
            val_start,
            mode_label=f"IN-SAMPLE INNER TRAIN [0..{inner_pct}) — REFIT DEVELOPMENT LABELS",
            start_utc=sp["inner_train_start_utc"],
            end_utc=sp["inner_train_end_utc"],
            split_pct=inner_ratio * 100.0,
        ),
        "validation": _slice_range(
            val_start,
            ho_start,
            mode_label=f"CHRONOLOGICAL VALIDATION [{inner_pct}..{dev_pct}) — USED IN K SELECTION (REFIT DEVELOPMENT LABELS)",
            start_utc=sp["val_start_utc"],
            end_utc=sp["val_end_utc"],
            split_pct=val_ratio * 100.0,
        ),
        "development": _slice_range(
            0,
            ho_start,
            mode_label=f"IN-SAMPLE DEVELOPMENT [0..{dev_pct}) — FINAL MODEL FIT WINDOW",
            start_utc=sp["dev_start_utc"],
            end_utc=sp["dev_end_utc"],
            split_pct=dev_ratio * 100.0,
        ),
        "final_holdout": _slice_range(
            ho_start,
            None,
            mode_label=f"LOCKED FINAL HOLDOUT [{dev_pct}..100%) — {bundle.metadata.get('holdout_provenance')}",
            start_utc=sp["holdout_start_utc"],
            end_utc=sp["holdout_end_utc"],
            split_pct=ho_ratio * 100.0,
        ),
    }
