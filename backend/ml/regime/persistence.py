"""Versioned model artifact persistence for Module B8.1 ML Market Regime Detection.

Preserves original Module B8 artifacts untouched under ``data/models/regime/``
and writes all Module B8.1 corrected artifacts separately into
``data/models/regime/v8_1/`` so historical audit comparisons remain reproducible.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

import joblib

from ml.regime.model import TrainedRegimeModelBundle
from ml.regime.validation_v8_2 import MODEL_VERSION_V8_2, TrainedRegimeModelBundleV82

REPO_ROOT = Path(__file__).resolve().parents[3]
LEGACY_B8_MODELS_DIR = REPO_ROOT / "data" / "models" / "regime"
DEFAULT_MODELS_DIR = LEGACY_B8_MODELS_DIR / "v8_1"
LATEST_MODEL_FILENAME = "latest_regime_model_v8_1.joblib"
LATEST_META_FILENAME = "latest_regime_model_v8_1_meta.json"

# Isolated Module B8.2 artifact storage (never overwrites B8 or B8.1; zero silent fallback)
V8_2_MODELS_DIR = LEGACY_B8_MODELS_DIR / "v8_2"
V8_2_LATEST_MODEL_FILENAME = "latest_regime_model_v8_2.joblib"
V8_2_LATEST_META_FILENAME = "latest_regime_model_v8_2_meta.json"


class RegimeModelNotFoundError(FileNotFoundError):
    """Raised when no persisted ML regime model artifact exists yet."""


def save_regime_model(
    bundle: TrainedRegimeModelBundle,
    *,
    models_dir: Path = DEFAULT_MODELS_DIR,
) -> Tuple[Path, Path]:
    """Persist trained B8.1 model bundle (.joblib) and JSON metadata in versioned storage."""
    models_dir.mkdir(parents=True, exist_ok=True)
    k = int(bundle.metadata["n_clusters"])

    versioned_path = models_dir / f"smarttrend_regime_v8_1_kmeans_k{k}.joblib"
    latest_path = models_dir / LATEST_MODEL_FILENAME
    meta_path = models_dir / LATEST_META_FILENAME

    payload: Dict[str, Any] = {
        "scaler": bundle.scaler,
        "kmeans": bundle.kmeans,
        "feature_names": bundle.feature_names,
        "metadata": bundle.metadata,
        "cluster_profiles": bundle.cluster_profiles,
        "multi_k_comparison": bundle.multi_k_comparison,
        "k_selection_rationale": bundle.k_selection_rationale,
        "transition_train": bundle.transition_train,
        "transition_test": bundle.transition_test,
        "transition_full": bundle.transition_full,
        "chronological_validation": bundle.chronological_validation,
        "b7_comparison": bundle.b7_comparison,
    }

    joblib.dump(payload, versioned_path)
    joblib.dump(payload, latest_path)

    meta_summary = {
        "artifact_file": latest_path.name,
        "versioned_artifact_file": versioned_path.name,
        "models_dir": str(models_dir),
        "metadata": bundle.metadata,
        "cluster_profiles": bundle.cluster_profiles,
        "multi_k_comparison": bundle.multi_k_comparison,
        "k_selection_rationale": bundle.k_selection_rationale,
        "chronological_validation": bundle.chronological_validation,
        "b7_comparison": bundle.b7_comparison,
    }
    meta_path.write_text(json.dumps(meta_summary, indent=2), encoding="utf-8")
    return latest_path, meta_path


def load_regime_model(
    *,
    models_dir: Path = DEFAULT_MODELS_DIR,
    filename: str = LATEST_MODEL_FILENAME,
) -> TrainedRegimeModelBundle:
    """Load persisted B8.1 ML regime model bundle without retraining."""
    artifact_path = models_dir / filename
    if not artifact_path.exists():
        raise RegimeModelNotFoundError(
            f"No trained B8.1 ML regime model found at '{artifact_path}'. "
            "Trigger training explicitly via POST /api/regimes/train or the CLI trainer."
        )

    payload = joblib.load(artifact_path)
    return TrainedRegimeModelBundle(
        scaler=payload["scaler"],
        kmeans=payload["kmeans"],
        feature_names=payload["feature_names"],
        metadata=payload["metadata"],
        cluster_profiles=payload["cluster_profiles"],
        multi_k_comparison=payload["multi_k_comparison"],
        k_selection_rationale=payload["k_selection_rationale"],
        transition_train=payload["transition_train"],
        transition_test=payload["transition_test"],
        transition_full=payload["transition_full"],
        chronological_validation=payload["chronological_validation"],
        b7_comparison=payload["b7_comparison"],
    )


def save_regime_model_v8_2(
    bundle: TrainedRegimeModelBundleV82,
    *,
    models_dir: Path = V8_2_MODELS_DIR,
) -> Tuple[Path, Path]:
    """Persist trained B8.2 model bundle strictly under isolated v8_2 storage.

    Refuses to write non-B8.2 bundles or target protected B8/B8.1 directories.
    Within the production regime-models root, the ONLY permitted destination is V8_2_MODELS_DIR.
    """
    if bundle.metadata.get("model_version") != MODEL_VERSION_V8_2:
        raise ValueError(
            f"Refusing to persist model_version='{bundle.metadata.get('model_version')}' "
            f"via save_regime_model_v8_2 (expected '{MODEL_VERSION_V8_2}')."
        )

    resolved_dir = models_dir.resolve()
    b8_1_dir = DEFAULT_MODELS_DIR.resolve()
    legacy_b8_dir = LEGACY_B8_MODELS_DIR.resolve()
    v8_2_dir = V8_2_MODELS_DIR.resolve()

    if resolved_dir == b8_1_dir:
        raise ValueError("Refusing to write B8.2 artifacts into the protected B8.1 directory.")
    if resolved_dir == legacy_b8_dir:
        raise ValueError("Refusing to write B8.2 artifacts into the protected legacy B8 directory.")
    if legacy_b8_dir in resolved_dir.parents and resolved_dir != v8_2_dir:
        raise ValueError(
            f"Within '{legacy_b8_dir}', B8.2 artifacts may only be persisted under '{v8_2_dir}'."
        )

    models_dir.mkdir(parents=True, exist_ok=True)
    k = int(bundle.metadata["n_clusters"])

    versioned_path = models_dir / f"smarttrend_regime_v8_2_kmeans_k{k}.joblib"
    latest_path = models_dir / V8_2_LATEST_MODEL_FILENAME
    meta_path = models_dir / V8_2_LATEST_META_FILENAME

    payload: Dict[str, Any] = {
        "scaler": bundle.scaler,
        "kmeans": bundle.kmeans,
        "feature_names": bundle.feature_names,
        "metadata": bundle.metadata,
        "split_spec": bundle.split_spec,
        "cluster_profiles": bundle.cluster_profiles,
        "multi_k_comparison": bundle.multi_k_comparison,
        "k_selection_rationale": bundle.k_selection_rationale,
        "development_metrics": bundle.development_metrics,
        "validation_metrics": bundle.validation_metrics,
        "holdout_evaluation": bundle.holdout_evaluation,
        "transition_development": bundle.transition_development,
        "transition_holdout": bundle.transition_holdout,
        "internal_development_stability": bundle.internal_development_stability,
        "b7_comparison_by_split": bundle.b7_comparison_by_split,
    }

    joblib.dump(payload, versioned_path)
    joblib.dump(payload, latest_path)

    meta_summary = {
        "artifact_file": latest_path.name,
        "versioned_artifact_file": versioned_path.name,
        "models_dir": str(models_dir),
        "metadata": bundle.metadata,
        "split_spec": bundle.split_spec,
        "cluster_profiles": bundle.cluster_profiles,
        "multi_k_comparison": bundle.multi_k_comparison,
        "k_selection_rationale": bundle.k_selection_rationale,
        "development_metrics": bundle.development_metrics,
        "validation_metrics": bundle.validation_metrics,
        "holdout_evaluation": bundle.holdout_evaluation,
        "internal_development_stability": bundle.internal_development_stability,
        "b7_comparison_by_split": bundle.b7_comparison_by_split,
    }
    meta_path.write_text(json.dumps(meta_summary, indent=2), encoding="utf-8")
    return latest_path, meta_path


def load_regime_model_v8_2(
    *,
    models_dir: Path = V8_2_MODELS_DIR,
    filename: str = V8_2_LATEST_MODEL_FILENAME,
) -> TrainedRegimeModelBundleV82:
    """Load persisted B8.2 model strictly from v8_2 storage with zero fallback to B8/B8.1."""
    artifact_path = models_dir / filename
    if not artifact_path.exists():
        raise RegimeModelNotFoundError(
            f"No trained B8.2 ML regime model found at '{artifact_path}'. "
            "Automatic fallback to B8 or B8.1 artifacts is strictly disabled."
        )

    payload = joblib.load(artifact_path)
    version = (payload.get("metadata") or {}).get("model_version")
    if version != MODEL_VERSION_V8_2:
        raise ValueError(
            f"Artifact at '{artifact_path}' has model_version='{version}', expected '{MODEL_VERSION_V8_2}'. "
            "Automatic fallback to B8 or B8.1 is strictly disabled."
        )

    return TrainedRegimeModelBundleV82(
        scaler=payload["scaler"],
        kmeans=payload["kmeans"],
        feature_names=payload["feature_names"],
        metadata=payload["metadata"],
        split_spec=payload["split_spec"],
        cluster_profiles=payload["cluster_profiles"],
        multi_k_comparison=payload["multi_k_comparison"],
        k_selection_rationale=payload["k_selection_rationale"],
        development_metrics=payload["development_metrics"],
        validation_metrics=payload["validation_metrics"],
        holdout_evaluation=payload["holdout_evaluation"],
        transition_development=payload["transition_development"],
        transition_holdout=payload["transition_holdout"],
        internal_development_stability=payload["internal_development_stability"],
        b7_comparison_by_split=payload["b7_comparison_by_split"],
    )
