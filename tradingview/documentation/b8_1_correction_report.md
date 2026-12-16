# TradeMind AI — Module B8.1 ML Market Regime Methodology Correction Report

> **Scope:** Controlled methodology corrections implementing every approved finding from the read-only Independent Validation Audit ([b8_independent_audit.md](b8_independent_audit.md)).
> **Research-Integrity Notice:** Unsupervised K-Means clustering describes contemporaneous completed-candle Bitcoin market states only. It does **not** predict future price direction, does **not** alter SmartTrend v1.2 signal rules or Module B5 backtesting results, and is **not** an automated trading system.

---

## 1. Summary of Verified Corrections & Preserved Artifacts

| Audit Defect (B8) | B8.1 Correction Implemented | Verification Outcome |
|---|---|---|
| Redundant collinear `candle_wick_ratio` ($r = -0.9989$ with `candle_body_ratio`) & noisy single-bar `candle_body_ratio` causing 1.9-bar flicker | Removed `candle_wick_ratio`; replaced single-bar `candle_body_ratio` with causal 8-bar trailing mean `candle_body_ratio_sma_8` (11 features, version `b8_1_causal_v2`) | Max pairwise $\|r\|$ across all 11 features on Coinbase BTC-USD dropped from `0.9989` to `0.9247`; `k=4` OOS persistence jumped from `2.28` to `14.76` bars |
| Hardcoded `n_clusters = 4` despite `k = 3` dominating B8 metrics | Implemented data-driven 6-criteria `select_optimal_k()` (`n_clusters=None` default) evaluating silhouette, Davies-Bouldin, balance, self-transition %, persistence, and seed/prefix stability | `k = 3` won empirically (`score 0.8696` vs. `k = 4` at `0.8373` and `k = 5` at `0.5991`) |
| Bullish cluster with 80.55% B7 High-Volatility overlap labelled as plain `Bullish Trending`; no persistence penalty in confidence | Separated `trend_classification` from `volatility_classification` with evidence-based thresholds (`vol_z >= 0.45` Elevated, `>= 0.85` High, `<= -0.30` Low) and capped confidence at `Low` (`<= 0.45`) whenever `self_transition < 65%` or `mean_run < 3.0` bars | Cluster A accurately labelled `Bullish Trending · Elevated Volatility` (`vol_z = +0.547`, 73.99% B7 High Vol); all 3 selected clusters achieve `88.5%–96.0%` OOS self-transition |
| Expanding-window folds 1 & 2 compared against the 70%-trained reference model, overlapping their test windows | Anchored all 3 expanding folds strictly to an independent earliest `[0..40%]` anchor (`2024-12-06` → `2025-09-23`) that ends strictly before Fold 1's test start (`2025-12-05`); production `[0..70%]` model is never referenced during fold validation | `strictly_non_overlapping_verified = True`; mean zero-overlap anchor reproducibility `97.90%` (`ARI 0.9331`), mean OOS persistence `15.77` bars |
| Misleading green `positive` badge on reproducibility metric; hardcoded `70%` / `30%` split labels in UI | Neutral card **"Clustering Reproducibility"** (`Stability Metric · Not Predictive Accuracy`), dynamic `train_ratio` split labels, separated Trend & Volatility badges, and Auto data-driven `k` default in `MarketRegimePage.jsx` | Frontend production build passed (`vite build`, 0 errors) |
| Artifact overwrite risk | Persisted B8.1 separately under `data/models/regime/v8_1/` | Original B8 artifacts under `data/models/regime/` (`k = 4`, `trained_at_utc: 2026-12-06T06:37:33Z`) and `ml_market_regime_report.md` verified untouched |

### Preserved Untouched Components
- **Original B8 Model Artifacts:** `data/models/regime/latest_regime_model.joblib`, `data/models/regime/smarttrend_regime_kmeans_k4.joblib`, and `data/models/regime/latest_regime_model_meta.json` (`trained_at_utc: "2026-12-06T06:37:33Z"`).
- **Original Reports:** `tradingview/documentation/ml_market_regime_report.md` and `tradingview/documentation/b8_independent_audit.md`.
- **Strategy & Backtesting Engine:** `tradingview/indicators/TradeMind_SmartTrend_v1.pine`, `backend/backtesting/signal_engine.py`, `indicators.py`, `engine.py`, `metrics.py`, `diagnostics.py`, `data/processed/`, and `data/processed/b5_corrected/`.

---

## 2. Feature Engineering Changes (`b8_1_causal_v2`)

**File:** `backend/ml/regime/features.py`

| Change | Previous (B8 — 12 Features) | Corrected (B8.1 — 11 Features) | Causality & Rationale |
|---|---|---|---|
| Removed | `candle_wick_ratio` | Excluded from `MODEL_FEATURE_NAMES` (kept auxiliary only) | Eliminates algebraic collinearity ($r = -0.9989$ with `candle_body_ratio`) that gave single-bar candle shape 2× weight in K-Means Euclidean distance |
| Replaced | `candle_body_ratio` (single-bar, lag-1 autocorr `0.015`) | `candle_body_ratio_sma_8` (`SMA(\|C-O\|/(H-L), 8)`) | Uses strictly completed trailing 8 bars (2 hours), removing single-bar oscillation noise while preserving multi-bar conviction microstructure |
| Retained (10) | `ema_9_21_gap_pct`, `ema_21_50_gap_pct`, `ema_50_200_gap_pct`, `rsi_14`, `macd_hist_pct`, `atr_14_pct`, `realized_vol_20_pct`, `rolling_return_16_pct`, `volume_change_20_log`, `adx_14` | Unchanged | Strictly causal completed-candle indicators reusing `backend/backtesting/indicators.py` |

- **Dataset Coverage (`COINBASE_BTCUSD_15m.csv`):** `70,045` total bars, `199` warm-up bars (`EMA(200)`), `69,846` valid post-warmup bars (`0` invalid after warm-up).
- **Chronological Split (`70%` / `30%`):**
  - Train: `48,892` bars (`2024-12-06T07:30:00Z` → `2026-04-29T20:00:00Z`)
  - Out-of-Sample Test: `20,954` bars (`2026-04-29T20:15:00Z` → `2026-12-04T05:45:00Z`, starting at bar index `49,091`)
- **Empirical Max Pairwise Correlation (Real Coinbase BTC-USD, 11 features):** `+0.9247` (`atr_14_pct` vs. `realized_vol_20_pct`), followed by `+0.8943` (`ema_9_21_gap_pct` vs. `rolling_return_16_pct`). Zero algebraically collinear feature pairs remain.

---

## 3. Data-Driven Multi-K Model Selection Results (`k = 3, 4, 5`)

`select_optimal_k()` (`backend/ml/regime/model.py`) evaluates six explicit criteria with fixed weights: OOS Silhouette (`0.22`), Davies-Bouldin (`0.15`), Cluster Balance (`0.15`, penalizing `< 5%` OOS micro-clusters), OOS Self-Transition % (`0.18`, overall + worst cluster), OOS Mean Persistence (`0.18`, penalizing `< 4` bars or excessive-switching clusters), and Seed/Prefix Stability (`0.12`).

| Metric | **k = 3 (Selected)** | k = 4 (Runner-Up) | k = 5 |
|---|---:|---:|---:|
| **Composite Selection Score** | **0.8696** | 0.8373 | 0.5991 |
| Train Silhouette | **0.2395** | 0.2220 | 0.1703 |
| OOS Test Silhouette | **0.2526** | 0.2308 | 0.1730 |
| Train Davies-Bouldin | 1.6151 | **1.5605** | 1.6258 |
| OOS Test Davies-Bouldin | 1.6450 | 1.6252 | **1.6216** |
| Calinski-Harabasz (Train) | **11,271.69** | 9,471.72 | 8,629.53 |
| Seed Stability ARI | **0.9992** | 0.9917 | 0.9841 |
| Prefix Refit Centroid Shift | **0.1042** | 0.1098 | 0.1854 |
| Min Train Cluster Share | **15.27%** | 11.00% | 4.63% |
| Min OOS Cluster Share | **13.46%** | 9.03% | 3.32% |
| Train Self-Transition % | **93.65%** | 92.83% | 88.79% |
| OOS Self-Transition % (Worst Cluster) | **94.03%** (88.48%) | 93.23% (86.27%) | 89.18% (83.35%) |
| Train Mean Persistence (bars) | **15.74** | 13.95 | 8.92 |
| OOS Mean Persistence (bars) | **16.74** | 14.76 | 9.24 |
| Excessive-Switching Clusters (OOS) | **0** | 0 | 0 |

**Interpretation:** Even after fixing the candle-shape collinearity — which rescued `k = 4` from 2.28-bar flickering up to 14.76-bar persistence — **`k = 3` still leads on OOS silhouette (`0.2526`), cluster balance (`13.46%` min share), persistence (`16.74` bars / `94.03%` self-transition), seed stability (`0.9992`), and prefix centroid stability (`0.1042`)**, and was selected automatically without manual override.

---

## 4. Interpreted Cluster Profiles (`k = 3`, Separated Trend & Volatility)

| Cluster | Trend Classification | Volatility Classification | Train Share / OOS Share | Train Stay % (Avg Run) | OOS Stay % (Avg Run) | Trend z / Vol z | Key Raw Centroid Means | Confidence |
|---|---|---|---|---:|---:|---:|---|---|
| **Cluster A** | Bullish Trending | Elevated Volatility | `19.48%` / `15.53%` | `89.50%` (`9.52` bars) | `88.48%` (`8.68` bars) | `+0.977` / `+0.547` | EMA21/50 `+0.390%`, RSI `63.9`, 4H `+1.13%`, ADX `32.5`, ATR% `0.415%` | High (`0.957`) |
| **Cluster B** | Bearish Trending | High Volatility | `15.27%` / `13.46%` | `91.35%` (`11.54` bars) | `90.28%` (`10.25` bars) | `-1.247` / `+1.066` | EMA21/50 `-0.575%`, RSI `36.1`, 4H `-1.26%`, ADX `36.2`, ATR% `0.517%` | High (`0.981`) |
| **Cluster C** | Sideways / Low Momentum | Low Volatility | `65.25%` / `71.01%` | `95.43%` (`21.87` bars) | `95.95%` (`24.72` bars) | `+0.001` / `-0.413` | EMA21/50 `+0.005%`, RSI `49.3`, 4H `-0.05%`, ADX `21.0`, ATR% `0.253%` | High (`0.918`) |

### Comparison Against B7 Causal Rule-Based Regimes (`66,852` Overlap Bars)
- **Trend AMI / ARI:** `0.0304` / `0.0631`
- **Volatility AMI / ARI:** `0.1363` / `0.1381`
- **Volatility Overlap Alignment:**
  - Cluster A (`Bullish Trending · Elevated Volatility`): `73.99%` B7 High Volatility / `26.01%` B7 Low Volatility (correctly flags elevated volatility!)
  - Cluster B (`Bearish Trending · High Volatility`): `87.61%` B7 High Volatility / `12.39%` B7 Low Volatility
  - Cluster C (`Sideways / Low Volatility`): `33.42%` B7 High Volatility / `66.58%` B7 Low Volatility

---

## 5. Strictly Non-Overlapping Expanding-Window Chronological Validation

**Independent Reference Anchor (`[0..40%]`):** `2024-12-06T07:30:00Z` → `2025-09-23T07:45:00Z` (`27,938` bars).
Both the anchor `StandardScaler` and anchor `KMeans(k=3)` are fit strictly on `[0..40%]` and end **over two months before Fold 1's test window begins**. The `[0..70%]` production model is never passed into `_run_expanding_chronological_validation()`.

| Fold | Train Window (UTC) | Train Bars | Unseen OOS Test Window (UTC) | Test Bars | Zero Overlap | OOS Sil | Centroid Shift vs Anchor | Anchor ARI | Anchor Reproducibility % | Prior-Window Reproducibility % | OOS Persistence |
|---|---|---:|---|---:|:---:|---:|---:|---:|---:|---:|---:|
| **Fold 1** | `2024-12-06` → `2025-12-05T07:45Z` | 34,923 | `2025-12-05T08:00Z` → `2026-04-05T14:30Z` | 11,643 | Verified | 0.2327 | 0.1523 | 0.9405 | 98.09% | 98.09% | 14.61 bars (`93.16%`) |
| **Fold 2** | `2024-12-06` → `2026-04-05T14:30Z` | 46,566 | `2026-04-05T14:45Z` → `2026-08-04T22:45Z` | 11,636 | Verified | 0.2347 | 0.2416 | 0.9293 | 97.77% | 99.06% | 16.07 bars (`93.79%`) |
| **Fold 3** | `2024-12-06` → `2026-08-04T22:45Z` | 58,202 | `2026-08-04T23:00Z` → `2026-12-04T05:45Z` | 11,644 | Verified | 0.2614 | 0.1994 | 0.9296 | 97.84% | 98.73% | 16.63 bars (`94.00%`) |
| **Mean** | — | — | — | — | **True** | **0.2429** | **0.1978** | **0.9331** | **97.90%** | **98.63%** | **15.77 bars (`93.65%`)** |

> **Important Distinction:** Anchor Reproducibility (`97.90%`) and ARI (`0.9331`) measure **unsupervised clustering consistency across chronological refits on unseen bars** — i.e., structural stability of the 3-cluster partition over time — **NOT** directional price-prediction accuracy or trading edge.

---

## 6. Authoritative Module B5 Strategy Attribution (`scaled_33_33_34`, Unmodified)

Full-history trade counts reconcile identically to Module B5 (`235` BUY-only, `317` SELL-only, `552` Combined).

### Out-of-Sample Chronological Test Window (`2026-04-29T20:15Z` → `2026-12-04T05:45Z`, 174 Combined Trades)

| Account Stream | ML Regime | Trades | Win % | Gross P&L | Costs | Net P&L | Profit Factor | Avg Net R |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **BUY-Only** | Bullish Trending · Elevated Volatility | 6 | 16.7% | -\$139.86 | \$83.82 | -\$223.68 | 0.002 | -1.033 |
| **BUY-Only** | Bearish Trending · High Volatility | 0 | 0.0% | \$0.00 | \$0.00 | \$0.00 | — | 0.000 |
| **BUY-Only** | Sideways / Low Volatility | 66 | 30.3% | -\$72.97 | \$841.08 | -\$914.05 | 0.322 | -0.663 |
| **SELL-Only** | Bullish Trending · Elevated Volatility | 0 | 0.0% | \$0.00 | \$0.00 | \$0.00 | — | 0.000 |
| **SELL-Only** | Bearish Trending · High Volatility | 15 | 40.0% | -\$116.46 | \$165.39 | -\$281.85 | 0.371 | -0.343 |
| **SELL-Only** | Sideways / Low Volatility | 87 | 35.6% | +\$237.19 | \$935.61 | -\$698.43 | 0.567 | -0.498 |
| **Combined** | Bullish Trending · Elevated Volatility | 6 | 16.7% | -\$84.64 | \$51.12 | -\$135.76 | 0.002 | -1.033 |
| **Combined** | Bearish Trending · High Volatility | 15 | 40.0% | -\$80.81 | \$111.53 | -\$192.34 | 0.370 | -0.343 |
| **Combined** | Sideways / Low Volatility | 153 | 33.3% | +\$112.85 | \$1,106.41 | -\$993.55 | 0.463 | -0.569 |

*Observation:* All three regimes remain net-negative after transaction costs in the unseen OOS window, with `87.9%` of OOS signals (`153 / 174`) firing inside `Sideways / Low Volatility` where fee/slippage drag (`\$1,106.41`) overwhelms near-flat gross returns (`+\$112.85`). No claim of regime-filtered profitability is made.

---

## 7. Versioned Model Artifacts & Verification Results

- **New Versioned B8.1 Artifacts (`data/models/regime/v8_1/`):**
  - `data/models/regime/v8_1/smarttrend_regime_v8_1_kmeans_k3.joblib`
  - `data/models/regime/v8_1/latest_regime_model_v8_1.joblib`
  - `data/models/regime/v8_1/latest_regime_model_v8_1_meta.json`
- **Backend Automated Tests (`pytest -v`):** All `64 / 64` tests passing (including 10 B8.1 tests covering feature causality, redundancy/collinearity guard, multi-criteria `select_optimal_k()`, separated trend/volatility + flicker confidence downgrade, strictly non-overlapping fold boundaries, scaler leakage prevention, Hungarian alignment, versioned `v8_1` persistence, API validation, and B5 attribution reconciliation).
- **Frontend Production Build (`npm run build`):** Passed cleanly (`vite v6.4.6`, 0 errors).
- **Live API Smoke Check:** `GET http://127.0.0.1:8000/api/regimes/overview` verified returning `model_version="B8.1"`, `n_clusters=3`, `11` causal features, and separated `trend_classification` / `volatility_classification`.
