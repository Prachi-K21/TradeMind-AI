"""Service layer for Module B8 /api/regimes/* endpoints.

Strictly guarantees:
- GET endpoints NEVER retrain ML models implicitly; they only load persisted
  artifacts and run fast cached inference.
- Missing dataset -> HTTP 503; missing trained model -> HTTP 404.
- Explicit POST /api/regimes/train fits on chronological training data only,
  persists the artifact, and invalidates the inference cache cleanly.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from app.services.single_flight import SingleFlightCache
from backtesting.diagnostics import classify_causal_market_regimes
from backtesting.engine import EXIT_PROFILE_WEIGHTS
from ml.regime.features import CausalFeatureBundle, MODEL_FEATURE_NAMES
from ml.regime.model import (
    TrainedRegimeModelBundle,
    classify_historical_regimes,
    compute_b5_strategy_performance_by_regime,
    train_regime_model,
)
from ml.regime.persistence import (
    DEFAULT_MODELS_DIR,
    LATEST_MODEL_FILENAME,
    RegimeModelNotFoundError,
    load_regime_model,
    save_regime_model,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REGIME_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"

REGIME_LIMITATIONS: List[str] = [
    "Historical candles are Coinbase spot BTC-USD (COINBASE:BTC-USD), not TradingView composite CRYPTO:BTCUSD.",
    "Unsupervised K-Means clusters describe contemporaneous completed-candle market states only — they do NOT predict future price direction.",
    "K-Means assumes spherical clusters in standardized Euclidean feature space; cluster boundaries are statistical approximations, not hard economic laws.",
    "Cluster feature profiles show standardized centroid differences (z-scores), NOT supervised feature importance.",
    "Strategy performance by ML regime uses unmodified B5 independent accounts; full-history attribution includes the training window and is separated from the unseen chronological test window.",
    "Manual TradingView signal parity remains UNVERIFIED, and SELL trades do not model margin borrow or perpetual funding costs.",
]


class InvalidRegimeQueryError(ValueError):
    """Raised on invalid query or training parameters."""


class MissingRegimeDatasetError(FileNotFoundError):
    """Raised when the local Coinbase CSV dataset is unavailable."""


@dataclass
class _InferenceCacheEntry:
    csv_sig: Tuple[int, int]
    model_sig: Tuple[int, int]
    bundle: TrainedRegimeModelBundle
    feat_bundle: CausalFeatureBundle
    ml_labels_full: np.ndarray
    b7_trend: List[str]
    b7_vol: List[str]
    strategy_perf_by_profile: Dict[str, Dict[str, Any]]


class RegimeServiceStore:
    """Thread-safe single-flight cache of persisted model inference & B5 strategy attribution."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._state_cache: SingleFlightCache[
            Tuple[str, str],
            Tuple[Tuple[int, int], Tuple[int, int]],
            _InferenceCacheEntry,
        ] = SingleFlightCache()
        self._strategy_perf_cache: SingleFlightCache[
            Tuple[str, str, str],
            Tuple[Tuple[int, int], Tuple[int, int]],
            Dict[str, Any],
        ] = SingleFlightCache()

    def clear(self) -> None:
        self._state_cache.clear()
        self._strategy_perf_cache.clear()

    def _get_loaded_state(
        self,
        *,
        csv_path: Path,
        models_dir: Path,
    ) -> _InferenceCacheEntry:
        if not csv_path.exists():
            raise MissingRegimeDatasetError(
                f"Historical dataset CSV not found at '{csv_path}'."
            )
        artifact_path = models_dir / LATEST_MODEL_FILENAME
        if not artifact_path.exists():
            raise RegimeModelNotFoundError(
                f"No trained ML regime model found at '{artifact_path}'. "
                "Run POST /api/regimes/train first to train and persist a model."
            )

        csv_st = csv_path.stat()
        mod_st = artifact_path.stat()
        csv_sig = (csv_st.st_mtime_ns, csv_st.st_size)
        mod_sig = (mod_st.st_mtime_ns, mod_st.st_size)
        cache_key = (str(csv_path.resolve()), str(models_dir.resolve()))
        signature = (csv_sig, mod_sig)

        def _compute_state() -> _InferenceCacheEntry:
            bundle = load_regime_model(models_dir=models_dir)
            df = pd.read_csv(csv_path)
            feat_bundle, ml_labels_full = classify_historical_regimes(df, bundle)
            b7_trend, b7_vol, _ = classify_causal_market_regimes(df)
            return _InferenceCacheEntry(
                csv_sig=csv_sig,
                model_sig=mod_sig,
                bundle=bundle,
                feat_bundle=feat_bundle,
                ml_labels_full=ml_labels_full,
                b7_trend=b7_trend,
                b7_vol=b7_vol,
                strategy_perf_by_profile={},
            )

        return self._state_cache.get_or_compute(cache_key, signature, _compute_state)

    def get_overview(self, *, csv_path: Path, models_dir: Path) -> Dict[str, Any]:
        st = self._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
        bundle = st.bundle
        k = int(bundle.metadata["n_clusters"])
        profile_by_id = {p["cluster_id"]: p for p in bundle.cluster_profiles}
        oos_start = int(bundle.metadata["oos_start_bar_index"])

        valid_idxs = np.flatnonzero(st.feat_bundle.valid_mask)
        n_valid = len(valid_idxs)

        current_snap = None
        if n_valid > 0:
            last_i = int(valid_idxs[-1])
            cid = int(st.ml_labels_full[last_i])
            prof = profile_by_id[cid]
            row = st.feat_bundle.frame.iloc[last_i]
            feats = {
                fname: round(float(row[fname]), 4) if pd.notna(row[fname]) else None
                for fname in MODEL_FEATURE_NAMES
            }
            current_snap = {
                "bar_index": last_i,
                "candle_time_utc": str(row["time"]),
                "close_price": round(float(row["close"]), 2),
                "cluster_id": cid,
                "cluster_code": prof["cluster_code"],
                "label": prof["label"],
                "trend_classification": prof.get("trend_classification", "Ambiguous Direction"),
                "volatility_classification": prof.get("volatility_classification", "Normal Volatility"),
                "excessive_switching": bool(prof.get("excessive_switching", False)),
                "confidence_tier": prof["confidence_tier"],
                "confidence_score": prof["confidence_score"],
                "is_in_out_of_sample_window": last_i >= oos_start,
                "b7_rule_trend_regime": st.b7_trend[last_i] if last_i < len(st.b7_trend) else "Unknown",
                "b7_rule_volatility_regime": st.b7_vol[last_i] if last_i < len(st.b7_vol) else "Unknown",
                "features": feats,
            }

        dist_rows = []
        valid_labels = st.ml_labels_full[valid_idxs]
        for cid in range(k):
            prof = profile_by_id[cid]
            full_cnt = int(np.sum(valid_labels == cid))
            dist_rows.append(
                {
                    "cluster_id": cid,
                    "cluster_code": prof["cluster_code"],
                    "label": prof["label"],
                    "trend_classification": prof.get("trend_classification", "Ambiguous Direction"),
                    "volatility_classification": prof.get("volatility_classification", "Normal Volatility"),
                    "excessive_switching": bool(prof.get("excessive_switching", False)),
                    "train_bar_count": prof["train_bar_count"],
                    "train_share_pct": prof["train_share_pct"],
                    "test_bar_count": prof["test_bar_count"],
                    "test_share_pct": prof["test_share_pct"],
                    "full_bar_count": full_cnt,
                    "full_share_pct": round((full_cnt / n_valid) * 100.0, 2) if n_valid > 0 else 0.0,
                    "confidence_tier": prof["confidence_tier"],
                    "confidence_score": prof["confidence_score"],
                }
            )

        return {
            "metadata": bundle.metadata,
            "current_completed_candle": current_snap,
            "distribution": dist_rows,
            "b7_comparison_summary": {
                "overlap_bars": bundle.b7_comparison.get("overlap_bars", 0),
                "trend_ami": bundle.b7_comparison.get("trend_ami"),
                "trend_ari": bundle.b7_comparison.get("trend_ari"),
                "volatility_ami": bundle.b7_comparison.get("volatility_ami"),
                "volatility_ari": bundle.b7_comparison.get("volatility_ari"),
            },
            "limitations": list(REGIME_LIMITATIONS),
        }

    def get_history(
        self,
        *,
        csv_path: Path,
        models_dir: Path,
        max_points: int = 500,
        split_filter: str = "all",
    ) -> Dict[str, Any]:
        if not (10 <= max_points <= 5000):
            raise InvalidRegimeQueryError("max_points must be between 10 and 5000.")
        if split_filter not in ("all", "train", "oos_test"):
            raise InvalidRegimeQueryError("split must be one of: all, train, oos_test.")

        st = self._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
        bundle = st.bundle
        oos_start = int(bundle.metadata["oos_start_bar_index"])
        label_map = {p["cluster_id"]: p["label"] for p in bundle.cluster_profiles}

        valid_idxs = np.flatnonzero(st.feat_bundle.valid_mask)
        if split_filter == "train":
            valid_idxs = valid_idxs[valid_idxs < oos_start]
        elif split_filter == "oos_test":
            valid_idxs = valid_idxs[valid_idxs >= oos_start]

        total_valid = len(valid_idxs)
        stride = max(1, (total_valid + max_points - 1) // max_points) if total_valid > 0 else 1
        sampled = valid_idxs[::stride]
        if total_valid > 0 and sampled[-1] != valid_idxs[-1]:
            sampled = np.append(sampled, valid_idxs[-1])

        times_arr = st.feat_bundle.frame["time"].to_numpy()
        closes_arr = st.feat_bundle.frame["close"].to_numpy()

        points = []
        for idx in sampled:
            i = int(idx)
            cid = int(st.ml_labels_full[i])
            points.append(
                {
                    "bar_index": i,
                    "time_utc": str(times_arr[i]),
                    "close": round(float(closes_arr[i]), 2),
                    "cluster_id": cid,
                    "label": label_map.get(cid, f"Cluster {cid}"),
                    "split": "oos_test" if i >= oos_start else "train",
                    "b7_trend_regime": st.b7_trend[i] if i < len(st.b7_trend) else "Unknown",
                    "b7_volatility_regime": st.b7_vol[i] if i < len(st.b7_vol) else "Unknown",
                }
            )

        return {
            "metadata": bundle.metadata,
            "total_valid_bars": int(total_valid),
            "returned_points": len(points),
            "downsample_stride": int(stride),
            "points": points,
        }

    def get_cluster_analysis(self, *, csv_path: Path, models_dir: Path) -> Dict[str, Any]:
        st = self._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
        bundle = st.bundle
        return {
            "metadata": bundle.metadata,
            "feature_profile_disclaimer": (
                "K-Means is an unsupervised clustering algorithm and does NOT produce supervised feature importance. "
                "Values below show standardized cluster centroid z-scores and unscaled feature means that characterize each cluster."
            ),
            "cluster_profiles": bundle.cluster_profiles,
            "transition_train": bundle.transition_train,
            "transition_test": bundle.transition_test,
            "transition_full": bundle.transition_full,
            "b7_comparison": bundle.b7_comparison,
        }

    def get_strategy_performance(
        self,
        *,
        csv_path: Path,
        models_dir: Path,
        exit_profile: str = "scaled_33_33_34",
    ) -> Dict[str, Any]:
        profile = (exit_profile or "").strip()
        if profile not in EXIT_PROFILE_WEIGHTS:
            allowed = ", ".join(sorted(EXIT_PROFILE_WEIGHTS.keys()))
            raise InvalidRegimeQueryError(f"Unsupported exit_profile '{exit_profile}'. Allowed: {allowed}.")

        st = self._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
        perf_key = (str(csv_path.resolve()), str(models_dir.resolve()), profile)
        perf_sig = (st.csv_sig, st.model_sig)

        def _compute_perf() -> Dict[str, Any]:
            df = pd.read_csv(csv_path)
            label_map = {p["cluster_id"]: p["label"] for p in st.bundle.cluster_profiles}
            perf_data = compute_b5_strategy_performance_by_regime(
                df,
                ml_labels_full=st.ml_labels_full,
                k=int(st.bundle.metadata["n_clusters"]),
                cluster_labels_map=label_map,
                oos_start_bar_index=int(st.bundle.metadata["oos_start_bar_index"]),
                exit_profile=profile,
                dataset_path=csv_path.name,
            )
            with self._lock:
                st.strategy_perf_by_profile[profile] = perf_data
            return perf_data

        perf = self._strategy_perf_cache.get_or_compute(perf_key, perf_sig, _compute_perf)

        return {
            "metadata": st.bundle.metadata,
            **perf,
        }

    def get_model_metrics(self, *, csv_path: Path, models_dir: Path) -> Dict[str, Any]:
        st = self._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
        bundle = st.bundle
        return {
            "metadata": bundle.metadata,
            "k_selection_rationale": bundle.k_selection_rationale,
            "multi_k_comparison": bundle.multi_k_comparison,
            "chronological_validation": bundle.chronological_validation,
            "b7_comparison": bundle.b7_comparison,
        }

    def train_and_persist(
        self,
        *,
        csv_path: Path,
        models_dir: Path,
        n_clusters: Optional[int] = None,
        compare_k: Sequence[int] = (3, 4, 5),
        train_ratio: float = 0.70,
        random_state: int = 42,
    ) -> Dict[str, Any]:
        if not csv_path.exists():
            raise MissingRegimeDatasetError(
                f"Historical dataset CSV not found at '{csv_path}'."
            )
        if n_clusters is not None and not (3 <= n_clusters <= 6):
            raise InvalidRegimeQueryError("n_clusters must be between 3 and 6.")
        if not (0.50 <= train_ratio <= 0.85):
            raise InvalidRegimeQueryError("train_ratio must be in [0.50, 0.85].")

        df = pd.read_csv(csv_path)
        try:
            bundle, _, _ = train_regime_model(
                df,
                n_clusters=n_clusters,
                compare_k=compare_k,
                train_ratio=train_ratio,
                random_state=random_state,
                dataset_name=csv_path.name,
            )
        except ValueError as exc:
            raise InvalidRegimeQueryError(str(exc)) from exc

        latest_path, meta_path = save_regime_model(bundle, models_dir=models_dir)
        self.clear()

        return {
            "status": "trained_and_persisted",
            "artifact_file": latest_path.name,
            "meta_file": meta_path.name,
            "metadata": bundle.metadata,
            "k_selection_rationale": bundle.k_selection_rationale,
            "cluster_profiles": bundle.cluster_profiles,
            "multi_k_comparison": bundle.multi_k_comparison,
            "chronological_validation_summary": bundle.chronological_validation.get("summary"),
        }


_STORE = RegimeServiceStore()


def clear_regime_cache() -> None:
    _STORE.clear()


def get_regime_store() -> RegimeServiceStore:
    return _STORE
