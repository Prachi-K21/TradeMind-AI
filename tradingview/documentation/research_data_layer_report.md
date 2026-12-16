# TradeMind AI — Module B9.1: Research Data Layer Report

> **Scope:** Unified, validated, provenance-tagged Research Data Layer establishing the foundation for a future Gemini-powered AI Trading Journal & Research Assistant (Module B9.2).
> **Research & Educational Notice:** TradeMind AI is strictly a research and educational platform. It is **not** an automated trading or brokerage system, does **not** fabricate historical records, and never presents unsupervised B8.1 market regimes as predictive BUY/SELL signals.

---

## 1. Architecture Overview

Module B9.1 introduces a dedicated `backend/research/` package structured around clean repository boundaries that **reuse existing verified modules (B5, B6, B7, B8.1)** without duplicating indicator math, backtesting simulations, or ML training logic:

```
backend/research/
├── __init__.py                 # Public facade export (ResearchDataService)
├── schemas.py                  # Pydantic v2 request/response & provenance schemas
├── database.py                 # SQLite connection manager + idempotent migrations
├── signal_repository.py        # Reuses B6 HistoricalSignalIndexStore & validation
├── performance_repository.py   # Reads unmodified B5 JSONs + B7 diagnostics + B8.1 attribution
├── regime_repository.py        # Strictly reads B8.1 v8_1 artifacts (zero fallback to B8)
├── journal_repository.py       # Parameterized SQLite CRUD for journal & conversations
├── context_builder.py          # Unified build_research_context(signal_id) for B9.2 grounding
└── data_service.py             # Facade orchestrating overview & repository operations
```

### Existing Modules Reused (Never Duplicated or Overwritten)
- **Module B1 / B6 (`backend/app/services/historical_signal_service.py`):** Reuses `_STORE.get_index()`, `lookup_historical_signal_in_index()`, `normalize_symbol()`, `normalize_timeframe()`, and `parse_strict_utc_iso_timestamp()`.
- **Module B5 (`data/processed/b5_corrected/`):** Reads persisted baseline cost-adjusted (`scaled_33_33_34`, `t1_full`, `t2_full`) and zero-cost (`zero_cost/smarttrend_backtest_scaled_33_33_34.json`) JSON artifacts verbatim without recalculating or overwriting them.
- **Module B7 (`backend/app/services/diagnostics_service.py`):** Reuses cached `get_diagnostics_bundle()` for cost-sensitivity, stability, and trade-concentration highlights.
- **Module B8.1 (`backend/app/services/regime_service.py`, `backend/ml/regime/persistence.py`):** Reuses cached inference strictly against `data/models/regime/v8_1/latest_regime_model_v8_1.joblib` with explicit `model_version == "B8.1"` enforcement and **zero silent fallback** to legacy B8 (`data/models/regime/`).
- **Database Configuration (`backend/app/core/config.py`):** Reuses existing `Settings.database_url` (`sqlite:///./trademind.db`, resolved under `backend/trademind.db`).

---

## 2. Files Created & Modified

### New Backend Files
- `backend/research/__init__.py`
- `backend/research/schemas.py`
- `backend/research/database.py`
- `backend/research/signal_repository.py`
- `backend/research/performance_repository.py`
- `backend/research/regime_repository.py`
- `backend/research/journal_repository.py`
- `backend/research/context_builder.py`
- `backend/research/data_service.py`
- `backend/app/routes/research.py`
- `backend/tests/test_research_data_layer.py`

### Modified Backend Files
- `backend/app/main.py` — Registered `research_router` under `/api/research` and applied `jsonable_encoder` in the global 422 `RequestValidationError` handler so Pydantic v2 custom validator `ValueError` contexts serialize cleanly.

### New & Modified Frontend Files
- `frontend/src/pages/ResearchWorkspacePage.jsx` *(created)* — Six-section dark fintech Research Workspace (Research Overview, Historical Signal Search + Unified Context Inspector, B5 Performance Summary, Current B8.1 Market Regime, SQLite Research Journal CRUD, and B9.2-ready Conversation History shell).
- `frontend/src/services/api.js` *(modified)* — Added `/api/research/*` GET/POST/PUT/DELETE helpers.
- `frontend/src/config/navigation.js` *(modified)* — Added **Research** (`Module B9.1`, `/research`) to primary sidebar navigation.
- `frontend/src/App.jsx` *(modified)* — Registered `/research` route pointing to `ResearchWorkspacePage`.

### Protected Modules Confirmed Untouched
- `tradingview/indicators/TradeMind_SmartTrend_v1.pine`
- `backend/backtesting/` (`signal_engine.py`, `indicators.py`, `engine.py`, `metrics.py`, `diagnostics.py`)
- `data/processed/` and `data/processed/b5_corrected/`
- `data/models/regime/` (legacy B8) and `data/models/regime/v8_1/` (B8.1 `k=3`)
- All prior documentation reports (`ml_market_regime_report.md`, `b8_independent_audit.md`, `b8_1_correction_report.md`, `b8_1_final_validation_audit.md`, `strategy_robustness_report.md`).

---

## 3. SQLite Database Schema & Migrations

**Database file:** Resolved from `DATABASE_URL` (`sqlite:///./trademind.db` → `backend/trademind.db`).  
**Safety guarantees:** `PRAGMA foreign_keys = ON`, WAL journal mode, strictly parameterized queries, idempotent non-destructive migrations tracked in `schema_migrations`, zero API keys stored, zero fabricated sample records pre-seeded.

### Migration `v1` (`b9_1_create_journal_and_conversations`)

1. **`journal_entries`**
   - Columns: `id` (PK), `title`, `content`, `signal_id` (nullable), `symbol`, `direction`, `tags` (JSON array string), `created_at` (UTC ISO-8601), `updated_at` (UTC ISO-8601).
   - Indexes: `idx_journal_entries_signal_id (signal_id)`, `idx_journal_entries_symbol_created (symbol, created_at DESC)`, `idx_journal_entries_direction (direction)`.
2. **`conversations`**
   - Columns: `id` (PK), `title`, `created_at` (UTC ISO-8601), `updated_at` (UTC ISO-8601).
   - Index: `idx_conversations_updated_at (updated_at DESC)`.
3. **`conversation_messages`**
   - Columns: `id` (PK), `conversation_id` (FK → `conversations(id)` `ON DELETE CASCADE`), `role` (`CHECK(role IN ('user', 'assistant', 'system'))`), `content`, `created_at` (UTC ISO-8601), `evidence_metadata` (nullable JSON string).
   - Index: `idx_conversation_messages_conv_created (conversation_id, created_at ASC, id ASC)`.
4. **`schema_migrations`**
   - Columns: `version` (PK), `name`, `applied_at` (UTC ISO-8601).

---

## 4. API Endpoints (`/api/research/*`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/research/overview` | Unified health status across B1/B6, B5/B7, B8.1, SQLite; signal counts, B5 headline, current B8.1 regime, journal/conversation stats. |
| `GET` | `/api/research/signals` | Paginated historical SmartTrend v1.2 signals (`symbol`, `timeframe`, `direction`, `start_utc`, `end_utc`, `search`, `order`, `limit`, `offset`). |
| `GET` | `/api/research/signals/{signal_id}` | Exact historical signal + indicators (`ST-0001` or integer alias). Returns `400` on malformed ID/feed, `404` if absent. |
| `GET` | `/api/research/performance` | Persisted B5 BUY/SELL/Combined metrics (explicitly separating `baseline_cost_adjusted` vs. `zero_cost`), optional B7 diagnostics & B8.1 attribution. |
| `GET` | `/api/research/regimes/current` | Current completed-candle B8.1 regime (`trend_classification`, `volatility_classification`, confidence, metadata). Reports `available: false` if B8.1 missing — never falls back to B8. |
| `GET` | `/api/research/context/{signal_id}` | Unified `build_research_context(signal_id)` combining signal, causal indicators, contemporaneous B8.1 regime at `signal.bar_index`, B5 evidence, linked journal entries, cross-source alignment status, and limitations. |
| `POST` | `/api/research/journal` | Create SQLite research journal entry (`201 Created`). |
| `GET` | `/api/research/journal` | List/filter paginated journal entries (`signal_id`, `symbol`, `direction`, `tag`, `search`, `limit`, `offset`). |
| `GET` | `/api/research/journal/{entry_id}` | Retrieve journal entry by ID (`404` if missing). |
| `PUT` | `/api/research/journal/{entry_id}` | Update journal entry (`404` if missing). |
| `DELETE` | `/api/research/journal/{entry_id}` | Delete journal entry (`404` if missing). |
| `POST` | `/api/research/conversations` | Create SQLite conversation thread with optional `initial_message` + `evidence_metadata` (`201 Created`). |
| `GET` | `/api/research/conversations` | List persisted conversations with message counts and pagination. |
| `GET` | `/api/research/conversations/{conversation_id}` | Retrieve conversation thread with chronologically ordered messages. |
| `POST` | `/api/research/conversations/{conversation_id}/messages` | Append a persisted message with optional `evidence_metadata` (`201 Created`). |

---

## 5. Connected Data Sources & Provenance

- **Historical OHLCV & Signals:** `data/raw/COINBASE_BTCUSD_15m.csv` (`70,045` bars, `COINBASE:BTC-USD`, `15m`) replayed via B6 (`553` total signals: `235` BUY / `318` SELL; `verification_status = "UNVERIFIED"`).
- **Authoritative Backtests (Read-Only):**
  - Baseline cost-adjusted: `data/processed/b5_corrected/smarttrend_backtest_scaled_33_33_34.json` (`Combined -67.18%`, `BUY-only -38.47%`, `SELL-only -46.65%`, `552` completed trades), plus `t1_full` and `t2_full`.
  - Zero-cost: `data/processed/b5_corrected/zero_cost/smarttrend_backtest_scaled_33_33_34.json` (`Combined -6.78%`). Profiles without a persisted zero-cost artifact (`t1_full`, `t2_full`) return `zero_cost: null` with an explicit availability note.
- **ML Market Regimes (Strict B8.1):** `data/models/regime/v8_1/latest_regime_model_v8_1.joblib` (`model_version = "B8.1"`, `feature_set_version = "b8_1_causal_v2"`, `K = 3`, `11` causal features).
- **SQLite Persistence:** `backend/trademind.db` (zero synthetic records pre-populated).

---

## 6. Verification Results

- **Backend Automated Tests (`pytest -v`):** **70 passed, 0 failed** (all 64 existing tests across B1–B8.1 + 6 comprehensive Module B9.1 tests in `backend/tests/test_research_data_layer.py`).
- **Frontend Production Build (`npm run build`):** **Passed** (`vite v6.4.6`, `2,280` modules transformed, `0` errors).
- **Live API Smoke Verification:** Verified `GET /api/research/overview`, `/signals`, `/signals/ST-0001`, `/performance`, `/regimes/current`, `/context/ST-0001`, `/journal`, and `/conversations` against http://127.0.0.1:8000 returning `200 OK` with live B5 (`-67.18%` / `-6.78%`), B6 (`553` signals), B8.1 (`K=3`, `Bearish Trending · High Volatility`), and clean `0`-entry SQLite state.

---

## 7. Known Limitations

1. **Single Feed & Unverified Parity:** Only `COINBASE:BTCUSD` (`15m`) is connected; requesting other symbols/timeframes returns HTTP `400` rather than silently substituting feeds. Manual TradingView parity remains `UNVERIFIED`.
2. **B8.1 OOS Attribution Caveat:** Per `b8_1_final_validation_audit.md`, B8.1's 30% chronological test split was used in `select_optimal_k()`, so B8.1 OOS attribution is explicitly disclosed as descriptive attribution rather than an independent holdout evaluation.
3. **Zero-Cost Artifact Coverage:** Persisted zero-cost B5 JSON exists only for `scaled_33_33_34`; `t1_full` and `t2_full` transparently report `zero_cost: null` without recalculating.
4. **No Gemini Chat Generation Yet:** Interactive Gemini AI responses and prompt orchestration are intentionally deferred to Module B9.2.

---

## 8. Running Locally

```powershell
# 1. Start FastAPI backend (port 8000)
cd d:\trademind-ai\backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Start React + Vite frontend (port 5173)
cd d:\trademind-ai\frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open http://127.0.0.1:5173/research in your browser or inspect OpenAPI docs at http://127.0.0.1:8000/docs.
