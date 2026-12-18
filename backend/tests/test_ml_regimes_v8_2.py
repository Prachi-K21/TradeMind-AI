"""Automated tests for isolated Module B8.2 Three-Way Chronological Validation Engine.

All B8.2 training and holdout-isolation tests run exclusively on deterministic
synthetic OHLCV data and isolated ``tmp_path`` directories so persisted B8.1
artifacts and the real Coinbase dataset's final holdout remain completely untouched.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.preprocessing import StandardScaler

from ml.regime.features import MODEL_FEATURE_NAMES, build_causal_regime_features
from ml.regime.persistence import (
    DEFAULT_MODELS_DIR,
    LATEST_META_FILENAME,
    LATEST_MODEL_FILENAME,
    LEGACY_B8_MODELS_DIR,
    V8_2_LATEST_META_FILENAME,
    V8_2_LATEST_MODEL_FILENAME,
    V8_2_MODELS_DIR,
    RegimeModelNotFoundError,
    load_regime_model_v8_2,
    save_regime_model_v8_2,
)
from ml.regime.validation_v8_2 import (
    MODEL_VERSION_V8_2,
    _evaluate_candidate_k_on_validation,
    classify_historical_regimes_v8_2,
    compute_b5_strategy_performance_by_regime_v8_2,
    compute_three_way_chronological_split,
    evaluate_frozen_model_on_holdout,
    evaluate_prospective_holdout_v8_2,
    select_optimal_k_v8_2,
    train_regime_model_v8_2,
    validate_split_ratios,
)


def _make_synthetic_multi_regime_ohlcv(n_bars: int = 1400, seed: int = 7) -> pd.DataFrame:
    """Create a deterministic 15m OHLCV frame with distinct trend/volatility regimes."""
    rng = np.random.default_rng(seed)
    start = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    times = [(start + timedelta(minutes=15 * i)).strftime("%Y-%m-%dT%H:%M:%SZ") for i in range(n_bars)]

    closes = np.empty(n_bars, dtype=np.float64)
    opens = np.empty(n_bars, dtype=np.float64)
    highs = np.empty(n_bars, dtype=np.float64)
    lows = np.empty(n_bars, dtype=np.float64)
    volumes = np.empty(n_bars, dtype=np.float64)

    price = 60000.0
    for i in range(n_bars):
        phase = (i // 120) % 4
        if phase == 0:
            drift, vol_scale, base_vol = 0.0012, 0.0030, 120.0  # Bullish trending
        elif phase == 1:
            drift, vol_scale, base_vol = 0.0000, 0.0010, 60.0   # Sideways / low vol
        elif phase == 2:
            drift, vol_scale, base_vol = -0.0014, 0.0055, 190.0  # Bearish high vol
        else:
            drift, vol_scale, base_vol = 0.0001, 0.0012, 70.0   # Calm consolidation

        ret = drift + rng.normal(0.0, vol_scale)
        o = price
        c = max(1000.0, o * (1.0 + ret))
        wick_up = abs(rng.normal(0.0, vol_scale * 0.7)) * max(o, c)
        wick_dn = abs(rng.normal(0.0, vol_scale * 0.7)) * min(o, c)
        h = max(o, c) + wick_up
        l = max(500.0, min(o, c) - wick_dn)
        v = max(1.0, base_vol * float(np.exp(rng.normal(0.0, 0.25))))

        opens[i], highs[i], lows[i], closes[i], volumes[i] = o, h, l, c, v
        price = c

    return pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volumes,
            "source": "SYNTHETIC:BTC-USD",
        }
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _NoFitScalerProxy:
    """Proxy asserting holdout evaluation calls transform/inverse_transform ONLY (never fit)."""

    def __init__(self, wrapped: StandardScaler) -> None:
        self._wrapped = wrapped
        self.transform_calls = 0

    def fit(self, *args, **kwargs):
        raise AssertionError("Scaler.fit() must NEVER be called during holdout evaluation.")

    def fit_transform(self, *args, **kwargs):
        raise AssertionError("Scaler.fit_transform() must NEVER be called during holdout evaluation.")

    def partial_fit(self, *args, **kwargs):
        raise AssertionError("Scaler.partial_fit() must NEVER be called during holdout evaluation.")

    def transform(self, x):
        self.transform_calls += 1
        return self._wrapped.transform(x)

    def inverse_transform(self, x):
        return self._wrapped.inverse_transform(x)


class _NoFitKMeansProxy:
    """Proxy asserting holdout evaluation calls predict ONLY (never fit/fit_predict)."""

    def __init__(self, wrapped) -> None:
        self._wrapped = wrapped
        self.predict_calls = 0

    @property
    def n_clusters(self):
        return self._wrapped.n_clusters

    @property
    def cluster_centers_(self):
        return self._wrapped.cluster_centers_

    def fit(self, *args, **kwargs):
        raise AssertionError("KMeans.fit() must NEVER be called during holdout evaluation.")

    def fit_predict(self, *args, **kwargs):
        raise AssertionError("KMeans.fit_predict() must NEVER be called during holdout evaluation.")

    def fit_transform(self, *args, **kwargs):
        raise AssertionError("KMeans.fit_transform() must NEVER be called during holdout evaluation.")

    def predict(self, x):
        self.predict_calls += 1
        return self._wrapped.predict(x)


def test_v8_2_chronological_boundaries_warmup_and_split_counts() -> None:
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=11)
    bundle, feat_bundle, labels_full = train_regime_model_v8_2(
        df,
        compare_k=(3, 4, 5),
        inner_train_ratio=0.50,
        val_ratio=0.20,
        holdout_ratio=0.30,
        random_state=42,
        dataset_name="synthetic_1400.csv",
    )

    # Preserve exact 199-bar causal EMA(200) warm-up
    assert feat_bundle.warmup_bars == 199
    assert feat_bundle.valid_bars == 1400 - 199
    assert bundle.metadata["warmup_bars"] == 199
    assert bundle.metadata["valid_bars"] == 1201
    assert bundle.metadata["model_version"] == MODEL_VERSION_V8_2
    assert bundle.metadata["holdout_used_in_k_selection"] is False

    sp = bundle.split_spec
    assert sp["inner_train_bars"] == int(1201 * 0.50)  # 600
    assert sp["dev_bars"] == int(1201 * 0.70)          # 840
    assert sp["val_bars"] == sp["dev_bars"] - sp["inner_train_bars"]  # 240
    assert sp["holdout_bars"] == 1201 - sp["dev_bars"]  # 361
    assert sp["inner_train_bars"] + sp["val_bars"] + sp["holdout_bars"] == 1201

    # Strict chronological ordering and exact adjacent raw indices
    assert sp["inner_train_start_raw_idx"] == 199
    assert sp["val_start_raw_idx"] == sp["inner_train_end_raw_idx"] + 1
    assert sp["holdout_start_raw_idx"] == sp["val_end_raw_idx"] + 1
    assert sp["holdout_end_raw_idx"] == 1399

    assert sp["inner_train_start_utc"] < sp["inner_train_end_utc"]
    assert sp["inner_train_end_utc"] < sp["val_start_utc"]
    assert sp["val_start_utc"] < sp["val_end_utc"]
    assert sp["val_end_utc"] < sp["holdout_start_utc"]
    assert sp["holdout_start_utc"] < sp["holdout_end_utc"]

    # Warm-up bars remain -1; all post-warmup bars receive valid cluster IDs
    assert np.all(labels_full[:199] == -1)
    assert np.all((labels_full[199:] >= 0) & (labels_full[199:] < bundle.metadata["n_clusters"]))


@pytest.mark.parametrize(
    "tr,va,ho",
    [
        (0.50, 0.20, 0.20),   # Sums to 0.90 != 1.0
        (0.50, 0.30, 0.30),   # Sums to 1.10 != 1.0
        (0.0, 0.50, 0.50),    # Zero inner train
        (0.50, 0.0, 0.50),    # Zero validation
        (0.60, 0.40, 0.0),    # Zero holdout
        (-0.10, 0.60, 0.50),  # Negative ratio
        (0.25, 0.35, 0.40),   # Inner train below 0.35 minimum
        (0.75, 0.10, 0.15),   # Inner train above 0.70 maximum
        (0.50, 0.05, 0.45),   # Validation below 0.10 minimum
        (0.60, 0.30, 0.10),   # Holdout below 0.15 minimum
        (float("nan"), 0.20, 0.30),
        (float("inf"), 0.20, 0.30),
        (True, 0.20, 0.30),
    ],
)
def test_v8_2_rejects_invalid_split_ratios(tr, va, ho) -> None:
    with pytest.raises(ValueError):
        validate_split_ratios(tr, va, ho)

    df = _make_synthetic_multi_regime_ohlcv(n_bars=600, seed=5)
    with pytest.raises(ValueError):
        train_regime_model_v8_2(
            df,
            inner_train_ratio=tr,
            val_ratio=va,
            holdout_ratio=ho,
        )


def test_v8_2_holdout_perturbation_has_zero_effect_on_model_selection_and_fit() -> None:
    """Adversarial leakage proof: violently perturbing holdout rows must have ZERO effect
    on K-selection, validation scores, final development scaler, K-Means centroids,
    cluster interpretations, or internal development stability.
    """
    df_clean = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=21)
    bundle_clean, _, _ = train_regime_model_v8_2(df_clean, random_state=42)

    holdout_start = bundle_clean.split_spec["holdout_start_raw_idx"]
    df_perturbed = df_clean.copy()
    # Inject extreme non-linear distortion strictly in the locked final holdout window
    n_ho = len(df_perturbed) - holdout_start
    wild_mult = np.linspace(1.0, 45.0, n_ho)
    df_perturbed.loc[holdout_start:, "open"] = df_perturbed.loc[holdout_start:, "open"] * wild_mult
    df_perturbed.loc[holdout_start:, "high"] = df_perturbed.loc[holdout_start:, "high"] * wild_mult * 1.15
    df_perturbed.loc[holdout_start:, "low"] = df_perturbed.loc[holdout_start:, "low"] * wild_mult * 0.85
    df_perturbed.loc[holdout_start:, "close"] = df_perturbed.loc[holdout_start:, "close"] * wild_mult
    df_perturbed.loc[holdout_start:, "volume"] = df_perturbed.loc[holdout_start:, "volume"] * 100.0

    bundle_pert, _, _ = train_regime_model_v8_2(df_perturbed, random_state=42)

    # ZERO leakage assertions: every development & selection artifact must be bit-for-bit identical
    assert bundle_pert.metadata["recommended_k"] == bundle_clean.metadata["recommended_k"]
    assert bundle_pert.metadata["n_clusters"] == bundle_clean.metadata["n_clusters"]
    assert bundle_pert.multi_k_comparison == bundle_clean.multi_k_comparison
    assert bundle_pert.k_selection_rationale == bundle_clean.k_selection_rationale
    assert bundle_pert.development_metrics == bundle_clean.development_metrics
    assert bundle_pert.validation_metrics == bundle_clean.validation_metrics
    assert bundle_pert.cluster_profiles == bundle_clean.cluster_profiles
    assert bundle_pert.internal_development_stability == bundle_clean.internal_development_stability

    np.testing.assert_array_equal(bundle_pert.scaler.mean_, bundle_clean.scaler.mean_)
    np.testing.assert_array_equal(bundle_pert.scaler.scale_, bundle_clean.scaler.scale_)
    np.testing.assert_allclose(
        bundle_pert.kmeans.cluster_centers_,
        bundle_clean.kmeans.cluster_centers_,
        rtol=0.0,
        atol=1e-12,
    )

    # Confirm the perturbation actually altered holdout evaluation (proving the test is non-trivial)
    assert bundle_pert.holdout_evaluation != bundle_clean.holdout_evaluation


def test_v8_2_scaler_fitting_strictly_isolated_to_development_partition() -> None:
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=31)
    # Shift holdout level/volatility noticeably so full-dataset scaler stats diverge from Dev
    df.loc[1050:, "volume"] = df.loc[1050:, "volume"] * 15.0

    bundle, feat_bundle, _ = train_regime_model_v8_2(df, random_state=42)
    valid_idx = np.flatnonzero(feat_bundle.valid_mask)
    x_valid = feat_bundle.frame.loc[valid_idx, MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    dev_bars = bundle.split_spec["dev_bars"]

    ref_dev_scaler = StandardScaler().fit(x_valid[:dev_bars])
    ref_full_scaler = StandardScaler().fit(x_valid)

    np.testing.assert_allclose(bundle.scaler.mean_, ref_dev_scaler.mean_, rtol=0.0, atol=1e-12)
    np.testing.assert_allclose(bundle.scaler.scale_, ref_dev_scaler.scale_, rtol=0.0, atol=1e-12)
    assert not np.allclose(bundle.scaler.mean_, ref_full_scaler.mean_, rtol=0.0, atol=1e-6)


def test_v8_2_internal_stability_folds_stay_strictly_within_development() -> None:
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=41)
    bundle, _, _ = train_regime_model_v8_2(df, random_state=42)

    stab = bundle.internal_development_stability
    sp = bundle.split_spec
    assert stab["strictly_within_development_verified"] is True
    assert stab["strictly_non_overlapping_verified"] is True

    anchor = stab["reference_anchor"]
    assert anchor is not None
    assert anchor["train_end_utc"] < sp["holdout_start_utc"]
    assert len(stab["folds"]) == 2

    for fold in stab["folds"]:
        assert fold["strictly_within_development"] is True
        assert fold["zero_overlap_verified"] is True
        assert anchor["train_end_utc"] < fold["eval_start_utc"]
        assert fold["train_end_utc"] < fold["eval_start_utc"]
        assert fold["eval_end_utc"] <= sp["dev_end_utc"]
        assert fold["eval_end_utc"] < sp["holdout_start_utc"]
        assert fold["train_bars"] + fold["eval_bars"] <= sp["dev_bars"]


def test_v8_2_holdout_evaluator_never_calls_fit_methods() -> None:
    df_ext = _make_synthetic_multi_regime_ohlcv(n_bars=1550, seed=51)
    df = df_ext.iloc[:1400].copy()
    bundle, feat_bundle, _ = train_regime_model_v8_2(df, random_state=42)

    valid_idx = np.flatnonzero(feat_bundle.valid_mask)
    inner_bars = bundle.split_spec["inner_train_bars"]
    dev_bars = bundle.split_spec["dev_bars"]
    x_inner = feat_bundle.frame.loc[valid_idx[:inner_bars], MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    x_val = feat_bundle.frame.loc[valid_idx[inner_bars:dev_bars], MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    x_ho = feat_bundle.frame.loc[valid_idx[dev_bars:], MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    times_ho = feat_bundle.frame.loc[valid_idx[dev_bars:], "time"].to_numpy()
    label_map = {p["cluster_id"]: p["label"] for p in bundle.cluster_profiles}

    # Build a frozen Inner-Train model and wrap BOTH dev and inner models in zero-fit proxies
    _, inner_sc, inner_km = _evaluate_candidate_k_on_validation(
        x_inner,
        x_val,
        k=bundle.metadata["n_clusters"],
        random_state=42,
    )
    scaler_proxy = _NoFitScalerProxy(bundle.scaler)
    km_proxy = _NoFitKMeansProxy(bundle.kmeans)
    inner_scaler_proxy = _NoFitScalerProxy(inner_sc)
    inner_km_proxy = _NoFitKMeansProxy(inner_km)

    times_valid = feat_bundle.frame.loc[valid_idx, "time"].to_numpy()
    split_spec_obj = compute_three_way_chronological_split(
        valid_idx,
        times_valid,
        total_bars=feat_bundle.total_bars,
        warmup_bars=feat_bundle.warmup_bars,
    )

    report, ho_labels = evaluate_frozen_model_on_holdout(
        scaler_proxy,
        km_proxy,
        x_holdout_raw=x_ho,
        times_holdout=times_ho,
        cluster_labels_map=label_map,
        random_state=42,
        inner_train_model=(inner_scaler_proxy, inner_km_proxy),
        split_spec=split_spec_obj,
    )
    # Dev scaler transforms x_ho (1) + inner centroids into dev space (1) = 2; zero fits
    assert scaler_proxy.transform_calls == 2
    assert km_proxy.predict_calls == 1
    assert inner_scaler_proxy.transform_calls == 1
    assert inner_km_proxy.predict_calls == 1
    assert report["evaluation_mode"] == "transform_and_predict_only_zero_fitting"
    assert report["holdout_bars"] == len(x_ho)
    assert len(ho_labels) == len(x_ho)

    drift = report["forward_drift_vs_inner_train"]
    assert drift is not None
    assert drift["scope"] == "forward_drift_transform_and_predict_only"
    assert drift["inner_train_start_utc"] == bundle.split_spec["inner_train_start_utc"]
    assert drift["inner_train_end_utc"] == bundle.split_spec["inner_train_end_utc"]
    assert drift["development_start_utc"] == bundle.split_spec["dev_start_utc"]
    assert drift["development_end_utc"] == bundle.split_spec["dev_end_utc"]
    assert drift["holdout_start_utc"] == bundle.split_spec["holdout_start_utc"]
    assert drift["holdout_end_utc"] == bundle.split_spec["holdout_end_utc"]

    # Also verify prospective evaluator on genuinely future bars (> holdout_end_utc) never calls fit
    bundle_proxied = type(bundle)(
        **{
            **bundle.__dict__,
            "scaler": _NoFitScalerProxy(bundle.scaler),
            "kmeans": _NoFitKMeansProxy(bundle.kmeans),
        }
    )
    future_start_utc = str(df_ext["time"].iloc[1400])
    assert future_start_utc > bundle.split_spec["holdout_end_utc"]
    prosp_report, prosp_labels = evaluate_prospective_holdout_v8_2(
        df_ext,
        bundle_proxied,
        prospective_start_utc=future_start_utc,
        random_state=42,
    )
    assert bundle_proxied.scaler.transform_calls == 1
    assert bundle_proxied.kmeans.predict_calls == 1
    assert prosp_report["holdout_provenance"] == "prospective_untouched_holdout"
    assert prosp_report["holdout_bars"] == 150
    assert prosp_report["holdout_start_utc"] == future_start_utc
    assert len(prosp_labels) == 150


def test_v8_2_deterministic_reproducibility() -> None:
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1200, seed=61)
    b1, _, lbl1 = train_regime_model_v8_2(df, random_state=42)
    b2, _, lbl2 = train_regime_model_v8_2(df, random_state=42)

    assert b1.metadata["n_clusters"] == b2.metadata["n_clusters"]
    assert b1.metadata["recommended_k"] == b2.metadata["recommended_k"]
    assert b1.multi_k_comparison == b2.multi_k_comparison
    assert b1.development_metrics == b2.development_metrics
    assert b1.validation_metrics == b2.validation_metrics
    assert b1.holdout_evaluation == b2.holdout_evaluation
    assert b1.cluster_profiles == b2.cluster_profiles
    np.testing.assert_array_equal(b1.scaler.mean_, b2.scaler.mean_)
    np.testing.assert_allclose(b1.kmeans.cluster_centers_, b2.kmeans.cluster_centers_, rtol=0.0, atol=1e-12)
    np.testing.assert_array_equal(lbl1, lbl2)


def test_v8_2_artifact_isolation_no_fallback_and_b8_1_preservation(tmp_path: Path) -> None:
    # Record real B8.1 hashes if persisted in workspace so we prove zero modification
    b8_1_model = DEFAULT_MODELS_DIR / LATEST_MODEL_FILENAME
    b8_1_meta = DEFAULT_MODELS_DIR / LATEST_META_FILENAME
    b8_1_hashes_before = {}
    for p in (b8_1_model, b8_1_meta):
        if p.exists():
            b8_1_hashes_before[p] = _sha256(p)

    # Default v8_2 storage directory is strictly separate from v8_1
    assert V8_2_MODELS_DIR.name == "v8_2"
    assert V8_2_MODELS_DIR.resolve() != DEFAULT_MODELS_DIR.resolve()

    df = _make_synthetic_multi_regime_ohlcv(n_bars=1200, seed=71)
    bundle, _, labels_train = train_regime_model_v8_2(df, random_state=42)

    # 1. Refuses to write B8.2 into protected B8.1, legacy B8 root, or unauthorized subdirs under legacy B8
    with pytest.raises(ValueError, match="protected B8.1"):
        save_regime_model_v8_2(bundle, models_dir=DEFAULT_MODELS_DIR)
    with pytest.raises(ValueError, match="protected legacy B8"):
        save_regime_model_v8_2(bundle, models_dir=LEGACY_B8_MODELS_DIR)
    with pytest.raises(ValueError, match="may only be persisted under"):
        save_regime_model_v8_2(bundle, models_dir=LEGACY_B8_MODELS_DIR / "unauthorized_dir")
    with pytest.raises(ValueError, match="may only be persisted under"):
        save_regime_model_v8_2(bundle, models_dir=DEFAULT_MODELS_DIR / "nested")

    # 2. Loading from an empty v8_2 directory fails cleanly with ZERO fallback to B8.1
    empty_v8_2 = tmp_path / "empty_v8_2"
    with pytest.raises(RegimeModelNotFoundError):
        load_regime_model_v8_2(models_dir=empty_v8_2)

    # 3. Placing a B8.1 artifact at the v8_2 filename is rejected explicitly
    wrong_ver_dir = tmp_path / "wrong_version_v8_2"
    wrong_ver_dir.mkdir()
    joblib.dump({"metadata": {"model_version": "B8.1"}}, wrong_ver_dir / V8_2_LATEST_MODEL_FILENAME)
    with pytest.raises(ValueError, match="expected 'B8.2'"):
        load_regime_model_v8_2(models_dir=wrong_ver_dir)

    # 4. Save & reload cleanly in isolated v8_2 path and verify bit-exact inference
    iso_v8_2 = tmp_path / "v8_2"
    latest_path, meta_path = save_regime_model_v8_2(bundle, models_dir=iso_v8_2)
    assert latest_path.name == V8_2_LATEST_MODEL_FILENAME
    assert meta_path.name == V8_2_LATEST_META_FILENAME
    assert (iso_v8_2 / f"smarttrend_regime_v8_2_kmeans_k{bundle.metadata['n_clusters']}.joblib").exists()

    reloaded = load_regime_model_v8_2(models_dir=iso_v8_2)
    assert reloaded.metadata["model_version"] == "B8.2"
    assert reloaded.metadata["holdout_used_in_k_selection"] is False
    _, labels_reloaded = classify_historical_regimes_v8_2(df, reloaded)
    np.testing.assert_array_equal(labels_reloaded, labels_train)

    # 5. Confirm real B8.1 artifacts in workspace remain bit-for-bit untouched
    for p, before_hash in b8_1_hashes_before.items():
        assert _sha256(p) == before_hash


def test_v8_2_candidate_inner_train_scaler_isolation() -> None:
    """Candidate K evaluation must fit StandardScaler strictly on Inner Train (NOT Validation or Dev)."""
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=81)
    feat_bundle = build_causal_regime_features(df)
    valid_idx = np.flatnonzero(feat_bundle.valid_mask)
    times_valid = feat_bundle.frame.loc[valid_idx, "time"].to_numpy()
    split_spec = compute_three_way_chronological_split(
        valid_idx,
        times_valid,
        total_bars=feat_bundle.total_bars,
        warmup_bars=feat_bundle.warmup_bars,
    )
    x_valid = feat_bundle.frame.loc[valid_idx, MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    x_inner = x_valid[: split_spec.inner_train_end_pos].copy()
    x_val = x_valid[split_spec.inner_train_end_pos : split_spec.dev_end_pos].copy()
    # Strongly shift validation features so any leakage into candidate scaler is immediately visible
    x_val[:, 0] = x_val[:, 0] + 50.0
    x_val[:, -1] = x_val[:, -1] * 25.0
    x_dev = np.vstack([x_inner, x_val])

    _, cand_scaler, _ = _evaluate_candidate_k_on_validation(x_inner, x_val, k=3, random_state=42)

    ref_inner_scaler = StandardScaler().fit(x_inner)
    ref_dev_scaler = StandardScaler().fit(x_dev)

    np.testing.assert_allclose(cand_scaler.mean_, ref_inner_scaler.mean_, rtol=0.0, atol=1e-12)
    np.testing.assert_allclose(cand_scaler.scale_, ref_inner_scaler.scale_, rtol=0.0, atol=1e-12)
    assert not np.allclose(cand_scaler.mean_, ref_dev_scaler.mean_, rtol=0.0, atol=1e-4)


def test_v8_2_select_optimal_k_uses_validation_only_and_ignores_holdout_keys() -> None:
    """select_optimal_k_v8_2 must score using validation + inner-train stability only,
    penalize micro-clusters and flickering, and completely ignore stray test_*/holdout_* keys.
    """
    base_rows = [
        {
            "k": 3,
            "val_silhouette_score": 0.28,
            "val_davies_bouldin_score": 1.35,
            "min_val_cluster_share_pct": 18.0,
            "val_self_transition_pct": 90.0,
            "min_val_self_transition_pct": 85.0,
            "val_mean_persistence_bars": 12.0,
            "excessive_switching_clusters_val": 0,
            "seed_stability_ari": 0.96,
            "prefix_refit_centroid_shift": 0.08,
            "inner_train_davies_bouldin_score": 1.30,
        },
        {
            "k": 4,
            "val_silhouette_score": 0.30,  # Slightly higher raw silhouette, but micro-cluster + flicker
            "val_davies_bouldin_score": 1.32,
            "min_val_cluster_share_pct": 3.0,      # < 5% micro-cluster penalty (-0.30)
            "val_self_transition_pct": 72.0,
            "min_val_self_transition_pct": 48.0,
            "val_mean_persistence_bars": 3.2,      # < 4 bars penalty (-0.25)
            "excessive_switching_clusters_val": 2,  # 2 flickering clusters penalty (-0.30)
            "seed_stability_ari": 0.90,
            "prefix_refit_centroid_shift": 0.15,
            "inner_train_davies_bouldin_score": 1.28,
        },
    ]

    clean_rows = [dict(r) for r in base_rows]
    best_k_clean, rationale_clean = select_optimal_k_v8_2(clean_rows)
    assert best_k_clean == 3
    assert clean_rows[0]["selection_score"] > clean_rows[1]["selection_score"]
    # Verify micro-cluster & persistence penalties actually reduced k=4 components
    assert clean_rows[1]["selection_breakdown"]["val_balance_component"] == 0.0
    assert clean_rows[1]["selection_breakdown"]["val_persistence_component"] == 0.0
    assert "0% holdout data used" in rationale_clean

    # Inject adversarial holdout/test keys strongly favoring k=4; result MUST be bit-for-bit identical
    poisoned_rows = [dict(r) for r in base_rows]
    poisoned_rows[0].update({"holdout_silhouette_score": -0.99, "test_silhouette_score": -0.99})
    poisoned_rows[1].update({"holdout_silhouette_score": 0.99, "test_silhouette_score": 0.99})
    best_k_poisoned, rationale_poisoned = select_optimal_k_v8_2(poisoned_rows)
    assert best_k_poisoned == best_k_clean
    assert rationale_poisoned == rationale_clean
    assert poisoned_rows[0]["selection_score"] == clean_rows[0]["selection_score"]
    assert poisoned_rows[1]["selection_score"] == clean_rows[1]["selection_score"]


def test_v8_2_rejects_unsorted_duplicate_and_invalid_interior_timestamps() -> None:
    """Every adjacent timestamp across the valid range must be strictly increasing in UTC."""
    df_base = _make_synthetic_multi_regime_ohlcv(n_bars=1000, seed=91)

    # 1. Swapped interior timestamps inside Inner Train
    df_swapped = df_base.copy()
    t_a, t_b = df_swapped.loc[400, "time"], df_swapped.loc[401, "time"]
    df_swapped.loc[400, "time"], df_swapped.loc[401, "time"] = t_b, t_a
    with pytest.raises(ValueError, match="strictly monotonically increasing with no duplicates"):
        train_regime_model_v8_2(df_swapped, random_state=42)

    # 2. Duplicate interior timestamp inside Validation
    df_dup = df_base.copy()
    df_dup.loc[700, "time"] = df_dup.loc[699, "time"]
    with pytest.raises(ValueError, match="strictly monotonically increasing with no duplicates"):
        train_regime_model_v8_2(df_dup, random_state=42)

    # 3. Unparseable timestamp inside Holdout (rejected by both train_regime_model_v8_2 and split validator)
    df_bad = df_base.copy()
    df_bad.loc[950, "time"] = "not-a-timestamp"
    with pytest.raises(ValueError):
        train_regime_model_v8_2(df_bad, random_state=42)

    feat_base = build_causal_regime_features(df_base)
    valid_idx = np.flatnonzero(feat_base.valid_mask)
    bad_times = feat_base.frame.loc[valid_idx, "time"].to_numpy().copy()
    bad_times[len(bad_times) - 10] = "not-a-timestamp"
    with pytest.raises(ValueError, match="invalid or unparseable timestamps"):
        compute_three_way_chronological_split(
            valid_idx,
            bad_times,
            total_bars=feat_base.total_bars,
            warmup_bars=feat_base.warmup_bars,
        )


def test_v8_2_prospective_holdout_rejects_historical_and_naive_timestamps() -> None:
    """Prospective evaluation must reject any timestamp <= holdout_end_utc or timezone-naive."""
    df_ext = _make_synthetic_multi_regime_ohlcv(n_bars=1500, seed=101)
    df_train = df_ext.iloc[:1400].copy()
    bundle, _, _ = train_regime_model_v8_2(df_train, random_state=42)

    # Rejects holdout_start_utc (retrospective)
    with pytest.raises(ValueError, match="must be strictly after"):
        evaluate_prospective_holdout_v8_2(
            df_train,
            bundle,
            prospective_start_utc=bundle.split_spec["holdout_start_utc"],
        )

    # Rejects holdout_end_utc (equal, not strictly after)
    with pytest.raises(ValueError, match="must be strictly after"):
        evaluate_prospective_holdout_v8_2(
            df_train,
            bundle,
            prospective_start_utc=bundle.split_spec["holdout_end_utc"],
        )

    # Rejects in-sample timestamp
    with pytest.raises(ValueError, match="must be strictly after"):
        evaluate_prospective_holdout_v8_2(
            df_train,
            bundle,
            prospective_start_utc=bundle.split_spec["val_start_utc"],
        )

    # Rejects timezone-naive future timestamp
    naive_future = str(df_ext["time"].iloc[1400]).rstrip("Z")
    with pytest.raises(ValueError, match="timezone-aware"):
        evaluate_prospective_holdout_v8_2(
            df_ext,
            bundle,
            prospective_start_utc=naive_future,
        )

    # Accepts strictly future timezone-aware UTC timestamp
    valid_future = str(df_ext["time"].iloc[1400])
    report, labels = evaluate_prospective_holdout_v8_2(
        df_ext,
        bundle,
        prospective_start_utc=valid_future,
    )
    assert report["holdout_provenance"] == "prospective_untouched_holdout"
    assert report["holdout_start_utc"] == valid_future
    assert report["holdout_bars"] == 100
    assert len(labels) == 100


def test_v8_2_b5_regime_attribution_split_boundaries_and_metadata() -> None:
    """B5 regime attribution must preserve split boundaries, UTC metadata, dynamic split %,
    assignment rule, and trade-lifecycle boundary accounting disclosure.
    """
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=111)
    bundle, _, labels_full = train_regime_model_v8_2(
        df,
        inner_train_ratio=0.55,
        val_ratio=0.20,
        holdout_ratio=0.25,
        random_state=42,
    )
    attr = compute_b5_strategy_performance_by_regime_v8_2(
        df,
        ml_labels_full=labels_full,
        bundle=bundle,
    )

    assert "accounting_note" in attr
    assert "trade-lifecycle accounting boundary" in attr["accounting_note"]
    assert "NOT represent ML model leakage" in attr["accounting_note"]

    sp = bundle.split_spec
    assert attr["inner_train"]["split_pct"] == 55.0
    assert attr["validation"]["split_pct"] == 20.0
    assert attr["development"]["split_pct"] == 75.0
    assert attr["final_holdout"]["split_pct"] == 25.0

    assert "55%" in attr["inner_train"]["attribution_scope"]
    assert "55%..75%" in attr["validation"]["attribution_scope"]
    assert "75%" in attr["development"]["attribution_scope"]
    assert "75%..100%" in attr["final_holdout"]["attribution_scope"]

    assert attr["inner_train"]["start_utc"] == sp["inner_train_start_utc"]
    assert attr["inner_train"]["end_utc"] == sp["inner_train_end_utc"]
    assert attr["validation"]["start_utc"] == sp["val_start_utc"]
    assert attr["validation"]["end_utc"] == sp["val_end_utc"]
    assert attr["development"]["start_utc"] == sp["dev_start_utc"]
    assert attr["development"]["end_utc"] == sp["dev_end_utc"]
    assert attr["final_holdout"]["start_utc"] == sp["holdout_start_utc"]
    assert attr["final_holdout"]["end_utc"] == sp["holdout_end_utc"]

    for split_key in ("inner_train", "validation", "development", "final_holdout"):
        assert attr[split_key]["assignment_rule"] == "signal_bar_index"
        assert len(attr[split_key]["buy"]) == bundle.metadata["n_clusters"]
        assert len(attr[split_key]["sell"]) == bundle.metadata["n_clusters"]
        assert len(attr[split_key]["combined"]) == bundle.metadata["n_clusters"]

    # Inner Train + Validation partitions Development exactly without overlap or gaps
    assert (
        attr["inner_train"]["combined_total_trades"] + attr["validation"]["combined_total_trades"]
        == attr["development"]["combined_total_trades"]
    )
    assert (
        attr["inner_train"]["buy_total_trades"] + attr["validation"]["buy_total_trades"]
        == attr["development"]["buy_total_trades"]
    )
    assert (
        attr["inner_train"]["sell_total_trades"] + attr["validation"]["sell_total_trades"]
        == attr["development"]["sell_total_trades"]
    )


def test_v8_2_b7_comparison_disjoint_masks_and_validation_in_sample_disclosure() -> None:
    """B7 comparison masks for Development and Holdout must be disjoint, and Validation
    must explicitly declare that it uses in-sample final Development-refitted labels.
    """
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=121)
    bundle, feat_bundle, _ = train_regime_model_v8_2(df, random_state=42)

    b7 = bundle.b7_comparison_by_split
    sp = bundle.split_spec

    assert b7["development"]["is_in_sample_for_final_model"] is True
    assert b7["validation"]["is_in_sample_for_final_model"] is True
    assert "NOT out-of-sample" in b7["validation"]["scope_note"]
    assert b7["final_holdout"]["is_in_sample_for_final_model"] is False

    assert b7["development"]["start_utc"] == sp["dev_start_utc"]
    assert b7["development"]["end_utc"] == sp["dev_end_utc"]
    assert b7["validation"]["start_utc"] == sp["val_start_utc"]
    assert b7["validation"]["end_utc"] == sp["val_end_utc"]
    assert b7["final_holdout"]["start_utc"] == sp["holdout_start_utc"]
    assert b7["final_holdout"]["end_utc"] == sp["holdout_end_utc"]

    # Disjointness sanity: Development + Holdout overlap bars must equal total valid&b7_ready bars
    # (zero overlap, zero dropped bars), and Validation overlap cannot exceed Development overlap.
    from backtesting.diagnostics import classify_causal_market_regimes

    _, _, b7_ready = classify_causal_market_regimes(df)
    total_overlap = int(np.sum(feat_bundle.valid_mask & b7_ready))
    dev_bars = b7["development"]["overlap_bars"]
    val_bars = b7["validation"]["overlap_bars"]
    ho_bars = b7["final_holdout"]["overlap_bars"]
    assert val_bars <= dev_bars
    assert dev_bars + ho_bars == total_overlap
    assert dev_bars + ho_bars <= bundle.metadata["valid_bars"]


def test_v8_2_manual_override_and_dynamic_split_reporting_labels() -> None:
    """Manual n_clusters override and non-default split ratios must propagate dynamically
    across metadata, stability, drift, and B7 reporting without hardcoded 50/20/30 strings.
    """
    df = _make_synthetic_multi_regime_ohlcv(n_bars=1400, seed=131)
    bundle, _, _ = train_regime_model_v8_2(
        df,
        n_clusters=4,
        compare_k=(3, 4, 5),
        inner_train_ratio=0.55,
        val_ratio=0.20,
        holdout_ratio=0.25,
        random_state=42,
    )

    assert bundle.metadata["selection_mode"] == "manual_override"
    assert bundle.metadata["n_clusters"] == 4
    assert bundle.metadata["recommended_k"] in (3, 4, 5)
    assert "Manual override selected k=4" in bundle.k_selection_rationale

    # Verify dynamic split percentages appear and hardcoded 50/20/30 defaults do NOT
    assert "55%" in bundle.metadata["scaler_type"]
    assert "75%" in bundle.metadata["scaler_type"]
    assert "50%" not in bundle.metadata["scaler_type"]
    assert "70%" not in bundle.metadata["scaler_type"]
    assert bundle.metadata["split_summary_label"] == "Inner Train 55% / Validation 20% / Locked Final Holdout 25%"

    stab = bundle.internal_development_stability
    assert stab["dev_ratio"] == 0.75
    assert stab["dev_range_label"] == "[0..75%)"
    assert "[0..75%)" in stab["alignment_method"]
    assert "[0..70%)" not in stab["alignment_method"]
    assert "[0..75%)" in stab["stability_metric_disclaimer"]
    assert "[0..70%)" not in stab["stability_metric_disclaimer"]

    drift = bundle.holdout_evaluation["forward_drift_vs_inner_train"]
    assert drift is not None
    assert "[0..55%)" in drift["comparison"]
    assert "[0..75%)" in drift["comparison"]
    assert "[75%..100%)" in drift["comparison"]
    assert "[0..50%)" not in drift["comparison"]
    assert "[70%..100%)" not in drift["comparison"]

    b7 = bundle.b7_comparison_by_split
    assert b7["development"]["split_pct"] == 75.0
    assert b7["validation"]["split_pct"] == 20.0
    assert b7["final_holdout"]["split_pct"] == 25.0
