# TradeMind AI — Module B8: ML Market Regime Detection Report

**Date:** 2026-12-06  
**Project:** `d:\trademind-ai`  
**Dataset:** [COINBASE_BTCUSD_15m.csv](file:///d:/trademind-ai/data/raw/COINBASE_BTCUSD_15m.csv) (`COINBASE:BTC-USD`, 15-minute spot OHLCV — **explicitly NOT** TradingView composite `CRYPTO:BTCUSD`)  
**Model Artifact:** `data/models/regime/latest_regime_model.joblib` (`smarttrend_regime_kmeans_k4.joblib`, `latest_regime_model_meta.json`)  
**Authoritative Strategy Baseline:** Module B5 Independent Accounts ([accounting_corrections_report.md](file:///d:/trademind-ai/tradingview/documentation/accounting_corrections_report.md))  
**TradingView Parity Status:** **`UNVERIFIED`**

> **Research Disclaimer:** Module B8 is an unsupervised market-state classification and research tool. It describes contemporaneous completed-candle Bitcoin regimes only. It does **not** predict future price movements, is **not** an automated trading system, and makes **no** claim of profitability.

---

## 1. Causal Feature Engineering (`backend/ml/regime/features.py`)

All 12 model features (plus raw auxiliary `atr_14`) are computed strictly causally on completed 15-minute candles (`0..i`), reusing unmodified indicator functions from [backtesting/indicators.py](file:///d:/trademind-ai/backend/backtesting/indicators.py) (`ema_series`, `rsi_series`, `macd_series`, `atr_series`, `rma_series`):

| # | Feature Name | Group | Exact Causal Formula |
| :-: | :--- | :--- | :--- |
| 1 | `ema_9_21_gap_pct` | Trend | `((EMA(9) - EMA(21)) / EMA(21)) * 100` |
| 2 | `ema_21_50_gap_pct` | Trend | `((EMA(21) - EMA(50)) / EMA(50)) * 100` |
| 3 | `ema_50_200_gap_pct` | Trend | `((EMA(50) - EMA(200)) / EMA(200)) * 100` |
| 4 | `rsi_14` | Momentum | Wilder `RSI(14)` on closed candle close |
| 5 | `macd_hist_pct` | Momentum | `((MACD(12, 26) - Signal(9)) / Close) * 100` (price-normalized) |
| 6 | `atr_14_pct` | Volatility | `(ATR(14) / Close) * 100` (raw `atr_14` stored as auxiliary display column) |
| 7 | `realized_vol_20_pct` | Volatility | `std(log(Close_t / Close_{t-1}), window=20) * 100` |
| 8 | `rolling_return_16_pct` | Momentum | `((Close_t / Close_{t-16}) - 1) * 100` (4-hour causal return) |
| 9 | `candle_body_ratio` | Microstructure | `|Close - Open| / (High - Low)` in `[0, 1]` |
| 10 | `candle_wick_ratio` | Microstructure | `((High - max(O, C)) + (min(O, C) - Low)) / (High - Low)` in `[0, 1]` |
| 11 | `volume_change_20_log` | Volume | `clip(log((Vol_t + 1e-9) / (SMA(Vol, 20) + 1e-9)), -5, 5)` |
| 12 | `adx_14` | Trend Strength | Causal Wilder `ADX(14)` via `rma_series(+DM, -DM, TR)` |

### Warm-Up & Missing-Value Governance
- **Total bars:** `70,045` (`2024-12-04T05:45:00Z` → `2026-12-04T05:45:00Z`)
- **Warm-up bars excluded:** `199` (required for `EMA(200)`)
- **Valid post-warmup bars:** `69,846` (`2024-12-06T07:30:00Z` → `2026-12-04T05:45:00Z`), `0` invalid/NaN rows after warm-up.
- Non-positive prices or missing OHLC values are explicitly flagged `valid_mask = False` and never imputed using future data or global statistics.

---

## 2. Algorithm, Scaling & Chronological Training Methodology

- **Algorithm:** Unsupervised `KMeans` (`n_init=15`, `max_iter=300`, `random_state=42`, `scikit-learn 1.9.1`).
- **Scaling:** `StandardScaler` fit **strictly on the chronological training window ONLY** (`scaler.fit(X_train)`), then applied read-only (`scaler.transform(X_test)`) to unseen future test bars.
- **Chronological Split (70% / 30%, zero random shuffling):**
  - **Training Window (`48,892` bars):** `2024-12-06T07:30:00Z` → `2026-04-29T20:00:00Z`
  - **Out-of-Sample Test Window (`20,954` bars):** `2026-04-29T20:15:00Z` → `2026-12-04T05:45:00Z` (`oos_start_bar_index = 49,091`)
- **Persistence & Inference Policy:** Persisted to `data/models/regime/latest_regime_model.joblib` + `latest_regime_model_meta.json`. All `GET /api/regimes/*` endpoints load the persisted artifact only and **never** retrain implicitly; retraining requires explicit `POST /api/regimes/train` or CLI execution.

---

## 3. Multi-K Comparison (`k = 3, 4, 5`)

| `k` | Train Silhouette | OOS Test Silhouette | Davies-Bouldin | Seed Stability ARI | Prefix Refit Centroid Shift | Min OOS Cluster Share | OOS Mean Persistence | OOS Switch Rate |
| :-: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `3` | `0.2198` | `0.2307` | `1.7322` | `0.9987` | `0.0939` | `13.51%` | `16.76 bars` | `5.96%` |
| **`4` (Persisted)** | `0.1671` | `0.1790` | `1.5781` | `0.9982` | `0.1010` | `10.38%` | `2.28 bars` | `43.91%` |
| `5` | `0.1727` | `0.1854` | `1.5594` | `0.9944` | `0.1343` | `5.55%` | `2.31 bars` | `43.36%` |

### Important Diagnostic Finding on `k = 3` vs. `k = 4`
Because `candle_body_ratio` and `candle_wick_ratio` are high-frequency per-candle microstructure features (with `body_ratio + wick_ratio = 1`), increasing `k` from `3` to `4` splits the large low-volatility Sideways cluster into two nearly identical sideways sub-clusters (`Cluster B` and `Cluster C`) differentiated primarily by single-bar body vs. wick proportion. Consequently:
- **`High Volatility — Bearish` (Cluster A)** and **`Bullish Trending` (Cluster D)** remain strongly persistent out-of-sample (`86.71%` self-transition / `7.50` bars average run, and `83.83%` self-transition / `6.19` bars average run).
- **`Sideways / Low Momentum` (Clusters B & C)** alternate rapidly between each other (`~47%` transition probability per bar), reducing overall `k = 4` mean persistence to `2.28` bars vs. `16.76` bars for `k = 3`.
- Users can train and compare `k = 3`, `k = 4`, or `k = 5` directly via `POST /api/regimes/train` or the UI selector; smoothing microstructure ratios over a rolling window is documented as a clean future research iteration.

---

## 4. Evidence-Based Cluster Interpretations (`k = 4`)

Labels are derived strictly from training centroid z-scores and unscaled feature means (never hardcoded to cluster IDs):

| Cluster | Assigned Evidence-Based Label | Train Share | OOS Share | Trend z | Vol z | Confidence | Empirical Feature Evidence |
| :--- | :--- | ---: | ---: | ---: | ---: | :---: | :--- |
| **Cluster A** (`0`) | **High Volatility — Bearish** | `12.42%` | `10.38%` | `-1.373` | `+1.227` | High (`0.989`) | `ATR% = 0.546%`, `RSI = 35.3`, 4H return `-1.41%` |
| **Cluster B** (`1`) | **Sideways / Low Momentum (Cluster B)** | `36.78%` | `40.08%` | `+0.026` | `-0.353` | High (`0.821`) | `ATR% = 0.265%`, `RSI = 49.8`, `ADX = 21.9` |
| **Cluster C** (`2`) | **Sideways / Low Momentum (Cluster C)** | `36.68%` | `38.58%` | `+0.011` | `-0.342` | High (`0.820`) | `ATR% = 0.263%`, `RSI = 49.7`, `ADX = 21.9` |
| **Cluster D** (`3`) | **Bullish Trending** | `14.13%` | `10.95%` | `+1.110` | `+0.729` | High (`0.965`) | `EMA21/50 gap = +0.444%`, `RSI = 65.1`, `ADX = 34.0` |

*Note: K-Means does not produce supervised feature importance; cluster feature tables report standardized centroid z-scores and unscaled feature means.*

---

## 5. Chronological Expanding-Window Validation (Hungarian Centroid Alignment)

Cluster-label switching across chronological refits is resolved via optimal Euclidean assignment (`scipy.optimize.linear_sum_assignment`) in reference standardized feature space:

| Fold | Chronological Training Prefix | Unseen OOS Test Window | OOS Silhouette | Mean Centroid Shift | Label Mapping Applied | ARI vs. Ref | Aligned Exact Match |
| :-: | :--- | :--- | ---: | ---: | :--- | ---: | ---: |
| **1** | `2024-12-06` → `2025-12-05` (`34,923`) | `2025-12-05` → `2026-04-05` (`11,643`) | `0.1527` | `0.1125` | `0→3, 1→0, 2→1, 3→2` | `0.9661` | `98.64%` |
| **2** | `2024-12-06` → `2026-04-05` (`46,566`) | `2026-04-05` → `2026-08-04` (`11,636`) | `0.1871` | `0.0470` | `0→3, 1→2, 2→0, 3→1` | `0.9910` | `99.60%` |
| **3** | `2024-12-06` → `2026-08-04` (`58,202`) | `2026-08-04` → `2026-12-04` (`11,644`) | `0.1638` | `0.1046` | `0→2, 1→1, 2→0, 3→3` | `0.9769` | `99.04%` |
| **Mean** | — | — | **`0.1679`** | **`0.0880`** | Aligned cleanly | **`0.9780`** | **`99.09%`** |

---

## 6. Comparison vs. B7 Rule-Based Regimes (`66,852` Overlap Bars)

- **Adjusted Mutual Information (AMI):** Volatility AMI = `0.1000` (`ARI 0.0706`), Trend AMI = `0.0243` (`ARI 0.0307`).
- **Alignment Structure:**
  - `High Volatility — Bearish` (Cluster A): **`90.46%`** B7 High Volatility, `31.93%` B7 Bearish Trend (vs. `3.47%` B7 Bullish Trend).
  - `Sideways / Low Momentum` (Clusters B & C): **`80.67%` / `80.24%`** B7 Sideways / Choppy and **`63.79%` / `62.91%`** B7 Low Volatility.
  - `Bullish Trending` (Cluster D): **`80.55%`** B7 High Volatility (reflecting volatile 15m upside bursts even during broader 4H chop).

---

## 7. Authoritative B5 Strategy Performance by ML Regime (`scaled_33_33_34`)

Uses unmodified Module B5 independent account streams (`BUY`-only `$10k`, `SELL`-only `$10k`), strictly separating **Full-History Descriptive Attribution** from **Out-of-Sample Test-Window Attribution**:

### A. Out-of-Sample Test Window Only (`2026-04-29` → `2026-12-04`, Unseen by Scaler & K-Means)

| ML Regime | BUY Trades | BUY Win % | BUY Net P&L | BUY PF | BUY Avg R | SELL Trades | SELL Win % | SELL Net P&L | SELL PF | SELL Avg R |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| High Volatility — Bearish | `0` | `0.0%` | `$0.00` | `—` | `0.000` | `10` | `50.0%` | `-$131.79` | `0.468` | `-0.244` |
| Sideways / Low Mom. (B) | `30` | `30.0%` | `-$441.37` | `0.360` | `-0.601` | `38` | `34.2%` | `-$234.95` | `0.679` | `-0.427` |
| Sideways / Low Mom. (C) | `39` | `28.2%` | `-$607.11` | `0.235` | `-0.767` | `54` | `35.2%` | `-$613.53` | `0.434` | `-0.553` |
| Bullish Trending | `3` | `33.3%` | `-$89.26` | `0.004` | `-0.653` | `0` | `0.0%` | `$0.00` | `—` | `0.000` |

### B. Full-History Descriptive Attribution (`235` BUY / `317` SELL — Includes Training Window; NOT Out-of-Sample)

| ML Regime | BUY Trades | BUY Win % | BUY Net P&L | BUY PF | BUY Avg R | SELL Trades | SELL Win % | SELL Net P&L | SELL PF | SELL Avg R |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| High Volatility — Bearish | `0` | `0.0%` | `$0.00` | `—` | `0.000` | `31` | `41.9%` | `-$242.44` | `0.786` | `-0.168` |
| Sideways / Low Mom. (B) | `91` | `29.7%` | `-$1,675.25` | `0.342` | `-0.570` | `116` | `29.3%` | `-$2,070.17` | `0.395` | `-0.592` |
| Sideways / Low Mom. (C) | `135` | `30.4%` | `-$2,220.14` | `0.359` | `-0.628` | `169` | `35.5%` | `-$2,276.84` | `0.490` | `-0.478` |
| Bullish Trending | `9` | `55.6%` | `+$48.16` | `1.194` | `-0.100` | `1` | `0.0%` | `-$75.57` | `0.000` | `-1.165` |

**Key Diagnostic Takeaway:** Even though `Bullish Trending` BUY showed a tiny `+$48.16` (`9` trades) in full-history descriptive attribution, it lost `-$89.26` (`3` trades) in the unseen out-of-sample window — and **every single populated ML regime was net negative out-of-sample** for both BUY and SELL, corroborating Module B7's conclusion that SmartTrend v1.2 lacks positive net expectancy under realistic 15m spot costs.

---

## 8. Tests, Build Results & Reproducibility

### Test & Build Verification
- **Backend `pytest` Suite:** **`60 / 60` passed** (`35.31s`, `0` failures), including `6 / 6` new Module B8 tests in [test_ml_regimes.py](file:///d:/trademind-ai/backend/tests/test_ml_regimes.py) covering causal features, warm-up & NaN handling, strict scaler leakage prevention (25x OOS distortion invariance), Hungarian centroid alignment, model persistence & identical inference, `404`/`400`/`422`/`503` API validation (confirming `GET` never auto-trains), and real Coinbase B5 attribution reconciliation (`235`/`317`/`552`).
- **Frontend Production Build (`npm run build`):** **`vite v6.4.6` passed** (`2,279` modules transformed in `7.32s`, exit code `0`; `dist/index.html 0.96 kB`, `dist/assets/index-Cu3fFJbN.css 43.19 kB`, `dist/assets/index-Bwqsmsnx.js 933.57 kB`).

### Reproducibility Commands
```powershell
# 1. Re-train and persist the exact Coinbase k=4 model (seed=42, 70/30 chronological split)
cd d:\trademind-ai\backend
.\venv\Scripts\python.exe -m ml.regime.train_cli --n-clusters 4 --train-ratio 0.70 --random-state 42

# 2. Run complete backend test suite
.\venv\Scripts\python.exe -m pytest tests -v -o pythonpath=.

# 3. Run frontend production build
cd d:\trademind-ai\frontend
npm run build
```

---

## 9. Known Limitations

1. **Non-Predictive Nature:** Unsupervised clustering describes completed-candle state only and provides zero predictive forecast of future returns.
2. **Spherical K-Means Geometry & Microstructure Noise:** Single-bar `candle_body_ratio` and `candle_wick_ratio` split the sideways state into two rapidly alternating clusters at `k >= 4` (`2.28`-bar mean persistence vs. `16.76` bars at `k = 3`).
3. **Small Sample Counts in Extreme Regimes:** Very few SmartTrend signals occur during `Bullish Trending` (`9` full / `3` OOS) or `High Volatility — Bearish` (`31` full / `10` OOS), preventing statistically significant regime-level conclusions for those tails.
4. **Exchange & Parity Limitations:** Coinbase `BTC-USD` spot data differs from TradingView composite `CRYPTO:BTCUSD`; manual TradingView parity remains `UNVERIFIED`; SELL trades omit borrow/funding carry costs.
