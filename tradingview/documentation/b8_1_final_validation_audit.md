# TradeMind AI — Module B8.1 Final Validation Audit (Read-Only)

**Audit Date:** 2026-12-06  
**Audit Scope:** Strictly read-only technical and statistical audit of completed Module B8.1 (`backend/ml/regime/`, `backend/app/`, `data/models/regime/v8_1/`, `tradingview/documentation/b8_1_correction_report.md`). Zero code, model artifacts, datasets, Pine Script files, or prior reports were modified or retrained.

---

## Executive Verdict: **PASS WITH WARNINGS**

| Audit Domain | Classification | Summary |
|---|---|---|
| **1A. K-Selection Independence (`select_optimal_k`)** | **FAIL** | `88%` of `select_optimal_k()`'s composite score weight comes directly from 30% OOS test-window metrics, creating model-selection leakage (validation/test set conflation). |
| **1B. Parameter Fitting & Interpretation Isolation** | **PASS** | `StandardScaler`, `KMeans.fit()`, and runtime `interpret_clusters()` use strictly 70% training data (`0.000e+00` max diff vs. `X_train`-only scaler). |
| **1C. Iterative Post-B8 Refinement Exposure** | **WARNING** | Removing `candle_wick_ratio` is mathematically sound, but feature smoothing and `vol_z >= 0.45` threshold tuning occurred after B8 inspected the 2024–2026 dataset; no untouched holdout remains. |
| **2. Anchor & Expanding-Fold Validation** | **PASS** *(minor WARNING on outer `k`)* | `[0..40%]` anchor and Folds 1–3 are strictly non-overlapping, leak-free in scaling/fitting/alignment, and evaluated on identical unseen test rows. Outer `k = 3` was selected using `[70%..100%]`. |
| **3. Feature & Model Artifact Integrity** | **PASS** | All 11 features are bit-exact causal; scaler/K-Means match feature order and training dataset identically; B8 and B8.1 artifacts are fully independent; API has zero silent fallback to B8. |
| **4. Results Integrity & Reproduction** | **PASS** | Every persisted metric (`k = 3` score, OOS silhouette, DB, fold ARIs, reproducibilities, persistence, shares, interpretations) reproduced identically to the last digit. |

### Bottom-Line Determination
1. **Can B8.1 be treated as a validated descriptive clustering model?**  
   **YES — strictly as a descriptive contemporaneous clustering model.** All 11 input features are strictly causal, `StandardScaler` and `KMeans` centroids are fit with zero OOS leakage, training-only counterfactual scoring independently confirms `k = 3` (`0.8674` vs. `k = 4` at `0.8441` and `k = 5` at `0.6098`), and strictly non-overlapping expanding refits confirm structural stability (`97.90%` anchor reproducibility, `0.9331` ARI, `15.77` bars mean OOS persistence).
2. **Which metrics CANNOT be described as independent OOS evidence?**  
   Because `select_optimal_k()` consumed the 30% test split (`2026-04-29T20:15:00Z` → `2026-12-04T05:45:00Z`) to select `k = 3`, **none of the following may be presented as independent out-of-sample evaluation metrics**:
   - `k = 3` OOS test silhouette (`0.2526`) — this is a **model-selection (validation) metric**.
   - `k = 3` OOS test Davies-Bouldin (`1.6450`).
   - `k = 3` OOS test cluster balance (`min_test_cluster_share_pct = 13.46%`).
   - `k = 3` OOS test self-transition (`94.03%`, worst cluster `88.48%`) and OOS test mean persistence (`16.74` bars).
   - OOS B5 strategy performance attribution conditioned on the B8.1-selected `k = 3` specification over the same 30% split.
   - *(Secondary caveat)* Expanding Fold 2 (late test bars) and Fold 3 (`[83.3%..100%]`) overlap the `[70%..100%]` period that influenced the outer hyperparameter choice `k = 3`, although their internal scalers, K-Means fits, and Hungarian alignments are strictly leak-free.

---

## 1. K-Selection Leakage Audit

### 1.1 Exact Code Trace of `select_optimal_k()` — **FAIL**

In `backend/ml/regime/model.py`:
- Lines 779–787 evaluate each `k` in `(3, 4, 5)` via `_evaluate_candidate_k(x_train_raw, x_test_raw, k=k_cand)`, computing metrics on both `x_train_raw` (`0..48891`) and `x_test_raw` (`48892..69845`).
- Line 789 invokes `select_optimal_k(multi_k_rows)` to pick `recommended_k` (and `selected_k` when `n_clusters=None`).
- Lines 246–290 compute the composite `selection_score` from six weighted components:

| Component | Weight | Source Metric(s) in `select_optimal_k()` | Data Split Used | Leakage? |
|---|---:|---|---|---|
| `silhouette_component` | **0.22** | `test_silhouette_score` | **30% OOS Test** | **YES** |
| `davies_bouldin_component` | **0.15** | `test_davies_bouldin_score` (fallback `davies_bouldin_score`) | **30% OOS Test** | **YES** |
| `balance_component` | **0.15** | `min_test_cluster_share_pct` | **30% OOS Test** | **YES** |
| `self_transition_component` | **0.18** | `test_self_transition_pct`, `min_test_self_transition_pct` | **30% OOS Test** | **YES** |
| `persistence_component` | **0.18** | `test_mean_persistence_bars`, `excessive_switching_clusters_test` | **30% OOS Test** | **YES** |
| `stability_component` | **0.12** | `seed_stability_ari`, `prefix_refit_centroid_shift` | 70% Train | No |
| **Total** | **1.00** | — | **88% OOS Test / 12% Train** | **FAIL** |

**Finding:** `88%` of the automated `k`-selection objective is computed directly on the 30% OOS test split. Conflating model selection with final test evaluation is a classic **validation-set / test-set leakage defect**.

**Mitigating Counterfactual Check (Read-Only):**  
Recomputing the exact same 6-criteria formula using **strictly training-window metrics only** (`train_silhouette_score`, `davies_bouldin_score`, `min_train_cluster_share_pct`, `train_self_transition_pct`, `min_train_self_transition_pct`, `train_mean_persistence_bars`, `seed_stability_ari`, `prefix_refit_centroid_shift`) yields:

| Candidate `k` | Persisted OOS-Based Score | Training-Only Counterfactual Score | Train Sil | Train DB | Min Train Share | Train Self-Trans (Worst) | Train Persistence |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`k = 3`** | **0.8696** | **0.8674** | **0.2395** | 1.6151 | **15.27%** | **93.65%** (89.50%) | **15.74 bars** |
| `k = 4` | 0.8373 | 0.8441 | 0.2220 | **1.5605** | 11.00% | 92.83% (87.18%) | 13.95 bars |
| `k = 5` | 0.5991 | 0.6098 | 0.1703 | 1.6258 | 4.63% | 88.79% (81.95%) | 8.92 bars |

Thus `k = 3` was **not** a spurious winner caused by OOS cherry-picking; it dominates on training-only metrics too. However, the *procedure* still leaked OOS metrics into selection, which permanently disqualifies the 30% split as an independent evaluation holdout.

### 1.2 Do Feature Selection, Scaling, Thresholds, or Cluster Interpretation Use OOS Data?

- **Scaling (`StandardScaler`):** **PASS (Zero OOS data).** `scaler.fit_transform(x_train_raw)` (`model.py` line 135) uses bars `0..48891` only. Independent verification confirmed `max(|scaler.mean_ - mean(X_train)|) = 0.000e+00` and `max(|scaler.scale_ - std(X_train)|) = 0.000e+00`, whereas comparing against the full valid dataset yields `max_mean_diff = 0.125584`.
- **K-Means Fitting:** **PASS (Zero OOS data).** `km.fit_predict(x_train)` (`model.py` line 139) uses scaled training bars only.
- **Runtime Cluster Interpretation (`interpret_clusters()`):** **PASS (Zero OOS data).** `model.py` lines 819–835 pass strictly training centroids (`chosen_km.cluster_centers_`), training counts (`train_counts`), and training persistence (`train_self_trans_pcts`, `train_mean_runs`) into `interpret_clusters()`. OOS test counts/shares (`test_bar_count`, `test_share_pct`) are appended only *after* labels and confidence tiers are finalized (lines 839–844).
- **Iterative Feature & Threshold Design (`features.py`, `interpretation.py`):** **WARNING.** While removing algebraically collinear `candle_wick_ratio` ($r = -0.9989$) is an objective mathematical fix, replacing `candle_body_ratio` with an 8-bar SMA and lowering the elevated-volatility threshold to `vol_z >= 0.45` (`interpretation.py` line 122) were human-in-the-loop revisions motivated by the B8 audit of the full 2024–2026 period (including B8 Cluster D's `80.55%` B7 High-Volatility overlap and `2.28`-bar OOS persistence). This is an additional reason the 2026-04-29 → 2026-12-04 window cannot be treated as untouched.

### 1.3 Status of `0.2526` OOS Silhouette & Holdout Requirement
- The reported `k = 3` OOS silhouette of **`0.2526`** is **a model-selection (validation) metric**, NOT an independent OOS evaluation.
- **Is a separate untouched final holdout required?** **YES**, before making any claim of independent out-of-sample generalization.

### 1.4 Recommended Leakage-Free Model-Selection Procedure (For Future B8.2 — Do Not Retrain Now)
1. **Strict 3-Way Chronological Partition:**
   - **Inner Training Window:** `[0% .. 50%]`
   - **Chronological Validation Window:** `[50% .. 70%]` *(or nested expanding internal validation folds strictly inside `[0% .. 70%]`, e.g., `[0..35%] → [35..52.5%]` and `[0..52.5%] → [52.5..70%]`)*
   - **Locked Final Holdout Test Window:** `[70% .. 100%]` *(never touched during feature engineering, `k` selection, or threshold tuning)*
2. Run `_evaluate_candidate_k()` and `select_optimal_k()` **strictly on Inner-Train + Chronological-Validation metrics** (or internal training-only + nested validation metrics). Zero rows from `[70% .. 100%]` may enter `select_optimal_k()`.
3. Freeze `feature_names`, `selected_k`, and `interpretation.py` thresholds.
4. Refit `StandardScaler` + `KMeans(selected_k)` **once** on `[0% .. 70%]` and evaluate **once** on the locked `[70% .. 100%]` holdout (or, given that 2024–2026 data has already been inspected across B8 and B8.1, lock the model and validate prospectively on newly collected post-`2026-12-04` Coinbase 15m candles).

---

## 2. Anchor & Expanding-Fold Validation Audit — **PASS** *(minor WARNING on outer `k`)*

Traced `backend/ml/regime/model.py` lines 330–501 (`_run_expanding_chronological_validation`) and reproduced all folds independently:

### 2.1 Verification Checklist

| Requirement | Code Location | Audit Result |
|---|---|---|
| Anchor trained strictly on earliest 40% (`[0..27938)`) | `model.py:363, 371–374` (`x_valid_raw[:anchor_end]`) | **PASS** — `2024-12-06T07:30:00Z` → `2025-09-23T07:45:00Z` (`27,938` bars; raw indices `199..28136`). |
| Folds 1, 2, 3 use strictly prior training data | `model.py:364–368, 396–410` | **PASS** — Fold 1 `[0..34923)`, Fold 2 `[0..46566)`, Fold 3 `[0..58202)`. Runtime assertions verify `anchor_end < tr_end < te_end` and strict UTC ordering. |
| Neither anchor nor fold models fit on test windows | `model.py:372, 405–410, 420–428` | **PASS** — `anchor_scaler`/`anchor_km` fit on `[:27938]`; each `f_scaler`/`f_km` fits on `[:tr_end]`; `[tr_end:te_end]` is `transform()` + `predict()` only. Production `[0..70%]` model is not even passed into the function. |
| ARI & reproducibility evaluated on identical unseen test rows | `model.py:406, 420–434` | **PASS** — `aligned_oos_preds`, `anchor_oos_preds`, and `prev_aligned_oos` are all predicted on the identical slice `x_te_raw = x_valid_raw[tr_end:te_end]`. |
| Hungarian centroid alignment uses zero test outcomes or future labels | `model.py:413–418` | **PASS** — Matches `f_km.cluster_centers_` (mapped via `f_scaler.inverse_transform` → `anchor_scaler.transform`) against `anchor_km.cluster_centers_`. Only training centroids are compared. |
| Warm-up bars & boundary timestamps handled consistently | `features.py:312–345`, `model.py:759–766` | **PASS** — `199` warm-up bars (`2024-12-04T05:45Z` → `2024-12-06T07:15Z`) excluded uniformly (`invalid_after_warmup = 0`). All 3 dataset gaps (`2025-10-25` 360m at bar `31238`; `2026-05-08` 135m & 90m at bars `49891–49892`) fall strictly inside window interiors, never on any split boundary (every train→test transition is an exact 15-minute step). |

### 2.2 Why Anchor Ends on `2025-09-23` While Fold 1 Training Ends on `2025-12-05` — Methodological Validity

- **Reason:** The anchor trains on the earliest `40%` (`27,938` valid bars: `2024-12-06T07:30:00Z` → `2025-09-23T07:45:00Z`), whereas Fold 1 trains on the earliest `50%` (`34,923` valid bars: `2024-12-06T07:30:00Z` → `2025-12-05T07:45:00Z`). The difference is `6,985` valid 15-minute bars (`73.0` calendar days, including the 6-hour exchange gap on `2025-10-25`).
- **Is this methodologically valid?** **YES — it is not only valid, it is methodologically necessary:**
  1. **Prevents trivial 100% identity on Fold 1:** If the anchor had trained on `[0..50%]` (the same window as Fold 1), then comparing Fold 1 against the anchor would compare a model against itself (`ARI = 1.0000`, `reproducibility = 100.0%`), artificially inflating the 3-fold stability average.
  2. **Guarantees strict chronological separation:** Ending the anchor `73.0` days before Fold 1's test window (`2025-12-05T08:00:00Z`) ensures every single fold tests whether cluster assignments remain structurally stable after adding new market history (`+10%`, `+26.7%`, `+43.3%` additional bars) on strictly unseen future bars.
  3. **Complements consecutive-refit stability:** The code also reports `prior_window_reproducibility_pct` (Fold 2 vs. Fold 1 `99.06%`, Fold 3 vs. Fold 2 `98.73%`), while the fixed `[0..40%]` anchor provides a stricter long-horizon drift test (`98.09%`, `97.77%`, `97.84%`, mean `97.90%`).
- **Minor Caveat (WARNING):** Although every fold's parameters and alignment are 100% leak-free, the outer cluster count `k = 3` supplied to `_run_expanding_chronological_validation()` was selected via `select_optimal_k()` using `[70%..100%]`, which overlaps late Fold 2 and all of Fold 3.

---

## 3. Feature & Model Artifact Integrity Audit — **PASS**

### 3.1 Feature Causality (All 11 Features) — **PASS**
Static review of `backend/ml/regime/features.py` (lines 114–310) confirms every feature at bar `t` depends exclusively on `0..t`:
- Pine-aligned recursive indicators (`ema_9/21/50/200`, `rsi_14`, `macd_hist`, `atr_14`, `adx_14` via `rma_series`) are strictly forward-recursive.
- Trailing rolling windows (`realized_vol_20_pct`, `rolling_return_16_pct`, `candle_body_ratio_sma_8`, `volume_change_20_log`) use strictly causal backward lookups (`center=False`, no `.shift(-k)`).
- **Empirical Perturbation Proof on `COINBASE_BTCUSD_15m.csv`:** Multiplying OHLC by `3.5×` and volume by `10×` for all bars strictly after bar `35,000` produced **bit-for-bit identical** feature matrices for all bars `0..35,000` (`atol = 0.0`, `equal_nan=True` → `True`).

### 3.2 Scaler, K-Means, and Feature Order Alignment — **PASS**
- `b81.feature_names == MODEL_FEATURE_NAMES == latest_regime_model_v8_1_meta.json["metadata"]["feature_names"]` (`11` features in identical order).
- `scaler.n_features_in_ == 11`; `kmeans.cluster_centers_.shape == (3, 11)`.
- Recomputing `StandardScaler().fit(X_train)` on `COINBASE_BTCUSD_15m.csv` (`valid_indices[:48892]`) matched persisted `b81.scaler.mean_` and `b81.scaler.scale_` to **`0.000e+00`** maximum absolute difference.

### 3.3 B8 vs. B8.1 Artifact Independence & API Routing — **PASS**

| Artifact | Path | Size (bytes) | SHA-256 (prefix) | Spec |
|---|---|---:|---|---|
| Legacy B8 Latest | `data/models/regime/latest_regime_model.joblib` | 208,113 | `ce83a34f3bc9dfcc` | `k = 4`, 12 features, `2026-12-06T06:37:33Z` |
| Legacy B8 Versioned | `data/models/regime/smarttrend_regime_kmeans_k4.joblib` | 208,113 | `ce83a34f3bc9dfcc` | Byte-identical to legacy latest |
| Legacy B8 Meta | `data/models/regime/latest_regime_model_meta.json` | 20,648 | `aa8fbbb0be287bd9` | Untouched |
| **B8.1 Latest** | `data/models/regime/v8_1/latest_regime_model_v8_1.joblib` | 209,760 | `9a81150593cbb10b` | `k = 3`, 11 features, `2026-12-06T06:58:16Z` |
| **B8.1 Versioned** | `data/models/regime/v8_1/smarttrend_regime_v8_1_kmeans_k3.joblib` | 209,760 | `9a81150593cbb10b` | Byte-identical to B8.1 latest |
| **B8.1 Meta** | `data/models/regime/v8_1/latest_regime_model_v8_1_meta.json` | 22,955 | `70e3c5546b00059c` | `model_version = "B8.1"` |

- **No Silent Fallback to B8:** `persistence.py` sets `DEFAULT_MODELS_DIR = LEGACY_B8_MODELS_DIR / "v8_1"` and `LATEST_MODEL_FILENAME = "latest_regime_model_v8_1.joblib"`. `routes/regimes.py` (`get_regime_models_dir()`) and `regime_service.py` (`_get_loaded_state()`) load strictly from `models_dir / LATEST_MODEL_FILENAME` and raise `RegimeModelNotFoundError` (HTTP `404`) if missing — verified behaviorally with a nonexistent directory (`FileNotFoundError` raised; zero fallback to `LEGACY_B8_MODELS_DIR`).
- **Live API Read-Only Check:** `GET http://127.0.0.1:8000/api/regimes/overview` and `/api/regimes/model-metrics` confirmed serving `model_version=B8.1`, `feature_set_version=b8_1_causal_v2`, `n_clusters=3`, `trained_at_utc=2026-12-06T06:58:16Z`.

---

## 4. Results Integrity & Independent Reproduction — **PASS**

Every figure reported in `b8_1_correction_report.md` and `latest_regime_model_v8_1_meta.json` was independently reproduced from `data/models/regime/v8_1/latest_regime_model_v8_1.joblib` + `data/raw/COINBASE_BTCUSD_15m.csv` with **zero discrepancy**:

| Metric | Persisted / Reported | Independently Reproduced | Match |
|---|---:|---:|:---:|
| Selected `k` (composite score) | `k = 3` (`0.8696`) | `k = 3` (`0.8696`) | Exact |
| Train Silhouette / OOS Silhouette *(selection metric)* | `0.2395` / `0.2526` | `0.2395` / `0.2526` | Exact |
| Train DB / OOS DB *(selection metric)* | `1.6151` / `1.6450` | `1.6151` / `1.6450` | Exact |
| Train Mean Persistence / Self-Transition | `15.74` bars / `93.65%` | `15.74` bars / `93.65%` | Exact |
| OOS Mean Persistence / Self-Transition *(selection metric)* | `16.74` bars / `94.03%` | `16.74` bars / `94.03%` | Exact |
| Fold 1 OOS Sil / Anchor ARI / Anchor Repro / Shift | `0.2327` / `0.9405` / `98.09%` / `0.1523` | `0.2327` / `0.9405` / `98.09%` / `0.1523` | Exact |
| Fold 2 OOS Sil / Anchor ARI / Anchor Repro / Prior Repro | `0.2347` / `0.9293` / `97.77%` / `99.06%` | `0.2347` / `0.9293` / `97.77%` / `99.06%` | Exact |
| Fold 3 OOS Sil / Anchor ARI / Anchor Repro / Prior Repro | `0.2614` / `0.9296` / `97.84%` / `98.73%` | `0.2614` / `0.9296` / `97.84%` / `98.73%` | Exact |
| Cluster A (`Bullish Trending · Elevated Volatility`) Train / OOS | `9,523` (`19.48%`) / `3,254` (`15.53%`) | `9,523` (`19.48%`) / `3,254` (`15.53%`) | Exact |
| Cluster B (`Bearish Trending · High Volatility`) Train / OOS | `7,467` (`15.27%`) / `2,820` (`13.46%`) | `7,467` (`15.27%`) / `2,820` (`13.46%`) | Exact |
| Cluster C (`Sideways / Low Volatility`) Train / OOS | `31,902` (`65.25%`) / `14,880` (`71.01%`) | `31,902` (`65.25%`) / `14,880` (`71.01%`) | Exact |
| Cluster Interpretations (Labels, Trend/Vol, Confidence) | Exact match on all 3 clusters | Exact match (`interp_exact_match = True`) | Exact |

---

## 5. Summary of Required Action for Future Release (Non-Blocking for Descriptive Use)

Before claiming any **independent out-of-sample evaluation** of the regime detector (e.g., in a future B8.2 update):
1. Refactor `select_optimal_k()` so `0%` of its inputs come from the final holdout test window (use strictly `[0..50%]` inner-train + `[50..70%]` chronological validation, or nested expanding folds inside `[0..70%]`).
2. Evaluate the frozen model once on an untouched final holdout (or prospective post-`2026-12-04` Coinbase BTC-USD 15m data).
3. Relabel any 30%-split metrics produced under the current B8.1 code as **Validation / Model-Selection Metrics** rather than independent OOS test evidence.
