# Module B8.2 — Three-Way Chronological Validation Research Record

> **Integration Status:** **B8.2 is an offline research experiment. It is not integrated into the active application. B8.1 remains the active regime implementation.**

---

## 1. Executive Summary

Module **B8.2** was developed to address a specific methodological limitation identified during the [B8.1 Final Validation Audit](../../tradingview/documentation/b8_1_final_validation_audit.md):

- **B8.1 Model-Selection Leakage Issue:** In Module B8.1, candidate cluster counts (`k ∈ {3, 4, 5}`) were evaluated using metrics computed on the 30% chronological evaluation split (`2026-04-29` to `2026-12-04`). Because that 30% split participated in selecting `k = 3`, its reported metrics represent model-selection comparison evidence rather than an independent holdout evaluation.
- **How B8.2 Improves Validation Methodology:** B8.2 introduces a strict **three-way chronological split** — Inner Train (`50%`), Validation (`20%`), and an **Algorithmically Locked Retrospective Historical Holdout** (`30%`) — implemented in [`backend/ml/regime/validation_v8_2.py`](../../backend/ml/regime/validation_v8_2.py). Candidate scalers, candidate K-Means fits, K-selection, internal expanding-window stability, and cluster interpretation rules physically receive **0% holdout data**. Only after `k` is frozen on Validation is the final model refit once on the combined 70% Development window and evaluated single-pass (`transform()` / `predict()` only) on the locked 30% holdout.
- **Key Empirical Outcome:** Without any exposure to the 30% holdout, B8.2 still selected `k = 3` (`0.8581` validation composite score vs. `0.8224` for `k = 4` and `0.6494` for `k = 5`). Because the final Development window (`48,892` bars), 11 causal features, and random seed (`42`) match B8.1's 70% training window, the final fitted scaler and centroids match B8.1 identically. Post-hoc B5 attribution across the `174` holdout trades confirms **negative combined net P&L (`-$1,321.65`)** with all three regimes net-negative.
- **Final Verdict:** **`PASS WITH WARNINGS`** — All technical isolation, zero-fit holdout, reproducibility, B8.1 preservation, and automated test (`125 / 125`) checks passed. Warnings remain because the locked 30% holdout is retrospective (collected prior to B8.2 design), the source dataset contains 36 missing historical candles, TradingView parity remains `UNVERIFIED`, clustering is purely descriptive (not predictive), and strategy holdout returns are negative across every regime.

---

## 2. Dataset and Provenance

All B8.2 evaluation numbers in this document are taken directly from the persisted JSON artifacts under `data/models/regime/v8_2/` generated from the local historical Coinbase snapshot:

| Property | Verified Value |
|---|---|
| **Dataset File** | `data/raw/COINBASE_BTCUSD_15m.csv` (`6,138,759` bytes) |
| **Source Label** | `COINBASE:BTC-USD` (spot; `is_exact_tradingview_crypto_btcusd = false`) |
| **Timeframe** | 15-minute closed candles (UTC) |
| **Raw Candle Count** | `70,045` |
| **Date Range (UTC)** | `2024-12-04T05:45:00Z` to `2026-12-04T05:45:00Z` (`730.0` days) |
| **Dataset SHA-256** | `9B76393B3DF6985F2A9592A99FB7091F4C95066625FC1A73C003A4D89C06F13D` |
| **Causal Feature Warm-Up** | `199` bars (raw indices `0..198`, unassigned label `-1`) |
| **Valid Post-Warm-Up Bars** | `69,846` (`invalid_after_warmup = 0`, `holdout_unassigned_or_invalid_bars = 0`) |
| **Missing-Candle Gaps** | `3` gap events totaling `36` missing 15m candles (max consecutive: `23` candles / `345` min on `2025-10-25`, plus `8` candles / `120` min and `5` candles / `75` min on `2026-05-08`) |
| **Hard Validation Checks** | Passed (`0` missing/non-finite/non-positive OHLCV rows, `0` duplicate/out-of-order/unaligned timestamps, `0` high-low violations) |

> **Historical Data Disclosure:** This dataset is a **static historical snapshot**, not a live streaming market feed. Missing candles are preserved as gaps and never synthesized or interpolated.

---

## 3. Three-Way Chronological Validation

B8.2 partitions the `69,846` valid post-warm-up observations strictly in chronological order after verifying strict UTC timestamp monotonicity across every adjacent candle:

| Partition | Ratio | Raw Index Range | Bars | Start UTC | End UTC | Purpose |
|---|---:|---|---:|---|---|---|
| **Inner Train** | 50% | `199 .. 35121` | `34,923` | `2024-12-06T07:30:00Z` | `2025-12-05T07:45:00Z` | Candidate model fitting (`StandardScaler` + K-Means) |
| **Validation** | 20% | `35122 .. 49090` | `13,969` | `2025-12-05T08:00:00Z` | `2026-04-29T20:00:00Z` | Multi-criteria K-selection only |
| **Development** | 70% | `199 .. 49090` | `48,892` | `2024-12-06T07:30:00Z` | `2026-04-29T20:00:00Z` | Single final refit after K freeze & cluster interpretation |
| **Locked Holdout** | 30% | `49091 .. 70044` | `20,954` | `2026-04-29T20:15:00Z` | `2026-12-04T05:45:00Z` | Frozen single-pass `transform()` / `predict()` evaluation |

### Isolation Protocol

1. **Candidate Scaling & Fitting (Inner Train Only):** For each candidate `k ∈ {3, 4, 5}`, a fresh `StandardScaler` and K-Means model are fit exclusively on Inner Train (`34,923` bars).
2. **Model Selection (Validation Only):** Candidate models transform and predict on Validation (`13,969` bars). `select_optimal_k_v8_2()` scores candidates strictly using Validation metrics and Inner-Train stability — holdout arrays are never passed into any selection function (`holdout_used_in_k_selection = false`).
3. **Freeze & Single Development Refit:** Once `k` and the interpretation rules are frozen, a final `StandardScaler` and K-Means model are fit once on the full 70% Development window (`48,892` bars). Cluster profiles, centroids, persistence, and confidence tiers are derived strictly from Development data.
4. **Frozen Holdout Evaluation:** `evaluate_frozen_model_on_holdout()` evaluates the frozen Development scaler and K-Means model on the `20,954` holdout rows using `transform()` and `predict()` only (`evaluation_mode = "transform_and_predict_only_zero_fitting"`). Post-run proxy verification confirmed `scaler.transform_calls = 1`, `kmeans.predict_calls = 1`, and `0` fit calls.
5. **No Post-Holdout Tuning:** No split ratios, features, hyperparameters, or cluster thresholds were adjusted after examining holdout results.

> **Holdout Provenance Terminology:** Because `COINBASE_BTCUSD_15m.csv` (`2024-12-04` to `2026-12-04`) existed prior to B8.2 design, the 30% holdout is explicitly classified as an **Algorithmically Locked Retrospective Historical Holdout** (`holdout_provenance = "retrospective_historical_holdout_algorithmically_locked"`). It is **not** a prospective or genuinely untouched future holdout.

---

## 4. Model Selection

Candidate cluster counts `k ∈ {3, 4, 5}` were evaluated using the 11 strictly causal `b8_1_causal_v2` features (`ema_9_21_gap_pct`, `ema_21_50_gap_pct`, `ema_50_200_gap_pct`, `rsi_14`, `macd_hist_pct`, `atr_14_pct`, `realized_vol_20_pct`, `rolling_return_16_pct`, `candle_body_ratio_sma_8`, `volume_change_20_log`, `adx_14`).

| Candidate K | Val Silhouette | Val Davies-Bouldin | Min Val Share | Val Self-Trans. | Worst Val Cluster Self-Trans. | Val Mean Persistence | Inner Seed ARI | Prefix Centroid Shift | Validation Composite Score | Status |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **3** | **0.2301** | 1.6023 | **17.39%** | **93.16%** | **89.65%** | **14.61 bars** | **0.9986** | **0.1394** | **0.8581** | **Selected** |
| 4 | 0.2161 | **1.5974** | 12.55% | 92.19% | 87.16% | 12.79 bars | 0.9962 | 0.1858 | 0.8224 | Runner-up |
| 5 | 0.1559 | 1.6658 | 5.51% | 87.82% | 82.36% | 8.20 bars | 0.9953 | 0.2104 | 0.6494 | Rejected |

### Why `k = 3` Was Selected

- `k = 3` achieved the highest validation composite score (`0.8581` vs. `0.8224` for `k = 4` and `0.6494` for `k = 5`) with `0%` holdout participation.
- Across Validation (`13,969` bars), `k = 3` led on silhouette (`0.2301`), cluster balance (minimum cluster share `17.39%` vs. `12.55%` for `k = 4` and `5.51%` for `k = 5`), overall and worst-cluster temporal persistence (`93.16%` / `89.65%` self-transition, `14.61`-bar mean run), Inner-Train seed stability (`ARI = 0.9986`), and prefix-refit centroid stability (`0.1394`). `k = 4` edged out `k = 3` slightly on Validation Davies-Bouldin (`1.5974` vs. `1.6023`) but lost on all other criteria.
- **Internal Development Expanding-Window Stability (`[0..70%)` strictly prior to Holdout):**
  - Reference Anchor (`[0..50% of Dev]`, `24,446` bars, `2024-12-06T07:30:00Z` to `2025-08-17T22:45:00Z`):
  - **DevFold 1** (`Train 27,938` → `Eval 10,477`, `2025-09-23T08:00:00Z` to `2026-01-10T16:45:00Z`): eval silhouette `0.2357`, anchor ARI `0.9507`, aligned match `98.48%`, centroid shift `0.1375`, self-transition `93.59%`, mean persistence `15.57` bars.
  - **DevFold 2** (`Train 38,415` → `Eval 10,477`, `2026-01-10T17:00:00Z` to `2026-04-29T20:00:00Z`): eval silhouette `0.2117`, anchor ARI `0.9541`, aligned match `98.56%`, prior-window ARI `0.9602` (`98.72%`), centroid shift `0.1573`, self-transition `92.54%`, mean persistence `13.40` bars.
  - **Mean Development Stability:** mean eval silhouette `0.2237`, mean anchor ARI `0.9524`, mean aligned exact match `98.52%`.

> `k = 3` is the highest-scoring choice under this specific feature set, split, and composite objective on this Coinbase BTC-USD 15m dataset — it is **not** claimed to be universally optimal across other assets, timeframes, or clustering algorithms.

---

## 5. Final Evaluation Results

> **Metric Interpretation Note:** All values below are **unsupervised clustering separation and descriptive temporal-stability metrics** over contemporaneous completed candles. They are **not** price-prediction accuracy, directional hit rate, or trading performance.

| Metric | Inner Train (`50%`, `k=3` candidate) | Validation (`20%`, K-selection) | Final Development (`70%`, in-sample refit) | Algorithmically Locked Retrospective Holdout (`30%`, frozen) |
|---|---:|---:|---:|---:|
| **Bars** | `34,923` | `13,969` | `48,892` | `20,954` |
| **Silhouette Score** | `0.2420` | `0.2301` | `0.2413` | `0.2548` |
| **Davies-Bouldin Score** *(lower better)* | `1.6110` | `1.6023` | `1.6151` | `1.6450` |
| **Calinski-Harabasz Score** | `8,112.52` | *N/A* | `11,271.69` | `4,096.96` |
| **Min Cluster Share (%)** | `14.55%` | `17.39%` | `15.27%` | `13.46%` |
| **Self-Transition (%)** | `93.94%` | `93.16%` | `93.65%` | `94.03%` |
| **Transition Rate (%)** | `6.06%` | `6.84%` | `6.35%` | `5.97%` (`1,251` switches / `20,953` steps) |
| **Mean Persistence (bars)** | `16.50` | `14.61` | `15.74` | `16.74` |

*(Silhouette scores above `15,000` rows use a deterministic 3-seed averaged subsample of `8,000` rows with seeds `[42, 143, 253]`; Validation uses exact silhouette across all `13,969` rows.)*

### Cluster Distributions Across Partitions

| Cluster | Inner Train (`34,923`) | Validation (`13,969`) | Final Development (`48,892`) | Locked Holdout (`20,954`) |
|---|---:|---:|---:|---:|
| **Cluster 0 (A)** | `6,788` (`19.44%`) | `2,967` (`21.24%`) | `9,523` (`19.48%`) | `3,254` (`15.53%`) |
| **Cluster 1 (B)** | `5,081` (`14.55%`) | `2,429` (`17.39%`) | `7,467` (`15.27%`) | `2,820` (`13.46%`) |
| **Cluster 2 (C)** | `23,054` (`66.01%`) | `8,573` (`61.37%`) | `31,902` (`65.25%`) | `14,880` (`71.01%`) |

### Forward Drift (Locked Holdout vs. Inner Train)

- **Model-level forward drift (`forward_drift_vs_inner_train`):** Comparing the frozen Inner-Train `[0..50%)` model against the frozen Development `[0..70%)` model on the identical `20,954` holdout rows (aligned strictly via training centroids using Hungarian matching):
  - **Mean centroid shift:** `0.1116` (per-cluster shifts: `[0.1754, 0.0907, 0.0687]`)
  - **Agreement ARI:** `0.9645`
  - **Aligned label exact match:** `98.92%`
- **Raw feature-distribution drift (Holdout vs. Inner Train across all 11 features):**
  - Mean `|standardized mean shift| = 0.0714`
  - Largest shift: `atr_14_pct` (`z = -0.2212`, mean `0.3168%` → `0.2792%`, `std_ratio = 0.9085`), followed by `realized_vol_20_pct` (`z = -0.1430`, mean `0.2057%` → `0.1873%`) and `candle_body_ratio_sma_8` (`z = -0.0923`). The slightly calmer volatility regime in the holdout period corresponds to the higher share of `Sideways / Low Volatility` (`71.01%` vs. `65.25%` in Development).

---

## 6. Cluster Interpretations

Cluster labels are assigned solely from standardized and raw centroid characteristics computed on the 70% Development window (`48,892` bars). They describe **observed contemporaneous completed-candle properties**, not forward price forecasts:

| Cluster | Descriptive Label | Dev Bars (Share) | Holdout Bars (Share) | Dev Self-Trans. / Run | Holdout Self-Trans. / Run | Observed Development Centroid Evidence |
|---|---|---:|---:|---:|---:|---|
| **0 (Cluster A)** | **Bullish Trending · Elevated Volatility** | `9,523` (`19.48%`) | `3,254` (`15.53%`) | `89.50%` / `9.52` bars | `88.48%` / `8.68` bars | Trend `z = +0.98`, Vol `z = +0.55`; EMA21/50 `+0.390%`, EMA50/200 `+0.294%`, RSI `63.9`, 4H return `+1.13%`, ATR% `0.415%`, realized vol `0.288%`, ADX `32.5` |
| **1 (Cluster B)** | **Bearish Trending · High Volatility** | `7,467` (`15.27%`) | `2,820` (`13.46%`) | `91.35%` / `11.54` bars | `90.28%` / `10.25` bars | Trend `z = -1.25`, Vol `z = +1.07`; EMA21/50 `-0.575%`, EMA50/200 `-0.996%`, RSI `36.1`, 4H return `-1.26%`, ATR% `0.517%`, realized vol `0.348%`, ADX `36.2` |
| **2 (Cluster C)** | **Sideways / Low Volatility** | `31,902` (`65.25%`) | `14,880` (`71.01%`) | `95.43%` / `21.87` bars | `95.95%` / `24.72` bars | Trend `z = +0.00`, Vol `z = -0.41`; EMA21/50 `+0.005%`, EMA50/200 `+0.080%`, RSI `49.3`, 4H return `-0.05%`, ATR% `0.253%`, realized vol `0.157%`, ADX `21.0` |

---

## 7. B8.1 vs. B8.2 Comparison

The persisted B8.1 model (`data/models/regime/v8_1/`) was loaded strictly read-only and compared against B8.2 on the identical `69,846` valid observations (`b8_1_vs_b8_2_comparison.json`):

| Dimension | Module B8.1 (Active) | Module B8.2 (Offline Research) |
|---|---|---|
| **Split Design** | 2-way `70% / 30%` (`48,892` / `20,954` bars) | 3-way `50% / 20% / 30%` (`34,923` / `13,969` / `20,954` bars) |
| **Holdout in K-Selection** | **Yes** — 30% evaluation split contributed to K-selection | **No** — 0% holdout participation (`holdout_used_in_k_selection = false`) |
| **Feature Set & Warm-Up** | 11 causal features (`b8_1_causal_v2`), `199` warm-up bars | Identical 11 causal features, `199` warm-up bars |
| **Selected K** | `3` | `3` |
| **Final Fit Window** | `70%` (`48,892` bars, `2024-12-06` → `2026-04-29`) | `70%` Development (`48,892` bars, `2024-12-06` → `2026-04-29`) |
| **30% Davies-Bouldin / Persistence** | `1.6450` / `16.74` bars (`94.03%` self-trans.) | `1.6450` / `16.74` bars (`94.03%` self-trans.) |
| **30% Silhouette** | `0.2526` *(single-seed 5,000-row subsample)* | `0.2548` *(3-seed avg 8,000-row subsample)* |
| **Dev & Holdout Agreement** | — | Dev ARI = `1.0`, Holdout ARI = `1.0`, Aligned Match = `100.0%` |

### Key Takeaways

- **Why the Final Scaler and Centroids Are Identical:** After B8.2 independently selected `k = 3` on Validation without seeing the holdout, its single final refit ran on the exact same 70% Development window (`48,892` bars), identical 11 features, and identical `random_state = 42` as B8.1. Consequently, `scaler_mean_max_abs_diff = 0.0`, `scaler_scale_max_abs_diff = 0.0`, and `mean_centroid_shift_in_b8_1_std_space = 0.0`.
- **Methodology Improvement, Not Performance Improvement:** Identical fitted parameters do **not** establish predictive accuracy or superior trading performance. What B8.2 improves is **evaluation methodology**: it verifies that `k = 3` was not an artifact of K-selection leakage onto the 30% evaluation window.

---

## 8. B5 and B7 Attribution

Post-hoc attribution (`b8_2_b5_b7_attribution.json`) was executed strictly **after** K-selection, final Development refit, and frozen Holdout evaluation. Zero attribution outputs influenced any model parameter or cluster label.

### A. Module B5 Strategy Attribution (`scaled_33_33_34`, Unmodified Independent `$10,000` Accounts)

- **Assignment rule:** Trades are assigned to splits and regimes strictly by `signal_bar_index` on frozen cluster labels.
- **Lifecycle accounting caveat:** A trade opened near the end of Validation may close during the opening bars of the Holdout period; this is a trade-lifecycle accounting boundary rather than ML leakage. On this specific dataset, the cross-boundary audit found **`0` active trades** crossing either the Inner-Train→Validation or Validation→Holdout boundaries across Combined (`552` trades), BUY-only (`235` trades), and SELL-only (`317` trades) accounts.
- **Split trade counts:**
  - Inner Train `[0..50%)`: `270` combined (`129` BUY / `141` SELL)
  - Validation `[50%..70%)`: `108` combined (`34` BUY / `74` SELL)
  - Development `[0..70%)`: `378` combined (`163` BUY / `215` SELL)
  - Locked Holdout `[70%..100%)`: **`174` combined** (`72` BUY / `102` SELL)
- **Locked Holdout Combined Attribution (`174` trades, total net P&L `-$1,321.65`):**

| Regime | Holdout Combined Trades | Win Rate | Gross P&L | Trading Costs | Net P&L | Profit Factor | Avg R |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Cluster 0 (Bullish · Elev Vol)** | `6` | `16.67%` | `-$84.64` | `$51.12` | **`-$135.76`** | `0.0015` | `-1.0329` |
| **Cluster 1 (Bearish · High Vol)** | `15` | `40.00%` | `-$80.81` | `$111.53` | **`-$192.34`** | `0.3695` | `-0.3434` |
| **Cluster 2 (Sideways / Low Vol)** | `153` | `33.33%` | `+$112.85` | `$1,106.41` | **`-$993.55`** | `0.4629` | `-0.5692` |
| **Holdout Total (Sum of Slices)** | **`174`** | — | `-$52.60` | `$1,269.06` | **`-$1,321.65`** | — | — |

- **Directional holdout check:** Every non-empty BUY-only slice (`-$223.68` in Cluster 0; `-$914.05` in Cluster 2) and SELL-only slice (`-$281.85` in Cluster 1; `-$698.43` in Cluster 2) was also net-negative on the holdout. Even though Cluster 1 (`Bearish Trending · High Volatility`) was modestly positive in-sample during Development (`+$210.44`, PF `1.2132`, `33` trades), it turned negative (`-$192.34`, PF `0.3695`, `15` trades) on the holdout. **Regime classification does not make SmartTrend v1.2 profitable.**

### B. Module B7 Rule-Based Comparison by Split

| Split | Overlap Bars | Label Source & Sample Status | Trend AMI / ARI | Volatility AMI / ARI |
|---|---:|---|---:|---:|
| **Development `[0..70%)`** | `45,898` | Final Development-refit model (`is_in_sample_for_final_model = true`) | `0.0221` / `0.0368` | `0.1434` / `0.1570` |
| **Validation `[50%..70%)`** | `13,969` | **Final Development-refit model (`is_in_sample_for_final_model = true` — in-sample, NOT out-of-sample)** | `0.0273` / `0.0553` | `0.1496` / `0.2096` |
| **Locked Holdout `[70%..100%)`** | `20,954` | Frozen Development model (`transform`/`predict` only, `is_in_sample_for_final_model = false`) | `0.0590` / `0.1342` | `0.1247` / `0.1007` |

On the Locked Holdout, `89.43%` of Cluster 1 (`Bearish Trending · High Volatility`) and `76.12%` of Cluster 0 (`Bullish Trending · Elevated Volatility`) overlapped B7 `High Volatility`, while `62.70%` of Cluster 2 (`Sideways / Low Volatility`) overlapped B7 `Low Volatility`.

---

## 9. Reproducibility

### Runtime & Library Versions

| Component | Exact Version / Setting |
|---|---|
| **Python** | `3.14.3` |
| **NumPy** | `2.5.5` |
| **Pandas** | `3.1.2` |
| **scikit-learn** | `1.9.1` |
| **SciPy** | `1.18.1` |
| **joblib** | `1.6.0` |
| **Random Seed** | `42` (silhouette subsample seeds: `[42, 143, 253]`) |
| **Source Dataset SHA-256** | `9B76393B3DF6985F2A9592A99FB7091F4C95066625FC1A73C003A4D89C06F13D` |

### Persisted Artifacts (`data/models/regime/v8_2/`, gitignored local artifacts)

| # | Artifact File | Size (Bytes) | SHA-256 |
|---:|---|---:|---|
| 1 | `data/models/regime/v8_2/latest_regime_model_v8_2.joblib` | `213,657` | `D33B5D8E1B71DE089CBDDFEB9CFE087F3D8D91F4B072AF8EC28093225B01CB98` |
| 2 | `data/models/regime/v8_2/smarttrend_regime_v8_2_kmeans_k3.joblib` | `213,657` | `D33B5D8E1B71DE089CBDDFEB9CFE087F3D8D91F4B072AF8EC28093225B01CB98` |
| 3 | `data/models/regime/v8_2/latest_regime_model_v8_2_meta.json` | `35,114` | `E94AE6F9A554EC6A9B55F6C9F158D152309D40B7F25A1596DC772A423F2E7175` |
| 4 | `data/models/regime/v8_2/b8_2_evaluation_report.json` | `29,745` | `1A38B3217309D0D6BDA6E8F168FB44A1A624E04B771E86C4B45F1486DA1D77BF` |
| 5 | `data/models/regime/v8_2/b8_1_vs_b8_2_comparison.json` | `23,624` | `CD7CEC8C6C986665C6E0F0717242D3D5F572FD211DA8AE042542960DFFBB5686` |
| 6 | `data/models/regime/v8_2/b8_2_b5_b7_attribution.json` | `32,900` | `E4EA46BB520C8AC399616107FC8D9A488E8F1D981FC4CBAF4079886A3693869B` |

**Why Artifacts #1 and #2 Have Identical SHA-256 Hashes:** Verified directly in [`backend/ml/regime/persistence.py`](../../backend/ml/regime/persistence.py) (`save_regime_model_v8_2()`), both `smarttrend_regime_v8_2_kmeans_k3.joblib` (`versioned_path`) and `latest_regime_model_v8_2.joblib` (`latest_path`) are written via consecutive `joblib.dump(payload, ...)` calls from the exact same in-memory `payload` dictionary.

---

## 10. Limitations and Future Validation

1. **Retrospective Holdout Provenance:** The 30% holdout (`2026-04-29T20:15:00Z` to `2026-12-04T05:45:00Z`) was locked algorithmically during B8.2 execution, but the underlying CSV existed before B8.2 was designed. **Genuinely prospective validation (`prospective_untouched_holdout`) requires new market candles collected strictly after the model and evaluation methodology are frozen** (`prospective_start_utc > holdout_end_utc`, enforced programmatically by `evaluate_prospective_holdout_v8_2()`).
2. **Historical Coinbase Feed Only:** Uses static spot `COINBASE:BTC-USD` 15m data; no live market streaming and no multi-asset validation.
3. **TradingView Parity `UNVERIFIED`:** Manual parity verification against TradingView `COINBASE:BTCUSD` remains pending across all 20 stratified samples.
4. **36 Missing Historical Candles:** Three exchange gap events exist in the dataset (`23` bars in Development, `13` bars in Holdout).
5. **Descriptive, Non-Predictive Clustering:** Unsupervised K-Means partitions contemporaneous indicator geometry only and cannot forecast future returns.
6. **Negative B5 Holdout Performance:** All three regimes lost money net of fees and slippage on the holdout (`-$1,321.65` combined across `174` trades); there is no proof of trading profitability.

---

## 11. Integration Status

**B8.2 is an offline research experiment. It is not integrated into the active application. B8.1 remains the active regime implementation.**

- `backend/ml/regime/persistence.py` strictly separates `data/models/regime/v8_1/` (B8.1) and `data/models/regime/v8_2/` (B8.2) with zero automatic fallback or promotion.
- Active FastAPI routes (`backend/app/`), the Research Data Layer (`backend/research/`), and the React frontend (`frontend/src/`) contain zero B8.2 references and continue serving persisted B8.1 artifacts exclusively.
