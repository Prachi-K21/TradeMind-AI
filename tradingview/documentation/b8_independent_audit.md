# TradeMind AI — Module B8 Independent ML Validation Audit

**Date:** 2026-12-06  
**Audit Mode:** Strictly Read-Only (zero modifications to production code, Pine Script, B5 results, or persisted B8 model artifacts)  
**Audited Scope:** `backend/ml/regime/`, `backend/app/routes/regimes.py`, `backend/app/services/regime_service.py`, `backend/app/schemas/regimes.py`, `frontend/src/pages/MarketRegimePage.jsx`, and `data/models/regime/latest_regime_model.joblib` (`latest_regime_model_meta.json`)  
**Overall Audit Verdict:** **`PASS WITH WARNINGS`** *(No data leakage or code-integrity `FAIL` in production inference/attribution; material statistical/modeling `WARNING`s identified in `k = 4` selection, collinear single-bar candle ratios, Cluster D volatility labeling, and Fold 1–2 validation reference overlap)*

---

## Executive Audit Scorecard

| Area | Audit Finding | Classification |
| :--- | :--- | :---: |
| **1. Model Selection (`k = 4` vs. `k = 3, 5`)** | `k = 4` was selected by hardcoded default, not statistical superiority; `k = 3` outperforms `k = 4` on silhouette, stability, balance, and 7.35× persistence under the current feature set. | **WARNING** |
| **2. Feature Collinearity (`body_ratio` + `wick_ratio`)** | `corr = -0.998858` (`body + wick = 1.0` on non-flat candles); unsmoothed single-bar ratios receive 2× Euclidean weight and fracture the Sideways regime into two noise clusters (B & C) at `k = 4`. | **WARNING** |
| **2. Cluster Interpretation (Cluster D)** | Cluster D is labeled `"Bullish Trending"` despite `vol_z = +0.729` (`ATR% = 0.446%`) and `80.55%` overlap with B7 High Volatility because of an arbitrary `vol_z >= 0.85` threshold. | **WARNING** |
| **3. Production Leakage & Scaler Boundaries** | All 12 features are strictly causal; `199`-bar warm-up excluded; `StandardScaler` and production `KMeans` are fit strictly on the 70% chronological training prefix (`48,892` bars). | **PASS** |
| **3. Chronological Validation & `99.09%` Match** | Each fold fits causally on its own prefix, **but** comparing Folds 1 & 2 against the 70%-trained `ref_kmeans` overlaps the reference training window, and `99.09%` reflects centroid reproducibility (mostly on the trivial body/wick hyperplane), not predictive accuracy. | **WARNING** |
| **4. B5 Strategy Attribution** | Uses unmodified `run_backtest()` B5 trades, strictly matches `signal_bar_index` completed-candle regimes, reports BUY/SELL separately, and separates Full-History from OOS Test Window. *(Minor note: OOS dollar P&L inherits running B5 equity rather than fresh `$10k`.)* | **PASS** |
| **5. Dashboard & API Integrity** | Displays actual persisted artifact, never retrains on `GET`, separates current bar from history, discloses training/OOS dates, and explicitly states descriptive non-predictive nature. *(Minor UI wording/hardcoding notes.)* | **PASS** |

---

## 1. Model Selection Audit (`k = 4` vs. `k = 3` and `k = 5`)

**Classification: `WARNING` — `k = 4` is NOT statistically or practically justified under the current 12-feature set; `k = 3` should be preferred unless single-bar candle ratios are fixed.**

### Why `k = 4` Was Selected in Production
Inspection of the source code confirms `k = 4` was **not** chosen by an automated multi-criteria selector:
- [train_cli.py:L25](file:///d:/trademind-ai/backend/ml/regime/train_cli.py#L25) hardcodes `default=4` for `--n-clusters`.
- [schemas/regimes.py:L14](file:///d:/trademind-ai/backend/app/schemas/regimes.py#L14) hardcodes `n_clusters: int = Field(default=4, ...)`.
- [model.py:L472-L479](file:///d:/trademind-ai/backend/ml/regime/model.py#L472-L479) emits a **static boilerplate `k_selection_rationale` string** stating that `k = 4` *"separates directional trend states from compressed sideways and volatility spikes without fragmenting into unstable micro-clusters"* — a claim directly contradicted by the observed `2.28`-bar OOS persistence at `k = 4`.

### Empirical Comparison (`k = 3` vs. `k = 4` vs. `k = 5`, `COINBASE:BTC-USD` 15m)

| Metric | `k = 3` | `k = 4` (Persisted) | `k = 5` | Winner |
| :--- | ---: | ---: | ---: | :---: |
| Train Silhouette Score | **`0.2198`** | `0.1671` | `0.1727` | **`k = 3`** |
| OOS Test Silhouette Score | **`0.2307`** | `0.1790` | `0.1854` | **`k = 3`** |
| Calinski-Harabasz Score | **`9,948.81`** | `9,873.73` | `8,853.76` | **`k = 3`** |
| Davies-Bouldin Score (lower = better) | `1.7322` | `1.5781` | **`1.5594`** | `k = 5` / `k = 4`* |
| Seed Stability ARI (3 random seeds) | **`0.9987`** | `0.9982` | `0.9944` | **`k = 3`** |
| Prefix Refit Centroid Shift (lower = better) | **`0.0939`** | `0.1010` | `0.1343` | **`k = 3`** |
| Minimum OOS Cluster Share | **`13.51%`** | `10.38%` | `5.55%` | **`k = 3`** |
| OOS Mean Persistence (consecutive bars) | **`16.76 bars`** | `2.28 bars` | `2.31 bars` | **`k = 3` (7.35×)** |
| OOS Transition / Switch Rate | **`5.96%`** | `43.91%` | `43.36%` | **`k = 3`** |

*\*Note on Davies-Bouldin: `k = 4` and `k = 5` achieve slightly lower Davies-Bouldin only because slicing along the redundant `candle_body_ratio` / `candle_wick_ratio` axis creates two tightly packed half-spaces along a 1D line (`body_ratio` ~0.24 vs ~0.70), which does not represent a persistent market regime.*

### Read-Only In-Memory Verification of `k = 3`
Running `train_regime_model(..., n_clusters=3)` in memory (without overwriting any persisted file) yields three clean, economically distinct, persistent regimes with virtually identical candle shape ratios (`~0.47` body / `~0.53` wick across all 3 clusters):
- **Cluster 0 (`Bullish Trending`):** `19.49%` train / `15.56%` OOS (`trend_z = +0.976`, `vol_z = +0.544`, `ATR% = 0.415%`, `RSI = 63.88`, `ADX = 32.51`).
- **Cluster 1 (`Sideways / Low Momentum`):** `65.24%` train / `70.93%` OOS (`trend_z = +0.001`, `vol_z = -0.413`, `ATR% = 0.253%`, `RSI = 49.30`, `ADX = 20.97`).
- **Cluster 2 (`High Volatility — Bearish`):** `15.27%` train / `13.51%` OOS (`trend_z = -1.247`, `vol_z = +1.067`, `ATR% = 0.517%`, `RSI = 36.14`, `ADX = 36.18`).
- **3-Fold Chronological Validation (`k = 3`):** Mean OOS Silhouette `0.2218`, Mean Centroid Shift `0.0897`, Mean ARI `0.9724`, Mean Aligned Match `99.15%`, OOS Persistence **`16.76` bars** (`5.96%` switch rate).

**Conclusion:** Under the current 12 features, **`k = 3` is strictly superior both statistically and practically**. `k = 4` only makes sense if `candle_wick_ratio` is dropped and candle shape noise is smoothed or removed so the 4th cluster can capture a genuine regime (e.g., quiet bullish drift vs. volatility spike).

---

## 2. Cluster Interpretation & Feature Distribution Audit

**Classification: `WARNING` — Two substantive interpretation/feature defects confirmed in the persisted `k = 4` model.**

### Exact Feature Means Across All Valid Bars (`69,846` Bars, Persisted `k = 4` Model)

| Feature | Cluster A (`0`): High Vol — Bearish | Cluster B (`1`): Sideways (B) | Cluster C (`2`): Sideways (C) | Cluster D (`3`): Bullish Trending |
| :--- | ---: | ---: | ---: | ---: |
| `ema_9_21_gap_pct` | `-0.4382%` (`-1.63σ`) | `-0.0051%` (`+0.00σ`) | `-0.0058%` (`-0.00σ`) | `+0.3791%` (`+1.44σ`) |
| `ema_21_50_gap_pct` | `-0.6312%` (`-1.51σ`) | `+0.0051%` (`+0.05σ`) | `+0.0015%` (`+0.04σ`) | `+0.4396%` (`+1.09σ`) |
| `ema_50_200_gap_pct` | `-1.1422%` (`-0.98σ`) | `+0.0426%` (`+0.12σ`) | `+0.0217%` (`+0.09σ`) | `+0.3507%` (`+0.33σ`) |
| `rsi_14` | `35.04` (`-1.31σ`) | `49.77` (`-0.03σ`) | `49.62` (`-0.04σ`) | `65.41` (`+1.33σ`) |
| `macd_hist_pct` | `-0.0578%` (`-0.69σ`) | `-0.0032%` (`-0.05σ`) | `-0.0035%` (`-0.05σ`) | `+0.0705%` (`+0.84σ`) |
| `atr_14_pct` | `0.5293%` (`+1.27σ`) | `0.2557%` (`-0.34σ`) | `0.2541%` (`-0.35σ`) | `0.4350%` (`+0.69σ`) |
| `realized_vol_20_pct` | `0.3625%` (`+1.18σ`) | `0.1593%` (`-0.36σ`) | `0.1633%` (`-0.33σ`) | `0.3096%` (`+0.77σ`) |
| `rolling_return_16_pct` | `-1.4029%` (`-1.43σ`) | `-0.0250%` (`-0.02σ`) | `-0.0309%` (`-0.03σ`) | `+1.3401%` (`+1.37σ`) |
| **`candle_body_ratio`** | `0.4619` (`-0.04σ`) | **`0.2401` (`-0.88σ`)** | **`0.7022` (`+0.88σ`)** | `0.4724` (`+0.02σ`) |
| **`candle_wick_ratio`** | `0.5381` (`+0.04σ`) | **`0.7594` (`+0.88σ`)** | **`0.2978` (`-0.88σ`)** | `0.5276` (`-0.02σ`) |
| `volume_change_20_log` | `-0.0437` (`+0.18σ`) | `-0.2416` (`-0.12σ`) | `-0.1755` (`-0.01σ`) | `-0.0560` (`+0.18σ`) |
| `adx_14` | `37.54` (`+1.08σ`) | `22.23` (`-0.33σ`) | `22.24` (`-0.33σ`) | `34.59` (`+0.78σ`) |

### Finding 2A — Clusters B and C Are Alternating Single-Candle Shape Noise, NOT Distinct Regimes (`WARNING`)
- Across all 69,846 valid bars, `corr(candle_body_ratio, candle_wick_ratio) = -0.998858`, because `candle_body_ratio + candle_wick_ratio == 1.0` on every candle with `high > low` ([features.py:L207-L220](file:///d:/trademind-ai/backend/ml/regime/features.py#L207-L220)).
- Including **both** perfectly anti-correlated features in standardized Euclidean K-Means gives single-bar candle shape **double variance weight** (`2/12 = 16.7%` of total squared distance).
- Every trend, momentum, volatility, and ADX mean of **Cluster B** and **Cluster C** is virtually identical (`RSI 49.77 vs 49.62`, `ATR% 0.2557% vs 0.2541%`, `ADX 22.23 vs 22.24`). The **only** axis separating them is `candle_body_ratio` (`0.240` vs `0.702`) / `candle_wick_ratio` (`0.759` vs `0.298`).
- In the OOS transition matrix, `P(B → B) = 49.26%`, `P(B → C) = 46.91%`, `P(C → B) = 49.02%`, `P(C → C) = 47.07%` (mean runs `1.97` and `1.89` bars) — proving Clusters B and C are literally a coin-flip partition of single-candle wickiness inside one Sideways market state.
- **Additional nuance:** Both Cluster B and Cluster C received `"High"` confidence (`0.821` and `0.820`) in [interpretation.py:L146-L152](file:///d:/trademind-ai/backend/ml/regime/interpretation.py#L146-L152) because `nearest_centroid_distance = 2.492` was inflated by the collinear `(-0.88, +0.88)` vs `(+0.88, -0.88)` candle-shape gap (`sqrt(1.76² + 1.76²) = 2.49`)! That confidence metric does not penalize near-1.0 transition flicker (`self_transition_pct < 50%`).

### Finding 2B — Why Cluster D Is Labeled `"Bullish Trending"` Despite `80.55%` B7 High-Volatility Overlap (`WARNING`)
- In [interpretation.py:L113-L128](file:///d:/trademind-ai/backend/ml/regime/interpretation.py#L113-L128), `"High Volatility — Bullish"` requires `vol_z >= 0.85`.
- Cluster D has **`vol_z = +0.729`** (`atr_14_pct = +0.693σ` / `0.446%`, `realized_vol_20_pct = +0.766σ` / `0.313%`) — sitting **68% above** sideways `ATR%` (`0.264%`) and exceeding the trailing 30-day median `ATR%` on **`80.55%`** of its bars, yet missing the hardcoded `0.85` threshold by `0.12σ`.
- Execution therefore fell into `elif trend_z >= 0.40` ([interpretation.py:L124](file:///d:/trademind-ai/backend/ml/regime/interpretation.py#L124)) and assigned `"Bullish Trending"`, omitting its elevated volatility.
- Moreover, Cluster D's macro `ema_50_200_gap_pct` is modest (`+0.325σ` / `+0.305%`) compared to its short-term `ema_9_21_gap_pct` (`+1.436σ`) and 4-hour return (`+1.372σ`), and `73.47%` of Cluster D bars occur while B7 classifies the 7-day 4H path as `Sideways / Choppy`. Thus Cluster D empirically represents **short-horizon high-volatility bullish expansion / relief bursts**, not purely sustained macro bull trends.

---

## 3. Leakage & Chronological Validation Audit

### Production Pipeline Leakage Check — **`PASS`**
- **Causal Features ([features.py:L140-L246](file:///d:/trademind-ai/backend/ml/regime/features.py#L140-L246)):** Verified line-by-line that `ema_series`, `rsi_series`, `macd_series`, `atr_series`, `adx_series`, `rolling(window=20)` realized volatility & volume SMA, `closes[16:] / closes[:-16]`, and current-candle body/wick ratios read strictly bars `<= i`. Warm-up (`199` bars for `EMA(200)`) is excluded cleanly via `valid_mask`.
- **Scaler & Production K-Means Boundaries ([model.py:L113-L119](file:///d:/trademind-ai/backend/ml/regime/model.py#L113-L119), [L409-L444](file:///d:/trademind-ai/backend/ml/regime/model.py#L409-L444)):**
  - Chronological split: `split_pos = 48,892` (`train_start = 2024-12-06T07:30:00Z` → `train_end = 2026-04-29T20:00:00Z`; `test_start = 2026-04-29T20:15:00Z` → `test_end = 2026-12-04T05:45:00Z`).
  - `scaler.fit_transform(x_train_raw)` runs exclusively on `[:split_pos]`; `x_test_raw` is ONLY passed to `scaler.transform()` and `km.predict()`. Verified zero OOS data enters either the scaler or the persisted K-Means centroids.
- **Individual Expanding Folds ([model.py:L218-L234](file:///d:/trademind-ai/backend/ml/regime/model.py#L218-L234)):** Each fold constructs a fresh `f_scaler = StandardScaler()` fit strictly on `x_valid_raw[:tr_end]` and a fresh `f_km = KMeans(...)` fit strictly on `x_tr_s`, then predicts on unseen `x_valid_raw[tr_end:te_end]`. Zero future data enters any fold's own fit/predict.

### Validation Design Critique & Meaning of `99.09%` Aligned Exact Match — **`WARNING`**
Inspection of `_run_expanding_chronological_validation()` ([model.py:L191-L273](file:///d:/trademind-ai/backend/ml/regime/model.py#L191-L273)) uncovered two important methodological limitations:

1. **What `99.09%` Aligned Exact Match Actually Measures:**
   - It does **not** measure classification accuracy against any ground-truth market state (unsupervised clustering has no ground truth).
   - It measures **partition reproducibility**: the fraction of bars in each fold's OOS test window where the fold's refit K-Means model (after Hungarian centroid matching) assigns the same cluster ID as `ref_full_labels[tr_end:te_end]` (the 70%-trained reference model).
2. **Subtle Reference-Window Overlap on Folds 1 & 2 ([model.py:L209-L239](file:///d:/trademind-ai/backend/ml/regime/model.py#L209-L239)):**
   - `ref_kmeans` was trained on the first **70%** (`48,892` bars, ending `2026-04-29T20:00:00Z`).
   - **Fold 1** tests on `[50%..66.7%]` (`2025-12-05` → `2026-04-05`), which lies **100% inside** `ref_kmeans`'s training window.
   - **Fold 2** tests on `[66.7%..83.3%]` (`2026-04-05` → `2026-08-04`), whose first ~20% (`2026-04-05` → `2026-04-29`) lies inside `ref_kmeans`'s training window, and whose own training set (`46,566` bars) shares **95.2%** of its rows with `ref_kmeans`'s training set (`48,892` bars).
   - **Fold 3** (`2026-08-04` → `2026-12-04`) is 100% outside `ref_kmeans`'s training window, though its training set (`58,202` bars) still contains 100% of `ref_kmeans`'s training set (`48,892` bars) plus `9,310` newer bars.
   - **Why `99.09%` can mislead readers:** Because `k = 4` splits `~78%` of all bars along a sharp, static 1D hyperplane (`candle_body_ratio ≈ 0.47`, Cluster B vs. Cluster C), almost any two large-sample K-Means fits on this dataset will agree `>98%` of the time on whether a candle has a large or small body — giving a flattering `99.09%` score even though the clusters themselves flicker every `1.9` bars!
   - **Hungarian Centroid Alignment itself (`PASS`):** Verified in [interpretation.py:L24-L60](file:///d:/trademind-ai/backend/ml/regime/interpretation.py#L24-L60); Folds 1, 2, and 3 all experienced real K-Means label permutations (`0→3,1→0,2→1,3→2`, `0→3,1→2,2→0,3→1`, `0→2,1→1,2→0,3→3`) and were cleanly aligned into a consistent reference frame (`mean_centroid_shift = 0.0880`).

---

## 4. B5 Attribution Audit

**Classification: `PASS` (with one minor accounting-interpretation caveat)**

Verified in [model.py:L341-L390](file:///d:/trademind-ai/backend/ml/regime/model.py#L341-L390) and [regime_service.py:L231-L253](file:///d:/trademind-ai/backend/app/services/regime_service.py#L231-L253):
- **Unmodified B5 Engine (`PASS`):** Invokes `run_backtest(df, signal_config=SmartTrendConfig(), execution_config=ExecutionConfig(exit_profile=exit_profile))` verbatim; full-history attribution sums identically to B5's `235` BUY (`-$3,847.23`), `317` SELL (`-$4,665.02`), and `552` Combined (`-$6,717.51`) trades.
- **Completed-Candle Causal Matching (`PASS`):** Each trade is mapped strictly via `int(ml_labels_full[t.signal_bar_index])` — the closed signal bar's regime before next-bar open entry. Zero future regime bars are consulted.
- **Independent BUY & SELL Separation (`PASS`):** Uses `report.buy_only_trades` and `report.sell_only_trades` separately (preserving B5's independent `$10,000` streams).
- **Full-History vs. OOS Separation (`PASS`):** Returns two explicitly titled sections: `full_history_descriptive` (`min_bar = 0`) and `out_of_sample_test_window` (`min_bar = oos_start_bar_index = 49,091`), never mixing them.
- **Minor Caveat (`NOTE`):** Because `out_of_sample_test_window` slices `report.buy_only_trades` / `report.sell_only_trades` directly, OOS dollar P&Ls reflect position sizes scaled from running B5 equity as of `2026-04-29` (already depleted below `$10,000` by prior training-period losses) rather than a reset `$10,000` OOS-only account. Scale-invariant metrics (`win_rate_pct`, `profit_factor`, `average_r_multiple`) are unaffected, and `accounting_note` correctly labels them attribution slices rather than standalone accounts. Also, `dataset_path="COINBASE_BTCUSD_15m.csv"` is hardcoded as a cosmetic string at [model.py:L358](file:///d:/trademind-ai/backend/ml/regime/model.py#L358).

---

## 5. Dashboard & API Audit

**Classification: `PASS` (with two minor UI accuracy warnings)**

Verified across [routes/regimes.py](file:///d:/trademind-ai/backend/app/routes/regimes.py), [services/regime_service.py](file:///d:/trademind-ai/backend/app/services/regime_service.py), and [MarketRegimePage.jsx](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx):
- **Persisted Artifact Only (`PASS`):** All 5 `GET /api/regimes/*` endpoints call `_get_loaded_state()`, which strictly loads `latest_regime_model.joblib` and returns HTTP `404` if missing — never retraining on dashboard load and never fabricating values.
- **Current vs. Historical Distinction (`PASS`):** Section 1 renders `current_completed_candle` with exact UTC close timestamp and close price ([MarketRegimePage.jsx:L259-L274](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L259-L274)), distinct from Section 3's historical timeline.
- **Training Dates & OOS Boundaries (`PASS`):** Section 9 explicitly prints `Train: 2024-12-06 → 2026-04-29` and `OOS: 2026-04-29 → 2026-12-04` ([MarketRegimePage.jsx:L632-L639](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L632-L639)), and Section 7 defaults to `Out-of-Sample Test Only`.
- **Descriptive, Non-Predictive Framing (`PASS`):** Clearly states `"Unsupervised Descriptive Research · Not Predictive"` ([L184](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L184)), `"Not Supervised Feature Importance"` ([L406](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L406)), and never suggests BUY/SELL trading actions from regimes.
- **Minor UI Warnings (`WARNING`):**
  1. **Hardcoded `(70%)` / `(30%)` Split Labels ([MarketRegimePage.jsx:L291](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L291), [L369-L370](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L369-L370)):** Static strings `(70%)` and `(30%)` will display stale percentages if a user retrains via `POST /api/regimes/train` with a custom `train_ratio` (e.g., `0.80`).
  2. **Overly Optimistic Framing of `99.09%` Match Card ([MarketRegimePage.jsx:L296-L303](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L296-L303)):** Displays `"3-Fold Aligned Match: 99.09%"` with green `positive` badge without explaining that it measures centroid partition reproducibility (not predictive accuracy) and without surfacing the `2.28`-bar OOS persistence warning at top level.

---

## 6. Recommended Corrections (Not Implemented — For Future Iteration)

1. **Remove Collinearity & Smooth Microstructure Ratios ([features.py:L25-L38](file:///d:/trademind-ai/backend/ml/regime/features.py#L25-L38), [L207-L220](file:///d:/trademind-ai/backend/ml/regime/features.py#L207-L220)):**
   - Drop `candle_wick_ratio` from `MODEL_FEATURE_NAMES` (since `wick_ratio = 1 - body_ratio`, `r = -0.9989`), keeping it only as an auxiliary inspection column if desired.
   - Replace single-bar `candle_body_ratio` with a causal rolling mean (e.g., 8-bar / 2-hour SMA of `body_ratio`) or an orthogonal wick-asymmetry feature `(upper_wick - lower_wick) / range` smoothed causally so K-Means partitions persistent market states instead of single-bar candle noise.
2. **Switch Default to `k = 3` (Until Features Are Updated) & Make `k_selection_rationale` Data-Driven ([train_cli.py:L25](file:///d:/trademind-ai/backend/ml/regime/train_cli.py#L25), [model.py:L472-L479](file:///d:/trademind-ai/backend/ml/regime/model.py#L472-L479)):**
   - Default to `k = 3` on the current feature set (`16.76` bars OOS persistence, `0.2307` OOS silhouette, zero duplicate sideways clusters).
   - Generate `k_selection_rationale` dynamically from observed persistence and cluster distinctiveness, explicitly flagging a warning whenever `test_mean_persistence_bars < 4.0` or two clusters share identical base labels.
3. **Refine Cluster Volatility Labeling & Persistence-Aware Confidence ([interpretation.py:L113-L152](file:///d:/trademind-ai/backend/ml/regime/interpretation.py#L113-L152)):**
   - Lower the elevated-volatility qualifier threshold from `vol_z >= 0.85` to `vol_z >= 0.50` (or append `(Elevated Volatility)` whenever `vol_z >= 0.50`) so Cluster D (`vol_z = +0.729`, `80.55%` B7 High Volatility) is honestly labeled **`"Bullish Expansion (Elevated Volatility)"`** rather than plain `"Bullish Trending"`.
   - Incorporate `self_transition_pct` (regime persistence) into `confidence_score` so rapidly flickering candle-shape splits (`<50%` self-transition) cannot receive `"High"` confidence.
4. **Fix Expanding-Window Reference Overlap ([model.py:L209-L260](file:///d:/trademind-ai/backend/ml/regime/model.py#L209-L260)):**
   - Compare consecutive folds (`Fold t` vs. `Fold t-1` on the strictly unseen next test block) or align every fold strictly against a **Fold-0 baseline** trained strictly *before* Fold 1's test window so NO fold's test window overlaps the reference model's training window.
   - Label `aligned_label_exact_match_pct` explicitly as **"Centroid Refit Partition Consistency (Not Predictive Accuracy)"**.
5. **Minor UI & Attribution Polish ([MarketRegimePage.jsx:L291](file:///d:/trademind-ai/frontend/src/pages/MarketRegimePage.jsx#L291), [model.py:L358](file:///d:/trademind-ai/backend/ml/regime/model.py#L358)):**
   - Compute `Train` / `OOS Test` percentage strings dynamically from `meta.train_ratio`.
   - Surface OOS mean persistence (`2.28` bars vs `16.76` bars at `k=3`) prominently in Section 1 and pass actual `dataset_path` into `run_backtest()`.
