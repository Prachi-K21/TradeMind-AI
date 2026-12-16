"""Evidence-based cluster interpretation and centroid alignment (Module B8.1).

B8.1 Methodology Corrections (per b8_independent_audit.md):
- Explicitly separates ``trend_classification`` from ``volatility_classification``
  on every cluster profile rather than collapsing both into one threshold branch.
- Lowers elevated-volatility qualifier to ``vol_z >= +0.45`` (``High Volatility``
  for ``vol_z >= +0.85``, ``Elevated Volatility`` for ``0.45 <= vol_z < 0.85``,
  ``Low Volatility`` for ``vol_z <= -0.30``) so volatile bullish bursts are never
  misrepresented as calm trends.
- Never forces bullish/bearish labels when directional evidence is ambiguous.
- Incorporates training-window regime persistence (``self_transition_pct``) into
  cluster confidence scoring so rapidly flickering clusters (<60% self-transition)
  are explicitly downgraded to Low confidence.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment

CLUSTER_LETTERS = ["A", "B", "C", "D", "E", "F", "G", "H"]


def align_clusters_by_centroids(
    reference_centroids: np.ndarray,
    candidate_centroids: np.ndarray,
) -> Tuple[Dict[int, int], float, List[float]]:
    """Map candidate cluster IDs onto reference cluster IDs via Hungarian matching."""
    ref = np.asarray(reference_centroids, dtype=np.float64)
    cand = np.asarray(candidate_centroids, dtype=np.float64)
    if ref.shape != cand.shape:
        raise ValueError(f"Centroid shapes must match for alignment: {ref.shape} vs {cand.shape}")

    k = ref.shape[0]
    diff = cand[:, None, :] - ref[None, :, :]
    cost_matrix = np.linalg.norm(diff, axis=2)

    row_ind, col_ind = linear_sum_assignment(cost_matrix)
    mapping: Dict[int, int] = {}
    pair_distances_by_ref = [0.0] * k
    for c_idx, r_idx in zip(row_ind, col_ind):
        mapping[int(c_idx)] = int(r_idx)
        pair_distances_by_ref[int(r_idx)] = round(float(cost_matrix[c_idx, r_idx]), 4)

    mean_dist = round(float(np.mean(pair_distances_by_ref)), 4) if k > 0 else 0.0
    return mapping, mean_dist, pair_distances_by_ref


def interpret_clusters(
    *,
    centroids_scaled: np.ndarray,
    centroids_raw: np.ndarray,
    feature_names: List[str],
    train_counts: List[int],
    train_self_transition_pcts: Optional[Sequence[float]] = None,
    train_mean_persistence_bars: Optional[Sequence[float]] = None,
) -> List[Dict[str, Any]]:
    """Derive separated trend/volatility classifications and persistence-aware confidence."""
    k = centroids_scaled.shape[0]
    total_train = sum(train_counts)
    f_idx = {name: i for i, name in enumerate(feature_names)}

    def _z(cid: int, feat: str) -> float:
        return float(centroids_scaled[cid, f_idx[feat]]) if feat in f_idx else 0.0

    def _raw(cid: int, feat: str) -> float:
        return float(centroids_raw[cid, f_idx[feat]]) if feat in f_idx else 0.0

    if k > 1:
        pdist = np.linalg.norm(
            centroids_scaled[:, None, :] - centroids_scaled[None, :, :],
            axis=2,
        )
        np.fill_diagonal(pdist, np.inf)
        nearest_sep = np.min(pdist, axis=1)
    else:
        nearest_sep = np.array([0.0])

    raw_labels: List[str] = []
    profiles: List[Dict[str, Any]] = []

    for cid in range(k):
        letter = CLUSTER_LETTERS[cid] if cid < len(CLUSTER_LETTERS) else str(cid)
        share_pct = round((train_counts[cid] / total_train) * 100.0, 2) if total_train > 0 else 0.0

        z_ema9_21 = _z(cid, "ema_9_21_gap_pct")
        z_ema21_50 = _z(cid, "ema_21_50_gap_pct")
        z_ema50_200 = _z(cid, "ema_50_200_gap_pct")
        z_rsi = _z(cid, "rsi_14")
        z_ret16 = _z(cid, "rolling_return_16_pct")
        z_atr = _z(cid, "atr_14_pct")
        z_rvol = _z(cid, "realized_vol_20_pct")
        z_adx = _z(cid, "adx_14")
        z_vol_chg = _z(cid, "volume_change_20_log")

        raw_ema21_50 = _raw(cid, "ema_21_50_gap_pct")
        raw_ema50_200 = _raw(cid, "ema_50_200_gap_pct")
        raw_rsi = _raw(cid, "rsi_14")
        raw_adx = _raw(cid, "adx_14")
        raw_atr_pct = _raw(cid, "atr_14_pct")
        raw_rvol = _raw(cid, "realized_vol_20_pct")
        raw_ret16 = _raw(cid, "rolling_return_16_pct")

        trend_z = float(np.mean([z_ema9_21, z_ema21_50, z_ema50_200, z_rsi, z_ret16]))
        vol_z = float(np.mean([z_atr, z_rvol]))

        signs = [
            1 if z_ema9_21 > 0.1 else (-1 if z_ema9_21 < -0.1 else 0),
            1 if z_ema21_50 > 0.1 else (-1 if z_ema21_50 < -0.1 else 0),
            1 if z_rsi > 0.1 else (-1 if z_rsi < -0.1 else 0),
            1 if z_ret16 > 0.1 else (-1 if z_ret16 < -0.1 else 0),
        ]
        pos_agree = sum(1 for s in signs if s == 1)
        neg_agree = sum(1 for s in signs if s == -1)

        # 1. Independent Volatility Classification (strictly evidence-based)
        if vol_z >= 0.85:
            vol_class = "High Volatility"
        elif vol_z >= 0.45:
            vol_class = "Elevated Volatility"
        elif vol_z <= -0.30:
            vol_class = "Low Volatility"
        else:
            vol_class = "Normal Volatility"

        # 2. Independent Trend Classification (never forced when evidence is weak/mixed)
        is_ambiguous = False
        if trend_z >= 0.40 and pos_agree >= 3 and raw_ema21_50 > 0.0 and raw_rsi >= 52.0:
            trend_class = "Bullish Trending"
        elif trend_z <= -0.40 and neg_agree >= 3 and raw_ema21_50 < 0.0 and raw_rsi <= 48.0:
            trend_class = "Bearish Trending"
        elif abs(trend_z) < 0.35 and raw_adx < 24.0:
            trend_class = "Sideways / Low Momentum"
        else:
            trend_class = "Ambiguous Direction"
            is_ambiguous = True

        # 3. Transparent Composite Label combining separated Trend + Volatility
        if is_ambiguous and vol_class == "Normal Volatility":
            base_label = f"Cluster {letter} (Ambiguous)"
        elif is_ambiguous:
            base_label = f"{vol_class} · {trend_class}"
        elif vol_class in ("High Volatility", "Elevated Volatility"):
            base_label = f"{trend_class} · {vol_class}"
        elif trend_class == "Sideways / Low Momentum" and vol_class == "Low Volatility":
            base_label = "Sideways / Low Volatility"
        else:
            base_label = f"{trend_class} · {vol_class}"

        self_trans = (
            float(train_self_transition_pcts[cid])
            if train_self_transition_pcts is not None and cid < len(train_self_transition_pcts)
            else 80.0
        )
        mean_run = (
            float(train_mean_persistence_bars[cid])
            if train_mean_persistence_bars is not None and cid < len(train_mean_persistence_bars)
            else 5.0
        )

        evidence = [
            f"Trend: {trend_class} (trend z={trend_z:+.2f}, EMA21/50={raw_ema21_50:+.3f}%, EMA50/200={raw_ema50_200:+.3f}%, RSI={raw_rsi:.1f}, 4H ret={raw_ret16:+.2f}%, ADX={raw_adx:.1f}).",
            f"Volatility: {vol_class} (vol z={vol_z:+.2f}, ATR%={raw_atr_pct:.3f}%, realized vol={raw_rvol:.3f}%, vol log-chg z={z_vol_chg:+.2f}).",
            f"Train Persistence: {self_trans:.1f}% self-transition (mean run {mean_run:.2f} bars).",
        ]

        # Persistence-aware reliability/confidence score (penalizes 1-bar flickering heavily)
        sep_val = float(nearest_sep[cid]) if math.isfinite(nearest_sep[cid]) else 0.0
        sep_score = min(1.0, sep_val / 3.0)
        size_score = min(1.0, share_pct / 10.0) if share_pct > 0 else 0.0
        clarity_score = 0.40 if is_ambiguous else min(1.0, 0.55 + 0.30 * max(abs(trend_z), abs(vol_z)))
        persistence_score = max(0.0, min(1.0, (self_trans - 50.0) / 40.0))

        conf_score = round(
            0.30 * sep_score + 0.15 * size_score + 0.25 * clarity_score + 0.30 * persistence_score,
            3,
        )
        excessive_switching = self_trans < 65.0 or mean_run < 3.0
        if excessive_switching:
            conf_score = min(conf_score, 0.45)
            conf_tier = "Low"
            evidence.append(
                f"WARNING: Excessive regime switching ({self_trans:.1f}% self-transition, {mean_run:.2f} bars avg run); confidence capped at Low."
            )
        elif conf_score >= 0.72 and not is_ambiguous:
            conf_tier = "High"
        elif conf_score >= 0.50:
            conf_tier = "Moderate"
        else:
            conf_tier = "Low"

        raw_labels.append(base_label)
        profiles.append(
            {
                "cluster_id": cid,
                "cluster_code": f"Cluster {letter}",
                "base_label": base_label,
                "trend_classification": trend_class,
                "volatility_classification": vol_class,
                "is_ambiguous": is_ambiguous,
                "excessive_switching": excessive_switching,
                "train_bar_count": int(train_counts[cid]),
                "train_share_pct": share_pct,
                "train_self_transition_pct": round(self_trans, 2),
                "train_mean_persistence_bars": round(mean_run, 2),
                "trend_z_score": round(trend_z, 3),
                "volatility_z_score": round(vol_z, 3),
                "nearest_centroid_distance": round(sep_val, 3),
                "confidence_score": conf_score,
                "confidence_tier": conf_tier,
                "evidence_notes": evidence,
                "centroid_scaled": {
                    fname: round(float(centroids_scaled[cid, j]), 4)
                    for j, fname in enumerate(feature_names)
                },
                "centroid_raw": {
                    fname: round(float(centroids_raw[cid, j]), 4)
                    for j, fname in enumerate(feature_names)
                },
            }
        )

    label_counts: Dict[str, int] = {}
    for lbl in raw_labels:
        label_counts[lbl] = label_counts.get(lbl, 0) + 1

    for p in profiles:
        lbl = p["base_label"]
        if label_counts[lbl] > 1 and not lbl.startswith("Cluster "):
            p["label"] = f"{lbl} ({p['cluster_code']})"
        else:
            p["label"] = lbl
        del p["base_label"]

    return profiles
