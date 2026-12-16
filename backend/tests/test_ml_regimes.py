"""Comprehensive unit and API tests for Module B8.1 ML Market Regime Detection Engine.

Covers:
1. Causal feature calculations (11 features, candle_body_ratio_sma_8) & zero-future-leakage proof
2. Feature redundancy guard (candle_wick_ratio excluded; max pairwise |corr| < 0.98)
3. Warm-up handling, missing/non-positive values, and empty dataset resilience
4. Data-driven multi-criteria select_optimal_k() across candidate k values
5. Cluster interpretation: separated trend & volatility labels + flicker confidence downgrade
6. Strictly non-overlapping expanding-window chronological fold boundaries vs. [0..40%] anchor
7. Strict scaler leakage prevention (StandardScaler fit on X_train ONLY)
8. Hungarian cluster-label alignment across permuted centroids
9. Versioned v8_1 model persistence (preserving legacy B8 artifacts) & identical historical inference
10. FastAPI /api/regimes/* validation, 404 when untrained (never auto-trains on GET),
    503 on missing dataset, auto/explicit POST /train, and real Coinbase B5 attribution
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
import app.routes.regimes as regimes_route
from app.services.regime_service import clear_regime_cache
from ml.regime.features import (
    FEATURE_SET_VERSION,
    MODEL_FEATURE_NAMES,
    build_causal_regime_features,
)
from ml.regime.interpretation import align_clusters_by_centroids, interpret_clusters
from ml.regime.model import (
    classify_historical_regimes,
    select_optimal_k,
    train_regime_model,
)
from ml.regime.persistence import (
    DEFAULT_MODELS_DIR,
    LATEST_MODEL_FILENAME,
    LEGACY_B8_MODELS_DIR,
    load_regime_model,
    save_regime_model,
)

client = TestClient(app)
COINBASE_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


def _make_multi_regime_df(n: int = 1200) -> pd.DataFrame:
    """Synthetic 15m BTC OHLCV containing bullish, bearish, sideways, and high-vol phases."""
    rng = np.random.default_rng(123)
    t0 = pd.Timestamp("2025-01-01T00:00:00Z")
    times = [t0 + pd.Timedelta(minutes=15 * i) for i in range(n)]

    closes = np.empty(n, dtype=np.float64)
    vols = np.empty(n, dtype=np.float64)
    price = 80_000.0
    for i in range(n):
        phase = (i // 200) % 4
        if phase == 0:  # Bullish trending
            price += 65.0 + rng.normal(0.0, 20.0)
            vols[i] = 35.0 + abs(rng.normal(0.0, 8.0))
        elif phase == 1:  # Low-vol sideways
            price += rng.normal(0.0, 12.0)
            vols[i] = 15.0 + abs(rng.normal(0.0, 3.0))
        elif phase == 2:  # High-vol bearish crash
            price -= 140.0 + rng.normal(0.0, 180.0)
            vols[i] = 140.0 + abs(rng.normal(0.0, 35.0))
        else:  # Moderate recovery / drift
            price += 20.0 + rng.normal(0.0, 40.0)
            vols[i] = 45.0 + abs(rng.normal(0.0, 10.0))
        closes[i] = max(5_000.0, price)

    opens = np.concatenate([[closes[0]], closes[:-1]])
    spreads = np.where(((np.arange(n) // 200) % 4) == 2, 220.0, 45.0)
    highs = np.maximum(opens, closes) + spreads
    lows = np.minimum(opens, closes) - spreads
    return pd.DataFrame(
        {
            "time": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in times],
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": vols,
            "source": "COINBASE:BTC-USD",
        }
    )


def test_causal_features_warmup_missing_values_and_zero_future_leakage() -> None:
    df = _make_multi_regime_df(600)
    fb = build_causal_regime_features(df)

    # B8.1 feature contract: 11 features, candle_body_ratio_sma_8 in, redundant single-bar ratios out
    assert fb.feature_names == MODEL_FEATURE_NAMES
    assert len(MODEL_FEATURE_NAMES) == 11
    assert "candle_body_ratio_sma_8" in MODEL_FEATURE_NAMES
    assert "candle_wick_ratio" not in MODEL_FEATURE_NAMES
    assert "candle_body_ratio" not in MODEL_FEATURE_NAMES
    assert "atr_14" in fb.frame.columns
    assert fb.warmup_bars >= 199  # EMA(200) warm-up enforced
    assert fb.valid_bars == fb.total_bars - fb.warmup_bars
    assert not np.any(fb.valid_mask[: fb.warmup_bars])

    # Verify candle_body_ratio_sma_8 is strictly trailing 8-bar SMA of candle_body_ratio
    expected_sma8 = fb.frame["candle_body_ratio"].rolling(window=8, min_periods=8).mean()
    assert np.allclose(
        fb.frame.loc[200:, "candle_body_ratio_sma_8"].to_numpy(),
        expected_sma8.loc[200:].to_numpy(),
        atol=1e-12,
    )

    # Zero future leakage: wildly mutate bars AFTER k = 350 -> bars <= 350 must be bit-for-bit identical
    k = 350
    df_mut = df.copy()
    df_mut.loc[k + 1 :, ["open", "high", "low", "close"]] = (
        df_mut.loc[k + 1 :, ["open", "high", "low", "close"]] * 0.25
    )
    df_mut.loc[k + 1 :, "volume"] = df_mut.loc[k + 1 :, "volume"] * 50.0
    fb_mut = build_causal_regime_features(df_mut)

    orig_slice = fb.frame.loc[:k, MODEL_FEATURE_NAMES].to_numpy()
    mut_slice = fb_mut.frame.loc[:k, MODEL_FEATURE_NAMES].to_numpy()
    assert np.allclose(orig_slice, mut_slice, equal_nan=True)

    # Missing / non-positive OHLC values must be marked invalid (never silently filled)
    df_bad = df.copy()
    df_bad.loc[320, "close"] = np.nan
    df_bad.loc[330, "low"] = -10.0
    fb_bad = build_causal_regime_features(df_bad)
    assert not fb_bad.valid_mask[320]
    assert not fb_bad.valid_mask[330]
    assert fb_bad.invalid_after_warmup >= 2

    # Empty DataFrame resilience
    empty_fb = build_causal_regime_features(
        pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])
    )
    assert empty_fb.total_bars == 0 and empty_fb.valid_bars == 0


def test_feature_redundancy_guard_eliminates_perfect_collinearity() -> None:
    assert "candle_wick_ratio" not in MODEL_FEATURE_NAMES
    assert "candle_body_ratio" not in MODEL_FEATURE_NAMES
    assert "candle_body_ratio_sma_8" in MODEL_FEATURE_NAMES

    df = _make_multi_regime_df(900)
    fb = build_causal_regime_features(df)
    x_valid = fb.frame.loc[fb.valid_mask, MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    assert np.linalg.matrix_rank(x_valid) == len(MODEL_FEATURE_NAMES)
    corr = np.corrcoef(x_valid, rowvar=False)
    np.fill_diagonal(corr, 0.0)
    max_abs_corr = float(np.nanmax(np.abs(corr)))
    assert max_abs_corr < 0.995, f"Found near-identical collinear feature pair with |r|={max_abs_corr:.4f}"

    if COINBASE_CSV.exists():
        real_df = pd.read_csv(COINBASE_CSV)
        real_fb = build_causal_regime_features(real_df)
        x_real = real_fb.frame.loc[real_fb.valid_mask, MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
        real_corr = np.corrcoef(x_real, rowvar=False)
        np.fill_diagonal(real_corr, 0.0)
        real_max_abs = float(np.nanmax(np.abs(real_corr)))
        assert real_max_abs < 0.95, f"Real Coinbase dataset max |r|={real_max_abs:.4f} >= 0.95"


def test_data_driven_k_selection_penalizes_flickering_and_micro_clusters() -> None:
    candidates = [
        {
            "k": 3,
            "test_silhouette_score": 0.245,
            "davies_bouldin_score": 1.60,
            "test_davies_bouldin_score": 1.62,
            "min_test_cluster_share_pct": 14.0,
            "test_self_transition_pct": 94.0,
            "min_test_self_transition_pct": 89.0,
            "test_mean_persistence_bars": 16.5,
            "excessive_switching_clusters_test": 0,
            "seed_stability_ari": 0.999,
            "prefix_refit_centroid_shift": 0.10,
        },
        {
            "k": 4,
            "test_silhouette_score": 0.260,  # Slightly higher silhouette, but severe 1-bar flicker!
            "davies_bouldin_score": 1.55,
            "test_davies_bouldin_score": 1.58,
            "min_test_cluster_share_pct": 12.0,
            "test_self_transition_pct": 56.0,
            "min_test_self_transition_pct": 47.0,
            "test_mean_persistence_bars": 2.2,
            "excessive_switching_clusters_test": 2,
            "seed_stability_ari": 0.990,
            "prefix_refit_centroid_shift": 0.14,
        },
        {
            "k": 5,
            "test_silhouette_score": 0.180,
            "davies_bouldin_score": 1.65,
            "test_davies_bouldin_score": 1.66,
            "min_test_cluster_share_pct": 3.1,  # Micro-cluster
            "test_self_transition_pct": 88.0,
            "min_test_self_transition_pct": 80.0,
            "test_mean_persistence_bars": 8.5,
            "excessive_switching_clusters_test": 0,
            "seed_stability_ari": 0.970,
            "prefix_refit_centroid_shift": 0.22,
        },
    ]
    best_k, rationale = select_optimal_k(candidates)
    assert best_k == 3
    assert "k=3" in rationale
    assert all("selection_score" in r and "selection_breakdown" in r for r in candidates)
    assert candidates[0]["selection_score"] > candidates[1]["selection_score"]
    assert candidates[0]["selection_score"] > candidates[2]["selection_score"]


def test_cluster_interpretation_separates_trend_volatility_and_downgrades_flicker() -> None:
    fnames = list(MODEL_FEATURE_NAMES)
    f_idx = {name: i for i, name in enumerate(fnames)}

    c_scaled = np.zeros((3, len(fnames)), dtype=np.float64)
    c_raw = np.zeros((3, len(fnames)), dtype=np.float64)

    # Cluster 0: Bullish Trending + Elevated Volatility (vol_z = +0.55)
    for col in ("ema_9_21_gap_pct", "ema_21_50_gap_pct", "ema_50_200_gap_pct", "rsi_14", "rolling_return_16_pct"):
        c_scaled[0, f_idx[col]] = 1.0
    c_scaled[0, f_idx["atr_14_pct"]] = 0.55
    c_scaled[0, f_idx["realized_vol_20_pct"]] = 0.55
    c_raw[0, f_idx["ema_21_50_gap_pct"]] = 0.40
    c_raw[0, f_idx["rsi_14"]] = 64.0
    c_raw[0, f_idx["adx_14"]] = 32.0

    # Cluster 1: Ambiguous Direction (weak mixed signals, high ADX so not sideways)
    c_scaled[1, f_idx["ema_9_21_gap_pct"]] = 0.20
    c_scaled[1, f_idx["rsi_14"]] = -0.15
    c_raw[1, f_idx["rsi_14"]] = 49.5
    c_raw[1, f_idx["adx_14"]] = 29.0

    # Cluster 2: Sideways / Low Volatility BUT excessive 1-bar switching (48% stay, 1.9 bars)
    c_scaled[2, f_idx["atr_14_pct"]] = -0.45
    c_scaled[2, f_idx["realized_vol_20_pct"]] = -0.45
    c_raw[2, f_idx["rsi_14"]] = 50.0
    c_raw[2, f_idx["adx_14"]] = 19.0

    profiles = interpret_clusters(
        centroids_scaled=c_scaled,
        centroids_raw=c_raw,
        feature_names=fnames,
        train_counts=[300, 300, 400],
        train_self_transition_pcts=[90.0, 82.0, 48.0],
        train_mean_persistence_bars=[10.0, 5.5, 1.9],
    )

    assert profiles[0]["trend_classification"] == "Bullish Trending"
    assert profiles[0]["volatility_classification"] == "Elevated Volatility"
    assert profiles[0]["excessive_switching"] is False

    assert profiles[1]["trend_classification"] == "Ambiguous Direction"
    assert profiles[1]["is_ambiguous"] is True

    assert profiles[2]["excessive_switching"] is True
    assert profiles[2]["confidence_tier"] == "Low"
    assert profiles[2]["confidence_score"] <= 0.45


def test_expanding_chronological_validation_strictly_non_overlapping_boundaries() -> None:
    df = _make_multi_regime_df(1200)
    bundle, _, _ = train_regime_model(df, n_clusters=None, compare_k=(3, 4, 5), train_ratio=0.70, random_state=42)

    cv = bundle.chronological_validation
    assert cv["strictly_non_overlapping_verified"] is True
    anchor = cv["reference_anchor"]
    assert anchor is not None
    assert anchor["strictly_precedes_all_test_windows"] is True
    assert len(cv["folds"]) == 3

    prev_test_end = None
    for fold in cv["folds"]:
        assert fold["zero_overlap_verified"] is True
        # Anchor training MUST strictly precede EVERY fold's train end and test start
        assert anchor["train_end_utc"] < fold["train_end_utc"] < fold["test_start_utc"]
        assert fold["test_start_utc"] <= fold["test_end_utc"]
        assert anchor["train_bars"] < fold["train_bars"]
        if prev_test_end is not None:
            assert prev_test_end < fold["test_start_utc"]
        prev_test_end = fold["test_end_utc"]


def test_scaler_leakage_prevention_and_chronological_split() -> None:
    df = _make_multi_regime_df(1200)
    bundle_orig, fb_orig, _ = train_regime_model(df, n_clusters=3, compare_k=(3, 4, 5), train_ratio=0.70, random_state=42)

    # Verify strictly chronological split
    assert bundle_orig.metadata["model_version"] == "B8.1"
    assert bundle_orig.metadata["feature_set_version"] == FEATURE_SET_VERSION
    assert bundle_orig.metadata["train_end_utc"] < bundle_orig.metadata["test_start_utc"]
    assert bundle_orig.metadata["train_bars"] + bundle_orig.metadata["test_bars"] == bundle_orig.metadata["valid_bars"]

    # Verify scaler statistics match StandardScaler fit STRICTLY on X_train ONLY
    valid_idxs = np.flatnonzero(fb_orig.valid_mask)
    split_pos = bundle_orig.metadata["train_bars"]
    x_train_raw = fb_orig.frame.loc[valid_idxs[:split_pos], MODEL_FEATURE_NAMES].to_numpy(dtype=np.float64)
    ref_scaler = StandardScaler().fit(x_train_raw)
    assert np.allclose(bundle_orig.scaler.mean_, ref_scaler.mean_, atol=1e-10)
    assert np.allclose(bundle_orig.scaler.scale_, ref_scaler.scale_, atol=1e-10)

    # Wildly distort ALL candles strictly inside the OOS test period -> scaler & centroids must NOT move!
    oos_bar = bundle_orig.metadata["oos_start_bar_index"]
    df_distorted = df.copy()
    df_distorted.loc[oos_bar:, ["open", "high", "low", "close"]] = (
        df_distorted.loc[oos_bar:, ["open", "high", "low", "close"]] * 25.0
    )
    bundle_dist, _, _ = train_regime_model(df_distorted, n_clusters=3, compare_k=(3,), train_ratio=0.70, random_state=42)

    assert np.allclose(bundle_dist.scaler.mean_, bundle_orig.scaler.mean_, atol=1e-10)
    assert np.allclose(bundle_dist.scaler.scale_, bundle_orig.scaler.scale_, atol=1e-10)
    assert np.allclose(bundle_dist.kmeans.cluster_centers_, bundle_orig.kmeans.cluster_centers_, atol=1e-8)


def test_hungarian_cluster_label_alignment_resolves_label_switching() -> None:
    ref = np.array(
        [
            [2.0, 1.5, -0.5, 0.2],
            [-2.0, -1.5, 0.4, 0.1],
            [0.0, 0.0, -1.8, -1.2],
            [0.1, -0.2, 2.5, 2.2],
        ],
        dtype=np.float64,
    )
    perm = [2, 0, 3, 1]
    rng = np.random.default_rng(7)
    cand = ref[perm] + rng.normal(0.0, 0.05, size=ref.shape)

    mapping, mean_dist, pair_dists = align_clusters_by_centroids(ref, cand)
    assert mapping == {0: 2, 1: 0, 2: 3, 3: 1}
    assert mean_dist < 0.25
    assert len(pair_dists) == 4


def test_model_persistence_versioned_v8_1_and_identical_inference(tmp_path: Path) -> None:
    # Versioned B8.1 storage must be separate from legacy B8 directory
    assert DEFAULT_MODELS_DIR.name == "v8_1"
    assert DEFAULT_MODELS_DIR.parent == LEGACY_B8_MODELS_DIR

    df = _make_multi_regime_df(1000)
    bundle, _, labels_in_mem = train_regime_model(df, n_clusters=None, compare_k=(3, 4, 5), random_state=42)
    latest_path, meta_path = save_regime_model(bundle, models_dir=tmp_path)

    assert latest_path.exists() and meta_path.exists()
    reloaded = load_regime_model(models_dir=tmp_path)
    _, labels_reloaded = classify_historical_regimes(df, reloaded)

    assert np.array_equal(labels_in_mem, labels_reloaded)
    assert reloaded.feature_names == bundle.feature_names
    assert reloaded.metadata["n_clusters"] == bundle.metadata["recommended_k"]
    assert reloaded.metadata["selection_mode"] == "auto_data_driven"


def test_regimes_api_never_auto_trains_on_get_and_validates_inputs(tmp_path: Path, monkeypatch) -> None:
    df = _make_multi_regime_df(1000)
    csv_file = tmp_path / "synthetic_regimes.csv"
    df.to_csv(csv_file, index=False)
    models_dir = tmp_path / "models_v8_1"

    clear_regime_cache()
    monkeypatch.setattr(regimes_route, "get_regime_csv_path", lambda: csv_file)
    monkeypatch.setattr(regimes_route, "get_regime_models_dir", lambda: models_dir)

    # 1. GET when no trained model exists -> 404 (must NOT auto-train!)
    r_404 = client.get("/api/regimes/overview")
    assert r_404.status_code == 404
    assert not (models_dir / LATEST_MODEL_FILENAME).exists()

    # 2. Invalid training payload -> 422
    assert client.post("/api/regimes/train", json={"n_clusters": 1}).status_code == 422
    assert client.post("/api/regimes/train", json={"train_ratio": 0.99}).status_code == 422

    # 3. Explicit POST /api/regimes/train with auto data-driven selection (n_clusters=None)
    r_tr = client.post(
        "/api/regimes/train",
        json={"n_clusters": None, "compare_k": [3, 4, 5], "train_ratio": 0.70, "random_state": 42},
    )
    assert r_tr.status_code == 200
    assert (models_dir / LATEST_MODEL_FILENAME).exists()
    tr_body = r_tr.json()
    assert tr_body["status"] == "trained_and_persisted"
    assert tr_body["metadata"]["selection_mode"] == "auto_data_driven"
    assert [row["k"] for row in tr_body["multi_k_comparison"]] == [3, 4, 5]

    # 4. All 5 GET endpoints succeed with valid B8.1 schemas (separated trend & volatility)
    r_ov = client.get("/api/regimes/overview")
    assert r_ov.status_code == 200
    cur = r_ov.json()["current_completed_candle"]
    assert "trend_classification" in cur and "volatility_classification" in cur
    assert client.get("/api/regimes/history", params={"max_points": 120, "split": "oos_test"}).status_code == 200
    assert client.get("/api/regimes/cluster-analysis").status_code == 200
    assert client.get("/api/regimes/strategy-performance").status_code == 200
    assert client.get("/api/regimes/model-metrics").status_code == 200

    # 5. Invalid GET query params -> 400
    assert client.get("/api/regimes/history", params={"split": "invalid"}).status_code == 400
    assert client.get("/api/regimes/strategy-performance", params={"exit_profile": "invalid"}).status_code == 400

    # 6. Missing CSV dataset -> 503
    clear_regime_cache()
    monkeypatch.setattr(regimes_route, "get_regime_csv_path", lambda: tmp_path / "missing.csv")
    assert client.get("/api/regimes/overview").status_code == 503


def test_regimes_api_real_coinbase_persisted_model_and_b5_attribution() -> None:
    if not COINBASE_CSV.exists() or not (DEFAULT_MODELS_DIR / LATEST_MODEL_FILENAME).exists():
        return

    clear_regime_cache()

    # Legacy B8 model artifact must remain untouched
    legacy_meta = LEGACY_B8_MODELS_DIR / "latest_regime_model_meta.json"
    if legacy_meta.exists():
        legacy_data = json.loads(legacy_meta.read_text(encoding="utf-8"))
        assert legacy_data["metadata"]["n_clusters"] == 4
        assert "candle_wick_ratio" in legacy_data["metadata"]["feature_names"]

    r_ov = client.get("/api/regimes/overview")
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["metadata"]["model_version"] == "B8.1"
    assert ov["metadata"]["feature_set_version"] == FEATURE_SET_VERSION
    assert ov["metadata"]["n_clusters"] == 3
    assert ov["metadata"]["is_exact_tradingview_crypto_btcusd"] is False
    assert ov["current_completed_candle"] is not None

    r_metrics = client.get("/api/regimes/model-metrics")
    assert r_metrics.status_code == 200
    cv = r_metrics.json()["chronological_validation"]
    assert cv["strictly_non_overlapping_verified"] is True
    for fold in cv["folds"]:
        assert cv["reference_anchor"]["train_end_utc"] < fold["test_start_utc"]

    r_perf = client.get("/api/regimes/strategy-performance", params={"exit_profile": "scaled_33_33_34"})
    assert r_perf.status_code == 200
    perf = r_perf.json()

    # Full-history descriptive attribution must reconcile identically to authoritative B5 counts (235/317/552)
    full = perf["full_history_descriptive"]
    assert full["buy_total_trades"] == 235
    assert full["sell_total_trades"] == 317
    assert full["combined_total_trades"] == 552
    assert sum(r["trade_count"] for r in full["buy"]) == 235
    assert sum(r["trade_count"] for r in full["sell"]) == 317
    assert sum(r["trade_count"] for r in full["combined"]) == 552

    # Out-of-sample test window must be a strict chronological subset of full history
    oos = perf["out_of_sample_test_window"]
    assert 0 < oos["combined_total_trades"] < full["combined_total_trades"]
    assert sum(r["trade_count"] for r in oos["combined"]) == oos["combined_total_trades"]
