"""Deterministic thread-concurrency and single-flight tests for B7 & B8 service caches.

Uses threading.Barrier, threading.Event, and ThreadPoolExecutor rather than arbitrary
sleep delays to deterministically verify:
1. Simultaneous cold-cache requests trigger exactly one computation.
2. All waiting callers receive identical completed results.
3. Subsequent cached requests do not recompute.
4. Failed computations never poison the cache or deadlock waiters, and retries succeed.
5. Independent cache keys compute concurrently without blocking each other.
6. File modification and explicit clear() invalidate cached entries accurately.
7. Real local Coinbase BTC-USD 15m concurrent cold-start requests execute once.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from threading import Barrier, Event, Lock
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.services.diagnostics_service as diag_svc
import app.services.regime_service as reg_svc
from app.services.diagnostics_service import DiagnosticsStore
from app.services.regime_service import RegimeServiceStore
from ml.regime.persistence import DEFAULT_MODELS_DIR, LATEST_MODEL_FILENAME

COINBASE_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


def _write_dummy_csv(path: Path, rows: int = 3) -> Path:
    lines = ["time,open,high,low,close,volume,source"]
    for i in range(rows):
        lines.append(f"2025-01-01T00:{15 * i:02d}:00Z,100,101,99,100.5,10,COINBASE:BTC-USD")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _write_dummy_model(models_dir: Path, payload: bytes = b"model-v1") -> Path:
    models_dir.mkdir(parents=True, exist_ok=True)
    artifact = models_dir / LATEST_MODEL_FILENAME
    artifact.write_bytes(payload)
    return artifact


def _make_fake_regime_bundle() -> SimpleNamespace:
    return SimpleNamespace(
        metadata={
            "model_version": "B8.1",
            "n_clusters": 3,
            "oos_start_bar_index": 1,
        },
        cluster_profiles=[
            {"cluster_id": 0, "cluster_code": "A", "label": "Bullish · Normal Volatility"},
            {"cluster_id": 1, "cluster_code": "B", "label": "Bearish · High Volatility"},
            {"cluster_id": 2, "cluster_code": "C", "label": "Sideways · Low Volatility"},
        ],
    )


def _make_fake_feat_bundle(df: pd.DataFrame) -> SimpleNamespace:
    return SimpleNamespace(
        frame=df,
        valid_mask=np.ones(len(df), dtype=bool),
    )


# ---------------------------------------------------------------------------
# DiagnosticsStore concurrency tests
# ---------------------------------------------------------------------------


def test_diagnostics_store_single_flight_concurrent_cold_requests(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = _write_dummy_csv(tmp_path / "btc.csv")
    store = DiagnosticsStore()

    call_count = 0
    count_lock = Lock()
    start_barrier = Barrier(6, timeout=5.0)
    leader_entered = Event()
    release_leader = Event()

    def fake_run_full_diagnostics(df, *, exit_profile: str, dataset_path: str):
        nonlocal call_count
        with count_lock:
            call_count += 1
        leader_entered.set()
        assert release_leader.wait(timeout=5.0), "Leader was not released in time"
        return SimpleNamespace(profile=exit_profile, dataset=dataset_path, rows=len(df))

    monkeypatch.setattr(diag_svc, "run_full_diagnostics", fake_run_full_diagnostics)

    def worker():
        start_barrier.wait()
        return store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")

    cache_key = (str(csv_path.resolve()), "scaled_33_33_34")
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(worker) for _ in range(6)]
        assert leader_entered.wait(timeout=5.0)
        assert store._cache.wait_for_waiters(cache_key, expected=5, timeout=5.0)
        # All 5 followers are deterministically queued behind the single leader computation.
        release_leader.set()
        results = [f.result(timeout=5.0) for f in futures]

    assert call_count == 1
    assert all(r is results[0] for r in results)
    assert results[0].profile == "scaled_33_33_34"

    # Cached warm request must not recompute
    warm = store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")
    assert warm is results[0]
    assert call_count == 1


def test_diagnostics_store_failed_computation_does_not_poison_cache_and_retries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = _write_dummy_csv(tmp_path / "btc.csv")
    store = DiagnosticsStore()

    call_count = 0
    count_lock = Lock()
    should_fail = True
    start_barrier = Barrier(4, timeout=5.0)
    leader_entered = Event()
    release_leader = Event()

    def flaky_run_full_diagnostics(df, *, exit_profile: str, dataset_path: str):
        nonlocal call_count
        with count_lock:
            call_count += 1
            failing = should_fail
        if failing:
            leader_entered.set()
            assert release_leader.wait(timeout=5.0)
            raise RuntimeError("Simulated diagnostics failure")
        return SimpleNamespace(profile=exit_profile, attempt=call_count)

    monkeypatch.setattr(diag_svc, "run_full_diagnostics", flaky_run_full_diagnostics)

    def worker():
        start_barrier.wait()
        return store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")

    cache_key = (str(csv_path.resolve()), "scaled_33_33_34")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(worker) for _ in range(4)]
        assert leader_entered.wait(timeout=5.0)
        assert store._cache.wait_for_waiters(cache_key, expected=3, timeout=5.0)
        release_leader.set()
        for f in futures:
            with pytest.raises(RuntimeError, match="Simulated diagnostics failure"):
                f.result(timeout=5.0)

    assert call_count == 1

    # Subsequent retry must succeed and populate the cache cleanly
    should_fail = False
    recovered = store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")
    assert call_count == 2
    assert recovered.attempt == 2

    # Warm hit after recovery does not recompute
    again = store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")
    assert again is recovered
    assert call_count == 2


def test_diagnostics_store_independent_keys_compute_concurrently_without_blocking(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = _write_dummy_csv(tmp_path / "btc.csv")
    store = DiagnosticsStore()

    # Both independent exit profiles must enter compute simultaneously to pass this barrier.
    concurrent_compute_barrier = Barrier(2, timeout=5.0)

    def parallel_run_full_diagnostics(df, *, exit_profile: str, dataset_path: str):
        concurrent_compute_barrier.wait()
        return SimpleNamespace(profile=exit_profile)

    monkeypatch.setattr(diag_svc, "run_full_diagnostics", parallel_run_full_diagnostics)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(store.get_bundle, csv_path=csv_path, exit_profile="scaled_33_33_34")
        f2 = pool.submit(store.get_bundle, csv_path=csv_path, exit_profile="t1_full")
        r1 = f1.result(timeout=5.0)
        r2 = f2.result(timeout=5.0)

    assert r1.profile == "scaled_33_33_34"
    assert r2.profile == "t1_full"


def test_diagnostics_store_invalidates_when_csv_changes_or_cleared(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = _write_dummy_csv(tmp_path / "btc.csv", rows=3)
    store = DiagnosticsStore()

    calls = 0

    def fake_run(df, *, exit_profile: str, dataset_path: str):
        nonlocal calls
        calls += 1
        return SimpleNamespace(rows=len(df), call=calls)

    monkeypatch.setattr(diag_svc, "run_full_diagnostics", fake_run)

    r1 = store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")
    assert calls == 1 and r1.rows == 3

    # Rewrite CSV with more rows -> size changes -> must invalidate & recompute
    _write_dummy_csv(csv_path, rows=5)
    r2 = store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")
    assert calls == 2 and r2.rows == 5

    # Explicit clear() -> must recompute
    store.clear()
    r3 = store.get_bundle(csv_path=csv_path, exit_profile="scaled_33_33_34")
    assert calls == 3 and r3.call == 3


# ---------------------------------------------------------------------------
# RegimeServiceStore concurrency tests
# ---------------------------------------------------------------------------


def test_regime_store_single_flight_concurrent_cold_requests(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = _write_dummy_csv(tmp_path / "btc.csv")
    models_dir = tmp_path / "models"
    _write_dummy_model(models_dir)
    store = RegimeServiceStore()

    counts = {"load": 0, "classify": 0, "b7": 0}
    count_lock = Lock()
    start_barrier = Barrier(5, timeout=5.0)
    leader_entered = Event()
    release_leader = Event()

    def fake_load(*, models_dir: Path):
        with count_lock:
            counts["load"] += 1
        leader_entered.set()
        assert release_leader.wait(timeout=5.0)
        return _make_fake_regime_bundle()

    def fake_classify(df, bundle):
        with count_lock:
            counts["classify"] += 1
        return _make_fake_feat_bundle(df), np.zeros(len(df), dtype=int)

    def fake_b7(df):
        with count_lock:
            counts["b7"] += 1
        return ["Sideways"] * len(df), ["Low Volatility"] * len(df), np.ones(len(df), dtype=bool)

    monkeypatch.setattr(reg_svc, "load_regime_model", fake_load)
    monkeypatch.setattr(reg_svc, "classify_historical_regimes", fake_classify)
    monkeypatch.setattr(reg_svc, "classify_causal_market_regimes", fake_b7)

    def worker():
        start_barrier.wait()
        return store._get_loaded_state(csv_path=csv_path, models_dir=models_dir)

    state_key = (str(csv_path.resolve()), str(models_dir.resolve()))
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(worker) for _ in range(5)]
        assert leader_entered.wait(timeout=5.0)
        assert store._state_cache.wait_for_waiters(state_key, expected=4, timeout=5.0)
        release_leader.set()
        results = [f.result(timeout=5.0) for f in futures]

    assert counts == {"load": 1, "classify": 1, "b7": 1}
    assert all(r is results[0] for r in results)

    # Warm hit must not recompute
    warm = store._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
    assert warm is results[0]
    assert counts == {"load": 1, "classify": 1, "b7": 1}


def test_regime_store_failed_computation_does_not_poison_cache_and_retries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = _write_dummy_csv(tmp_path / "btc.csv")
    models_dir = tmp_path / "models"
    _write_dummy_model(models_dir)
    store = RegimeServiceStore()

    load_count = 0
    count_lock = Lock()
    should_fail = True
    start_barrier = Barrier(4, timeout=5.0)
    leader_entered = Event()
    release_leader = Event()

    def flaky_load(*, models_dir: Path):
        nonlocal load_count
        with count_lock:
            load_count += 1
            failing = should_fail
        if failing:
            leader_entered.set()
            assert release_leader.wait(timeout=5.0)
            raise RuntimeError("Simulated regime model load error")
        return _make_fake_regime_bundle()

    monkeypatch.setattr(reg_svc, "load_regime_model", flaky_load)
    monkeypatch.setattr(
        reg_svc,
        "classify_historical_regimes",
        lambda df, bundle: (_make_fake_feat_bundle(df), np.zeros(len(df), dtype=int)),
    )
    monkeypatch.setattr(
        reg_svc,
        "classify_causal_market_regimes",
        lambda df: (["Sideways"] * len(df), ["Low Volatility"] * len(df), np.ones(len(df), dtype=bool)),
    )

    def worker():
        start_barrier.wait()
        return store._get_loaded_state(csv_path=csv_path, models_dir=models_dir)

    state_key = (str(csv_path.resolve()), str(models_dir.resolve()))
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(worker) for _ in range(4)]
        assert leader_entered.wait(timeout=5.0)
        assert store._state_cache.wait_for_waiters(state_key, expected=3, timeout=5.0)
        release_leader.set()
        for f in futures:
            with pytest.raises(RuntimeError, match="Simulated regime model load error"):
                f.result(timeout=5.0)

    assert load_count == 1

    # Retry succeeds and caches cleanly
    should_fail = False
    state = store._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
    assert load_count == 2
    assert store._get_loaded_state(csv_path=csv_path, models_dir=models_dir) is state
    assert load_count == 2


def test_regime_store_independent_keys_and_strategy_performance_single_flight(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_a = _write_dummy_csv(tmp_path / "btc_a.csv", rows=3)
    csv_b = _write_dummy_csv(tmp_path / "btc_b.csv", rows=4)
    models_a = tmp_path / "models_a"
    models_b = tmp_path / "models_b"
    _write_dummy_model(models_a, b"model-a")
    _write_dummy_model(models_b, b"model-b")
    store = RegimeServiceStore()

    # Two independent (csv_path, models_dir) keys must execute concurrently.
    keys_barrier = Barrier(2, timeout=5.0)

    def parallel_load(*, models_dir: Path):
        keys_barrier.wait()
        return _make_fake_regime_bundle()

    monkeypatch.setattr(reg_svc, "load_regime_model", parallel_load)
    monkeypatch.setattr(
        reg_svc,
        "classify_historical_regimes",
        lambda df, bundle: (_make_fake_feat_bundle(df), np.zeros(len(df), dtype=int)),
    )
    monkeypatch.setattr(
        reg_svc,
        "classify_causal_market_regimes",
        lambda df: (["Sideways"] * len(df), ["Low Volatility"] * len(df), np.ones(len(df), dtype=bool)),
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(store._get_loaded_state, csv_path=csv_a, models_dir=models_a)
        fb = pool.submit(store._get_loaded_state, csv_path=csv_b, models_dir=models_b)
        sa = fa.result(timeout=5.0)
        sb = fb.result(timeout=5.0)

    assert len(sa.ml_labels_full) == 3
    assert len(sb.ml_labels_full) == 4

    # Also verify get_strategy_performance is single-flight for concurrent identical requests
    perf_count = 0
    perf_lock = Lock()
    perf_barrier = Barrier(4, timeout=5.0)
    perf_entered = Event()
    perf_release = Event()

    def fake_b5_perf(*args, exit_profile: str, **kwargs):
        nonlocal perf_count
        with perf_lock:
            perf_count += 1
        perf_entered.set()
        assert perf_release.wait(timeout=5.0)
        return {
            "exit_profile": exit_profile,
            "accounting_note": "test",
            "full_history_descriptive": {},
            "out_of_sample_test_window": {},
        }

    monkeypatch.setattr(reg_svc, "compute_b5_strategy_performance_by_regime", fake_b5_perf)

    def perf_worker():
        perf_barrier.wait()
        return store.get_strategy_performance(
            csv_path=csv_a,
            models_dir=models_a,
            exit_profile="scaled_33_33_34",
        )

    perf_key = (str(csv_a.resolve()), str(models_a.resolve()), "scaled_33_33_34")
    with ThreadPoolExecutor(max_workers=4) as pool:
        pfutures = [pool.submit(perf_worker) for _ in range(4)]
        assert perf_entered.wait(timeout=5.0)
        assert store._strategy_perf_cache.wait_for_waiters(perf_key, expected=3, timeout=5.0)
        perf_release.set()
        presults = [f.result(timeout=5.0) for f in pfutures]

    assert perf_count == 1
    assert all(r["exit_profile"] == "scaled_33_33_34" for r in presults)

    # Warm strategy performance call must not recompute
    store.get_strategy_performance(
        csv_path=csv_a,
        models_dir=models_a,
        exit_profile="scaled_33_33_34",
    )
    assert perf_count == 1


def test_regime_store_invalidates_on_model_file_change_and_clear(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = _write_dummy_csv(tmp_path / "btc.csv")
    models_dir = tmp_path / "models"
    _write_dummy_model(models_dir, b"v1")
    store = RegimeServiceStore()

    load_calls = 0

    def counting_load(*, models_dir: Path):
        nonlocal load_calls
        load_calls += 1
        return _make_fake_regime_bundle()

    monkeypatch.setattr(reg_svc, "load_regime_model", counting_load)
    monkeypatch.setattr(
        reg_svc,
        "classify_historical_regimes",
        lambda df, bundle: (_make_fake_feat_bundle(df), np.zeros(len(df), dtype=int)),
    )
    monkeypatch.setattr(
        reg_svc,
        "classify_causal_market_regimes",
        lambda df: (["Sideways"] * len(df), ["Low Volatility"] * len(df), np.ones(len(df), dtype=bool)),
    )

    store._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
    assert load_calls == 1

    # Model artifact overwritten with different size -> must invalidate & reload
    _write_dummy_model(models_dir, b"v2-updated-artifact")
    store._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
    assert load_calls == 2

    # Explicit clear() -> must reload
    store.clear()
    store._get_loaded_state(csv_path=csv_path, models_dir=models_dir)
    assert load_calls == 3


# ---------------------------------------------------------------------------
# Real local Coinbase BTC-USD 15m concurrent cold-start verification
# ---------------------------------------------------------------------------


def test_real_dataset_concurrent_cold_start_runs_exactly_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model_artifact = DEFAULT_MODELS_DIR / LATEST_MODEL_FILENAME
    if not COINBASE_CSV.exists() or not model_artifact.exists():
        pytest.skip("Local Coinbase CSV or persisted B8.1 model artifact not present")

    # 1. DiagnosticsStore: 6 simultaneous cold requests (matching /diagnostics page mount)
    diag_store = DiagnosticsStore()
    orig_diag_fn = diag_svc.run_full_diagnostics
    diag_calls = 0
    diag_lock = Lock()
    diag_barrier = Barrier(6, timeout=60.0)

    def spy_diag(*args, **kwargs):
        nonlocal diag_calls
        with diag_lock:
            diag_calls += 1
        return orig_diag_fn(*args, **kwargs)

    monkeypatch.setattr(diag_svc, "run_full_diagnostics", spy_diag)

    def diag_worker():
        diag_barrier.wait()
        return diag_store.get_bundle(csv_path=COINBASE_CSV, exit_profile="scaled_33_33_34")

    with ThreadPoolExecutor(max_workers=6) as pool:
        diag_results = [f.result(timeout=60.0) for f in [pool.submit(diag_worker) for _ in range(6)]]

    assert diag_calls == 1
    assert all(r is diag_results[0] for r in diag_results)
    assert diag_results[0].overview["accounts"]["combined"]["total_trades"] == 552

    # 2. RegimeServiceStore: 5 simultaneous cold requests (matching /market-regimes page mount)
    reg_store = RegimeServiceStore()
    orig_load = reg_svc.load_regime_model
    orig_classify = reg_svc.classify_historical_regimes
    reg_counts = {"load": 0, "classify": 0}
    reg_lock = Lock()
    reg_barrier = Barrier(5, timeout=60.0)

    def spy_load(*args, **kwargs):
        with reg_lock:
            reg_counts["load"] += 1
        return orig_load(*args, **kwargs)

    def spy_classify(*args, **kwargs):
        with reg_lock:
            reg_counts["classify"] += 1
        return orig_classify(*args, **kwargs)

    monkeypatch.setattr(reg_svc, "load_regime_model", spy_load)
    monkeypatch.setattr(reg_svc, "classify_historical_regimes", spy_classify)

    def reg_worker(idx: int):
        reg_barrier.wait()
        if idx == 0:
            return reg_store.get_overview(csv_path=COINBASE_CSV, models_dir=DEFAULT_MODELS_DIR)
        if idx == 1:
            return reg_store.get_history(csv_path=COINBASE_CSV, models_dir=DEFAULT_MODELS_DIR)
        if idx == 2:
            return reg_store.get_cluster_analysis(csv_path=COINBASE_CSV, models_dir=DEFAULT_MODELS_DIR)
        if idx == 3:
            return reg_store.get_model_metrics(csv_path=COINBASE_CSV, models_dir=DEFAULT_MODELS_DIR)
        return reg_store.get_strategy_performance(
            csv_path=COINBASE_CSV,
            models_dir=DEFAULT_MODELS_DIR,
            exit_profile="scaled_33_33_34",
        )

    with ThreadPoolExecutor(max_workers=5) as pool:
        reg_results = [f.result(timeout=60.0) for f in [pool.submit(reg_worker, i) for i in range(5)]]

    assert reg_counts == {"load": 1, "classify": 1}
    assert reg_results[0]["current_completed_candle"]["bar_index"] == 70044
