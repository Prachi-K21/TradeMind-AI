# TradeMind AI — Technical Overview

This guide explains how TradeMind AI is designed and built, written at a clear, technically accurate level suitable for a third-year Computer Science & Engineering presentation or technical interview.

---

## 1. Frontend, Backend & Database Architecture

TradeMind AI follows a clean three-tier separation where **React handles UI presentation**, **FastAPI handles computation and APIs**, and **SQLite handles local user/research persistence**:

- **Frontend (`frontend/`)**: Built with **React 19, Vite 6, Tailwind CSS v4, React Router v7, and Recharts v3**.
  - All 11 routes (6 primary workspace pages + 5 advanced research tools) are code-split using `React.lazy()` and `Suspense` inside [`frontend/src/App.jsx`](../../frontend/src/App.jsx), wrapped in a `RouteErrorBoundary`. This reduced the initial JavaScript bundle from ~1 MB to `~305 kB` (`~95.6 kB` gzip).
  - All API calls flow through a single client module ([`frontend/src/services/api.js`](../../frontend/src/services/api.js)) with `AbortController` timeouts and HTTP 429 `Retry-After` parsing.
  - Shared display formatters (`fmtUsd`, `fmtPct`, `fmtNum`, `fmtUtc`) live in [`frontend/src/utils/formatters.js`](../../frontend/src/utils/formatters.js), while component-specific formatters remain isolated.
  - The frontend contains **zero API keys** and performs **no independent financial backtest math**.
- **Backend (`backend/`)**: Built with **FastAPI, Uvicorn, Pydantic v2, Pandas, NumPy, and scikit-learn**.
  - Exposes **29 REST endpoints** across 6 routers (`health`, `signals`, `diagnostics`, `regimes`, `research`, `assistant`) plus `/`.
  - Clean layered design: `routes/` (HTTP + schema validation) → `services/` (caching & orchestration) → domain packages (`data/`, `backtesting/`, `ml/regime/`, `research/`, `assistant/`).
- **Database (`backend/trademind.db`)**: Local **SQLite 3** managed in [`backend/research/database.py`](../../backend/research/database.py).
  - Enables `PRAGMA foreign_keys = ON` and `PRAGMA journal_mode = WAL` on every connection.
  - Uses parameterized SQL queries only (preventing SQL injection) and idempotent versioned migrations tracked in `schema_migrations`.
  - Stores three domain tables: `journal_entries` (notes with optional `signal_id`, `symbol`, `direction`, JSON `tags`), `conversations`, and `conversation_messages` (linked via `FOREIGN KEY ... ON DELETE CASCADE` and storing JSON `evidence_metadata`).

---

## 2. Historical Data Pipeline (Module B1)

- **Source**: Public Coinbase Advanced Trade REST API (`COINBASE:BTC-USD` spot, `FIFTEEN_MINUTE` = 900-second closed candles in UTC).
- **Downloader & Validator**: [`backend/data/downloader.py`](../../backend/data/downloader.py) paginates historical windows with retry/backoff, and [`backend/data/validator.py`](../../backend/data/validator.py) checks column schema, UTC alignment, chronological ordering, duplicates, finite positive OHLCV bounds, high/low consistency, and missing-candle gaps.
- **Audited Dataset**: `70,045` closed candles spanning `2024-12-04T05:45:00Z` to `2026-12-04T05:45:00Z` (`730.0` days). It contains **3 real exchange gap events totaling 36 missing candles** (largest: 23 candles / 345 minutes on `2025-10-25`). Gaps are explicitly logged in `COINBASE_BTCUSD_15m.meta.json` and are **never forward-filled or fabricated**.
- **Honest Feed Boundary**: This is a **static historical snapshot**, not a live market stream. Gold, Nifty 50, Bank Nifty, and Coal are listed in `assets.js` as `Not Connected` (future scope).

---

## 3. Signal Generation & Historical Inspection (Modules B2 & B6)

- **Multi-Timeframe Causal Replay** ([`backend/backtesting/indicators.py`](../../backend/backtesting/indicators.py), [`signal_engine.py`](../../backend/backtesting/signal_engine.py)):
  - Replicates the rules of the standalone TradingView Pine Script v6 indicator ([`tradingview/indicators/TradeMind_SmartTrend_v1.pine`](../../tradingview/indicators/TradeMind_SmartTrend_v1.pine)).
  - Aligns **15M** entry triggers (EMA 9/21 crossover, RSI 14, MACD 12/26/9) with **1H** (EMA 21/50) and **4H** (EMA 50/200) trends using **only already-closed higher-timeframe bars** (strictly causal resampling—zero future candle leakage).
  - Requires `3,193` warm-up bars for 4H EMA 200 readiness, leaving `66,852` evaluated bars from `2025-01-06T12:00:00Z` to `2026-12-04T05:45:00Z`.
  - Computes ATR(14)-based stop-loss (`1.5 × ATR`) and `1R / 2R / 3R` targets (`T1`, `T2`, `T3`), with a 32-bar setup expiry and 2-bar cooldown.
  - Produces **553 total setups** (`235` BUY, `318` SELL; `552` completed, `1` SELL open at dataset end).
- **Exact Timestamp Inspector (B6)**: [`backend/backtesting/inspector.py`](../../backend/backtesting/inspector.py) powers `GET /api/signals/historical`. It checks the exact UTC candle timestamp without ever snapping to the nearest signal or crossing missing-bar gaps, returning explicit `NO_SIGNAL` when no setup fired on that candle.
- **Parity Status**: TradingView-vs-Python parity on `COINBASE:BTCUSD` remains **`UNVERIFIED`**; 20 stratified samples (10 BUY, 10 SELL) are prepared for manual verification in `/signal-inspector`.

---

## 4. Backtesting Methodology & Accounting Corrections (Modules B5 & B7)

TradeMind AI separates **Layer 1 (signal lifecycle)** from **Layer 2 (capital execution)** inside [`backend/backtesting/engine.py`](../../backend/backtesting/engine.py):

- **Execution Rules**:
  - Entries execute at the **next bar's open (`next_open`)**, never retroactively at the signal bar close.
  - Fees (`0.06%` per side) and slippage (`2 bps` base + `5 bps` extra on stop-loss exits) are modeled explicitly, with gap-aware stop execution and conservative SL-first ordering on 4 ambiguous same-candle bars (`0.72%`).
- **Four Verified B5 Accounting Corrections**:
  1. **Independent Directional Accounts**: BUY-only, SELL-only, and Combined each start with their own `$10,000` account compounding only their own realized trades.
  2. **Strict 1× Spot Notional Cap**: Position size is capped so `position_notional + entry_fee <= available_equity` (no implicit leverage; 539/552 trades are cap-bound, reducing mean actual risk from `1.0%` configured to `0.448%`).
  3. **Bankruptcy Equity Floor**: Stops opening new trades cleanly if equity reaches `<= $0.00`.
  4. **Missing-Bar Stale Entry Cancellation**: Cancels a pending entry with an explicit audit record if the next expected 15m candle is missing.
- **Authoritative Results (`scaled_33_33_34`, 552 closed trades)**:
  - **Baseline (after costs)**: Combined `-67.18%` (`-$6,717.51`, PF `0.4508`, Max DD `68.34%`); BUY-only `-38.47%`; SELL-only `-46.65%`.
  - **Zero-Cost**: Combined `-6.78%` (`-$678.05`, PF `0.9448`, Max DD `12.89%`); BUY-only `-3.89%`; SELL-only `-3.00%`.
- **Diagnostics Lab (B7)**: [`backend/backtesting/diagnostics.py`](../../backend/backtesting/diagnostics.py) extends B5 with monthly/yearly breakdowns (including zero-trade months), drawdown curves, cost-sensitivity scenarios, causal rule-based market regimes, outlier/concentration diagnostics, and chronological stability windows.

---

## 5. ML Market Regime Classification (Module B8.1)

- **Purpose**: Unsupervised **descriptive** clustering of completed 15m market conditions (NOT a price-prediction model or trading signal).
- **Feature Engineering** ([`backend/ml/regime/features.py`](../../backend/ml/regime/features.py)): **11 strictly causal features** (`ema_9_21/21_50/50_200_gap_pct`, `rsi_14`, `macd_hist_pct`, `atr_14_pct`, `realized_vol_20_pct`, `rolling_return_16_pct`, `candle_body_ratio_sma_8`, `volume_change_20_log`, `adx_14`; 199 warm-up bars, 69,846 valid bars). Module B8.1 removed redundant collinear `candle_wick_ratio` and smoothed noisy single-bar `candle_body_ratio` into an 8-bar causal SMA.
- **Leakage Controls** ([`backend/ml/regime/model.py`](../../backend/ml/regime/model.py)):
  - Strictly chronological **70% training (`48,892` bars)** / **30% evaluation (`20,954` bars)** split—never random train/test splitting.
  - `StandardScaler` is fit **only on the training window** and then transforms evaluation bars.
  - Stability is tested via 3 non-overlapping expanding-window refits compared against an earlier `[0..40%]` anchor using **Hungarian optimal centroid alignment** (`scipy.optimize.linear_sum_assignment`), achieving `0.9331` mean ARI and `97.90%` aligned reproducibility.
- **Model Selection & Honest Holdout Limitation**: Multi-criteria scoring across `k ∈ {3, 4, 5}` (silhouette, Davies-Bouldin, balance, self-transition, persistence, seed stability) chose **`k = 3`** (`0.8696` vs. `0.8373` for `k = 4`; evaluation silhouette `0.2526`, persistence `16.74` bars). Because the 30% evaluation split contributed to selecting `k`, **it is NOT an independent final holdout**—a limitation explicitly flagged in the UI.
- **Persistence**: Versioned under `data/models/regime/v8_1/` (`latest_regime_model_v8_1.joblib` + `_meta.json`), isolated from legacy B8 artifacts with strict version checking in `regime_repository.py`.

---

## 6. Gemini Grounding & Evidence Metadata (Modules B9.1 & B9.2)

- **Architecture**: [`backend/assistant/service.py`](../../backend/assistant/service.py) orchestrates grounded Q&A through [`grounding.py`](../../backend/assistant/grounding.py) and [`gemini_client.py`](../../backend/assistant/gemini_client.py) using Google's official `google-genai` SDK (`gemini-3.5-flash-lite`).
- **Python as Source of Truth**: Before Gemini sees a question, `build_grounded_evidence()` retrieves verified local B9.1 data (overview, explicit/recent `ST-xxxx` signals, B5 baseline & zero-cost metrics, B7 diagnostic highlights, B8.1 latest regime, and relevant SQLite journal entries). The system prompt forbids inventing or recalculating numbers.
- **Prompt-Injection Defense**: Retrieved JSON payloads and user-authored journal notes are wrapped in `<UNTRUSTED_RESEARCH_DATA>` and `<UNTRUSTED_JOURNAL_ENTRIES>` XML delimiters with explicit instructions to treat them as passive data only.
- **Stateless API Mode (`store=False`)**: Calls `client.aio.interactions.create(..., store=False)` (with stateless `generate_content` fallback) so conversation history stays in local SQLite (`ASSISTANT_MAX_HISTORY_MESSAGES=12`). *Important distinction: `store=False` disables Gemini server-side interaction storage for that call, which is **not** formal Zero Data Retention (ZDR) certification.*
- **Evidence Metadata**: Every persisted assistant turn stores structured provenance (`model_used`, `data_feed_type`, `latest_candle_utc`, `sources_consulted`, `unavailable_sources`, `signal_ids_referenced`, `journal_entry_ids_referenced`, `limitations`) rendered in the expandable `EvidencePanel`.

---

## 7. Single-Flight Caching & Rate Limiting

- **Per-Key Single-Flight Cache** ([`backend/app/services/single_flight.py`](../../backend/app/services/single_flight.py)):
  - Expensive cold-start computations (B7 diagnostics bundle and B8.1 regime state) previously risked duplicate parallel runs when multiple browser requests arrived simultaneously on startup.
  - `SingleFlightCache` uses a short-lived coordinator lock and per-key `threading.Event` latches so **only one thread computes per cache key** while concurrent callers wait and share the completed result.
  - Different keys do not block each other, failed computations release waiters without poisoning the cache (next request retries cleanly), and file-mtime fingerprinting invalidates stale entries automatically.
- **Sliding-Window Rate Limiter** ([`backend/assistant/rate_limiter.py`](../../backend/assistant/rate_limiter.py)):
  - Protects `POST /api/assistant/chat` (the only endpoint consuming paid Gemini quota) using a thread-safe per-IP `deque` sliding window (default **`10` requests per `60` seconds**).
  - Identifies callers strictly via `Request.client.host` (never blindly trusting spoofable `X-Forwarded-For` headers).
  - Validation failures do not consume quota; rejected excess requests return HTTP `429` with an exact `Retry-After` header exposed via CORS, without calling Gemini or writing duplicate SQLite messages.

---

## 8. Security Boundaries & Current Limitations

- **Hardened Today**:
  - `GEMINI_API_KEY` loaded strictly from gitignored `backend/.env` (`repr=False`), never exposed to React, logs, or responses.
  - Hardened CORS in `config.py` and `main.py`: explicit `CORS_ORIGINS`, wildcards `*` rejected, `allow_credentials=False`, explicit `allow_headers`, fail-closed (`[]`) outside development, `Retry-After` exposed.
  - Parameterized SQLite queries, bounded chat history/message lengths, safe JSON exception handlers without stack traces, and frontend confirmation modal on model training.
- **Not Yet Implemented (Blocks Public Deployment)**:
  - **No user authentication, authorization, or per-user ownership** on SQLite journal entries or AI conversations.
  - **No server-side auth or rate limit on `POST /api/regimes/train`** (overwrite guard is frontend-only).
  - **In-memory process-local rate limiting** (resets on restart; single-worker local scope only).
  - **No HTTPS/reverse-proxy config, CI pipeline, or automated frontend tests**.
