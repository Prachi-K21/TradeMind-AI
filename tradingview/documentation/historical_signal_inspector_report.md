# TradeMind AI — Module B6: Historical Signal Inspector Report

**Date:** 2026-12-05  
**Project:** `d:\trademind-ai`  
**Input Dataset:** [COINBASE_BTCUSD_15m.csv](file:///d:/trademind-ai/data/raw/COINBASE_BTCUSD_15m.csv) (`COINBASE:BTC-USD`, 15-minute spot OHLCV, `70,045` closed candles)  
**Parity Sample Source:** [smarttrend_parity_sample.json](file:///d:/trademind-ai/data/processed/smarttrend_parity_sample.json) (`20` stratified signals — all `UNVERIFIED`)  
**Status:** **Completed & Verified (`48/48` backend pytest passed, Vite production build succeeded)**

---

## 1. Objective & Scope

Module B6 adds a read-only **Historical Signal Inspector** across the FastAPI backend and React + Vite dashboard so users can inspect exact UTC-timestamp Python-generated TradeMind SmartTrend v1.2 signals and manually compare them against TradingView chart observations — without depending on TradingView's live dashboard selection behavior.

### Data Integrity & Invariance Guarantees
- **Pine Script indicator untouched:** [TradeMind_SmartTrend_v1.pine](file:///d:/trademind-ai/tradingview/indicators/TradeMind_SmartTrend_v1.pine) was **not** modified in Module B6.
- **Signal & backtesting engines untouched:** [signal_engine.py](file:///d:/trademind-ai/backend/backtesting/signal_engine.py), [indicators.py](file:///d:/trademind-ai/backend/backtesting/indicators.py), [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py), and [metrics.py](file:///d:/trademind-ai/backend/backtesting/metrics.py) were **not** modified.
- **B2 and B5 results untouched:** All original Module B2 baseline JSONs in `data/processed/` and corrected Module B5 JSONs in `data/processed/b5_corrected/` remain completely unchanged.
- **No strategy optimization:** No thresholds, EMA periods, SL/TP multiples, or filters were tuned.

---

## 2. Backend API Implementation

### Files Added / Updated
- [backend/app/schemas/signals.py](file:///d:/trademind-ai/backend/app/schemas/signals.py) — Typed Pydantic v2 models (`HistoricalSignalResponse`, `HistoricalTrends`, `HistoricalIndicators`, `SourceDatasetInfo`, `ParitySamplesResponse`).
- [backend/app/services/historical_signal_service.py](file:///d:/trademind-ai/backend/app/services/historical_signal_service.py) — Thread-safe causal index store (`HistoricalSignalIndexStore`), strict UTC ISO 8601 validator, symbol/timeframe validator, and exact-timestamp lookup (`get_historical_signal`, `get_parity_samples`).
- [backend/app/routes/signals.py](file:///d:/trademind-ai/backend/app/routes/signals.py) — FastAPI read-only endpoints.
- [backend/app/main.py](file:///d:/trademind-ai/backend/app/main.py) — Mounted `signals_router` alongside existing health/root routes.

### Endpoint 1: `GET /api/signals/historical`
- **Query Parameters:**
  - `symbol` (optional, default `COINBASE:BTCUSD`; accepts `COINBASE:BTCUSD` / `COINBASE:BTC-USD`; rejects unsupported feeds like `CRYPTO:BTCUSD` with HTTP `400` rather than silently substituting another venue).
  - `timeframe` (optional, default `15m`; rejects unsupported timeframes with HTTP `400`).
  - `timestamp` (required, strict UTC ISO 8601 such as `2025-01-18T11:45:00Z`; malformed strings return HTTP `400`; missing parameter returns HTTP `422`).
- **Exact Matching & Causal Design:**
  - Replays the dataset via unmodified `replay_smarttrend_signals()` and strictly causal indicator calculations (`ema_series`, `rsi_series`, `macd_series`, `atr_series`, closed `[1]` `1H`/`4H` alignment), cached per `(csv_path, mtime, file_size)` for millisecond lookups.
  - Matches **strictly** on exact `15m` candle open timestamp (`ts_to_idx.get(target_sec)`). Off-grid timestamps (e.g., `:07`), non-signal candles, missing-candle maintenance gaps, and out-of-range timestamps return an explicit `status: "NO_SIGNAL"` response — **never** substituting the nearest signal or fabricating missing bars.
  - Missing dataset CSV on disk returns HTTP `503` with a structured JSON `ErrorResponse`.
- **Fields Returned:**
  - `mode: "HISTORICAL_INSPECTION"`, `is_live_status: false`, `status` (`"SIGNAL_FOUND"` or `"NO_SIGNAL"`), `reason`
  - `symbol`, `timeframe`, `requested_timestamp_utc`, `candle_found`, `signal_timestamp_utc`, `candle_close_utc`, `bar_index`, `setup_id`
  - `direction` (`"BUY"`, `"SELL"`, or `null`), `entry`, `stop_loss`, `t1`, `t2`, `t3`, `risk_dist`
  - `trends` (`trend_15m`, `trend_1h`, `trend_4h`)
  - `indicators` (`rsi_14`, `macd_line`, `macd_signal`, `macd_hist`, `macd_status`, `atr_14`)
  - `source_dataset` (provenance, coverage dates, warmup date, gap/missing bar counts, `is_exact_tradingview_crypto_btcusd: false`)
  - `data_limitations` (explicit list of dataset and methodological disclaimers)
  - `verification_status: "UNVERIFIED"` (never automatically verified)

### Endpoint 2: `GET /api/signals/parity-samples`
- Read-only helper returning `source_dataset` coverage metadata plus the `20` stratified Module B3 parity sample timestamps from [smarttrend_parity_sample.json](file:///d:/trademind-ai/data/processed/smarttrend_parity_sample.json), all explicitly tagged `parity_status: "UNVERIFIED"`.

---

## 3. Frontend Implementation & Manual Verification Mode

### Files Added / Updated
- [frontend/src/pages/HistoricalSignalInspectorPage.jsx](file:///d:/trademind-ai/frontend/src/pages/HistoricalSignalInspectorPage.jsx) — Dedicated Module B6 inspector & manual TradingView verification workspace.
- [frontend/src/services/api.js](file:///d:/trademind-ai/frontend/src/services/api.js) — Added `fetchHistoricalSignal()`, `fetchParitySamples()`, and backend JSON `detail` extraction on HTTP errors.
- [frontend/src/config/navigation.js](file:///d:/trademind-ai/frontend/src/config/navigation.js) — Added **Signal Inspector** (`/signal-inspector`) to sidebar navigation.
- [frontend/src/App.jsx](file:///d:/trademind-ai/frontend/src/App.jsx) — Registered `<Route path="/signal-inspector" element={<HistoricalSignalInspectorPage />} />`.

### UI Capabilities
1. **Lookup Controls:** Read-only symbol/timeframe display (`COINBASE:BTCUSD · 15m`), UTC date picker, UTC time input, Search button, loading state, structured error banner, and optional quick-load buttons for the 20 stratified `UNVERIFIED` sample timestamps.
2. **Historical Result Display:** Clearly badged `Historical Replay · Not Live` and `TV Parity: UNVERIFIED`; renders `BUY SIGNAL`, `SELL SIGNAL`, or `NO SIGNAL`, trade levels (`Entry`, `SL`, `T1`, `T2`, `T3`), `15M`/`1H`/`4H` trend badges, `RSI(14)`, `MACD`, `ATR(14)`, and full source dataset & data limitations disclosure.
3. **Manual TradingView Verification Mode:**
   - Side-by-side table showing Python values next to manual input fields for TradingView `Direction`, `Entry`, `Stop Loss`, `T1`, `T2`, and `T3`.
   - Computes absolute (`TV − Py`) and percentage (`%`) differences live for every price level.
   - **Strict Human-Only Verdict:** Defaults every inspection to **`UNVERIFIED`**; requires explicit human selection of **`UNVERIFIED`**, **`MATCH`**, or **`MISMATCH`** before recording. Never auto-marks any signal as verified even when entered deltas are `0.00`.
   - Persists recorded manual verification logs in browser `localStorage` with one-click CSV export (`smarttrend_manual_verification_log.csv`).

---

## 4. Test & Build Results

### Backend `pytest` Suite (`48 / 48` Passed in `13.86s`)
Executed:
`d:\trademind-ai\backend\venv\Scripts\python.exe -m pytest d:\trademind-ai\backend\tests -v -o pythonpath=d:\trademind-ai\backend`

| Test File | Passed | Coverage Highlights |
| --- | :---: | --- |
| [test_historical_signal_api.py](file:///d:/trademind-ai/backend/tests/test_historical_signal_api.py) | `6 / 6` | Exact timestamp lookup & no nearest-signal snapping (`+7m` returns `NO_SIGNAL`); BUY and SELL signal payloads; non-trigger bar `NO_SIGNAL` with real indicators; invalid timestamp (`400`/`422`), unsupported symbol `CRYPTO:BTCUSD` (`400`), unsupported timeframe (`400`); missing historical data (maintenance gap, out-of-range, missing CSV `503`); zero future-data leakage proof under 80% post-signal crash mutation; real Coinbase BUY `#9`, SELL `#1`, and `/api/signals/parity-samples` verification. |
| [test_historical_inspection.py](file:///d:/trademind-ai/backend/tests/test_historical_inspection.py) | `7 / 7` | Pine Script v6 static structural audit + Python CLI historical inspector tests. |
| [test_backtesting.py](file:///d:/trademind-ai/backend/tests/test_backtesting.py) | `16 / 16` | Layer 1 signal replay, Layer 2 execution, B4 audit scenarios, and all 4 B5 accounting correction tests. |
| [test_data_validator.py](file:///d:/trademind-ai/backend/tests/test_data_validator.py) | `11 / 11` | Coinbase downloader pagination, retries, deduplication, provenance, and gap/spike validation. |
| [test_health.py](file:///d:/trademind-ai/backend/tests/test_health.py) | `8 / 8` | FastAPI health/root routes, CORS, OpenAPI docs, and structured error handlers. |

### Frontend Production Build (`vite build` — Passed)
Executed `npm run build` in `d:\trademind-ai\frontend`:
- **Result:** `✓ 2278 modules transformed`, `✓ built in 9.34s`, exit code `0`.
- **Output Bundles:**
  - `dist/index.html` — `0.96 kB` (`gzip: 0.53 kB`)
  - `dist/assets/index-PQvTZF9b.css` — `41.15 kB` (`gzip: 7.17 kB`)
  - `dist/assets/index-1Qj3QXnt.js` — `813.59 kB` (`gzip: 237.64 kB`)

---

## 5. Known Limitations

1. **Exchange Feed Difference:** Local historical data is Coinbase spot `BTC-USD` (`COINBASE:BTC-USD`), **not** TradingView's composite `CRYPTO:BTCUSD` feed. Requests for `CRYPTO:BTCUSD` are intentionally rejected (`HTTP 400`) rather than silently substituted.
2. **Manual Parity Still Pending:** All 20 stratified parity sample signals remain `UNVERIFIED` until manually inspected on TradingView (`COINBASE:BTCUSD`, `15m`).
3. **Real Exchange Gaps & Warm-Up:** The Coinbase dataset contains `3` maintenance gaps (`36` missing `15m` candles) and a `3,193`-bar `4H EMA200` warm-up window (`2024-12-04T05:45:00Z` → `2025-01-06T11:45:00Z`). Lookups during gaps or warm-up return `NO_SIGNAL` with zero fabricated data.
4. **Client-Side Verification Persistence:** Manual TradingView verification entries are stored locally in the user's browser (`localStorage`) with CSV export; no backend database write endpoint was added so the API remains strictly read-only.
5. **Single-Bundle Size Notice:** Vite emits a standard >500 kB chunk-size advisory for the combined Recharts + React bundle (`813.59 kB` raw / `237.64 kB` gzipped), which is non-blocking and pre-existing from Module A/Day 1.
6. **Live UI Interaction Not Browser-Tested Here:** Backend API endpoints were fully tested via FastAPI `TestClient` and frontend bundling passed via `vite build`; live click-through in a running browser requires starting both `uvicorn` and `vite dev`.
