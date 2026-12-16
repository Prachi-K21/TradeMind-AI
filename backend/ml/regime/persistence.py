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

REPO_ROOT = Path(__file__).resolve().parents[3]
LEGACY_B8_MODELS_DIR = REPO_ROOT / "data" / "models" / "regime"
DEFAULT_MODELS_DIR = LEGACY_B8_MODELS_DIR / "v8_1"
LATEST_MODEL_FILENAME = "latest_regime_model_v8_1.joblib"
LATEST_META_FILENAME = "latest_regime_model_v8_1_meta.json"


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
