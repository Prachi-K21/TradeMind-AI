# TradeMind AI — System Architecture

This document describes the **actual implemented architecture** of TradeMind AI across Modules B1 through B9.2 and Stage 4 quality/security hardening. Planned or unimplemented capabilities (such as live feeds, authentication, or non-BTC asset adapters) are explicitly identified as out of scope of the current build.

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart LR
    CB["Coinbase Public API (15m Spot)"] --> DL["B1 Downloader & Validator"]
    DL --> RAW["data/raw/COINBASE_BTCUSD_15m.csv"]
    RAW --> SIG["B2/B6 Causal Signal Engine"]
    RAW --> FEAT["B8.1 Causal Feature Pipeline (11 Features)"]
    SIG --> B5["B5 Backtesting Engine (Independent Accounts)"]
    B5 --> B5OUT["data/processed/b5_corrected/*.json"]
    B5OUT --> B7["B7 Strategy Diagnostics Service"]
    RAW --> B7
    FEAT --> ML["B8.1 Chronological K-Means (k=3)"]
    ML --> MOUT["data/models/regime/v8_1/*.joblib"]
    B5OUT --> RDL["B9.1 Research Data Layer"]
    SIG --> RDL
    B7 --> RDL
    MOUT --> RDL
    DB["SQLite (backend/trademind.db)"] <--> RDL
    RDL --> AI["B9.2 Gemini Research Assistant"]
    AI <--> GEM["Google Gemini API (store=False)"]
    B7 --> API["FastAPI REST API + Single-Flight Cache"]
    MOUT --> API
    SIG --> API
    RDL --> API
    AI --> API
    API <--> SPA["React 19 + Vite SPA (11 Lazy Routes)"]
    PINE["TradingView Pine Script v6"] -. "Manual Parity (UNVERIFIED)" .- SIG

    subgraph OfflineResearch["Offline Research Only (No Active App Integration)"]
        B82["B8.2 Three-Way Validation Engine (50/20/30)"]
        B82OUT["data/models/regime/v8_2/* (Isolated Artifacts)"]
        B82 --> B82OUT
    end
    FEAT -. "Offline Read-Only Research Run" .-> B82
```

---

## 2. End-to-End Data Flow

1. **Historical Ingestion (B1)**: [`backend/data/downloader.py`](../backend/data/downloader.py) paginates closed 15-minute `COINBASE:BTC-USD` candles (UTC) and validates schema, timestamps, OHLCV bounds, and gaps via [`backend/data/validator.py`](../backend/data/validator.py), writing `data/raw/COINBASE_BTCUSD_15m.csv` and its provenance sidecar `.meta.json`.
2. **Causal Signal Replay (B2 / B6)**: [`backend/backtesting/indicators.py`](../backend/backtesting/indicators.py) and [`backend/backtesting/signal_engine.py`](../backend/backtesting/signal_engine.py) compute confirmed-bar 15M/1H/4H EMA, RSI(14), MACD(12,26,9), and ATR(14) without future leakage, producing 553 setups (`235` BUY, `318` SELL) over the audited snapshot. [`backend/backtesting/inspector.py`](../backend/backtesting/inspector.py) performs exact UTC timestamp lookups without snapping across missing bars.
3. **Corrected Backtesting (B5)**: [`backend/backtesting/engine.py`](../backend/backtesting/engine.py) executes Layer 2 fills (`next_open`, 1× spot notional cap reserving entry fee, `0.06%` fee/side, `2 bps` base + `5 bps` extra SL slippage, bankruptcy floor, missing-bar cancellation) across independent `$10,000` BUY-only, SELL-only, and Combined accounts, writing authoritative JSON artifacts under `data/processed/b5_corrected/`.
4. **Strategy Diagnostics (B7)**: [`backend/backtesting/diagnostics.py`](../backend/backtesting/diagnostics.py) consumes B5 results and historical OHLCV to compute monthly/yearly series (preserving zero-trade months), drawdown curves, cost sensitivity scenarios, causal rule-based market regimes, trade concentration/outlier slices, and chronological stability windows.
5. **Active ML Market Regime Detection (B8.1)**: [`backend/ml/regime/features.py`](../backend/ml/regime/features.py) builds 11 causal features; [`backend/ml/regime/model.py`](../backend/ml/regime/model.py) fits `StandardScaler` + K-Means strictly on the 70% chronological training window, evaluates `k = 3, 4, 5` on the 30% evaluation split, runs strictly non-overlapping expanding-window refits with Hungarian centroid alignment, and persists versioned artifacts under `data/models/regime/v8_1/` via [`backend/ml/regime/persistence.py`](../backend/ml/regime/persistence.py). This is the **only** regime model wired into FastAPI, B9.1, and the React UI.
   - **Offline B8.2 Validation Component (Not Integrated)**: [`backend/ml/regime/validation_v8_2.py`](../backend/ml/regime/validation_v8_2.py) implements an isolated three-way chronological validation harness (`50%` Inner Train / `20%` Validation / `30%` Algorithmically Locked Retrospective Historical Holdout) that saves research artifacts exclusively under `data/models/regime/v8_2/`. It has **no** FastAPI route, **no** Research Data Layer consumer, **no** frontend integration, and **no** automatic fallback or promotion to/from B8.1 (see [`docs/research/b8-2-validation.md`](research/b8-2-validation.md)).
6. **Unified Research Data Layer (B9.1)**: [`backend/research/data_service.py`](../backend/research/data_service.py) and [`backend/research/context_builder.py`](../backend/research/context_builder.py) compose B5 performance, B6 signal lookup, B7 diagnostics, strict B8.1 regime inference (no silent fallback to legacy B8), and SQLite persistence (`journal_entries`, `conversations`, `conversation_messages`).
7. **AI Research Assistant (B9.2)**: [`backend/assistant/grounding.py`](../backend/assistant/grounding.py) retrieves verified B9.1 context, fences untrusted data/journal content inside XML tags, and passes it with bounded SQLite history to [`backend/assistant/gemini_client.py`](../backend/assistant/gemini_client.py) (`google-genai`, `store=False`). Replies and structured `evidence_metadata` are persisted in SQLite.
8. **Frontend Presentation**: The React SPA calls FastAPI via [`frontend/src/services/api.js`](../frontend/src/services/api.js) and renders charts, tables, signal verification tools, journal CRUD, and grounded AI chat without performing unverified financial calculations client-side.

---

## 3. Frontend Architecture (`frontend/`)

- **Framework & Build**: React 19, Vite 6, Tailwind CSS v4, React Router v7, Recharts v3.
- **Route-Level Code Splitting** ([`frontend/src/App.jsx`](../frontend/src/App.jsx)): All 11 routes are lazy-loaded via `React.lazy()` wrapped in `Suspense` ([`RouteLoadingFallback.jsx`](../frontend/src/components/common/RouteLoadingFallback.jsx)) and [`RouteErrorBoundary.jsx`](../frontend/src/components/common/RouteErrorBoundary.jsx).
  - **Primary 6 routes**: `/` (`OverviewPage`), `/markets` (`MarketAnalysisPage`), `/performance` (`StrategyPerformancePage`), `/ai-assistant` (`AiAssistantPage`), `/journal` (`TradingJournalPage`), `/settings` (`SettingsPage`).
  - **Advanced 5 routes**: `/advanced` (`AdvancedResearchPage`), `/signal-inspector` (`HistoricalSignalInspectorPage`), `/diagnostics` (`StrategyDiagnosticsPage`), `/market-regimes` (`MarketRegimePage`), `/research` (`ResearchWorkspacePage`).
  - **Legacy redirects**: `/backtesting` and `/strategy-lab` → `/performance`; `/indicators` → `/advanced`; `*` → `/`.
- **Shared Modules**:
  - [`frontend/src/services/api.js`](../frontend/src/services/api.js): Centralized GET/mutation client with `AbortController` timeouts, structured error parsing, and `Retry-After` header extraction on HTTP 429.
  - [`frontend/src/utils/formatters.js`](../frontend/src/utils/formatters.js): Shared null-safe `fmtUsd`, `fmtPct`, `fmtNum`, and `fmtUtc` formatters (component-specific formatters remain local).
  - [`frontend/src/hooks/useBackendHealth.js`](../frontend/src/hooks/useBackendHealth.js): Single health polling hook driving the topbar indicator and Settings telemetry card.
  - [`frontend/src/config/assets.js`](../frontend/src/config/assets.js): Asset universe (`BTC` connected to local historical data; `XAU`, `NIFTY50`, `BANKNIFTY`, `COAL` explicitly marked `isConnected: false`).

---

## 4. Backend Architecture (`backend/`)

### Application Entrypoint & Middleware ([`backend/app/main.py`](../backend/app/main.py))
- FastAPI app factory `create_app(app_settings=None)` with structured JSON error handlers (`StarletteHTTPException`, `RequestValidationError`, and safe `500` handler that never exposes stack traces).
- **Hardened CORS** ([`backend/app/core/config.py`](../backend/app/core/config.py)):
  - Explicit origin allowlist from `CORS_ORIGINS` (defaults to `http://localhost:5173,http://127.0.0.1:5173` in dev/local/test; **fails closed** to `[]` outside development if unset).
  - Wildcard `*` origins are rejected via validator (`ValueError`).
  - `allow_credentials=False` by default, explicit `allow_headers=["Accept", "Content-Type", "Authorization"]`, and `expose_headers=["Retry-After"]`.
- **Single-Flight Cold-Cache Concurrency** ([`backend/app/services/single_flight.py`](../backend/app/services/single_flight.py)): Ensures concurrent cold requests to expensive B7 diagnostics or B8.1 regime computations execute once per cache key without poisoning cache on failure.

### Implemented FastAPI Route Inventory (29 Routes)

| Router Module | Prefix | Endpoints |
|---|---|---|
| [`health.py`](../backend/app/routes/health.py) | `/api` (+ `/` in `main.py`) | `GET /`, `GET /api/health`, `GET /api/v1/health` (live readiness checks for market data, backtesting, B8.1 ML, Gemini assistant, SQLite) |
| [`signals.py`](../backend/app/routes/signals.py) | `/api/signals` | `GET /historical`, `GET /parity-samples` |
| [`diagnostics.py`](../backend/app/routes/diagnostics.py) | `/api/diagnostics` | `GET /overview`, `/monthly`, `/cost-sensitivity`, `/market-regimes`, `/trade-concentration`, `/stability` |
| [`regimes.py`](../backend/app/routes/regimes.py) | `/api/regimes` | `GET /overview`, `/history`, `/cluster-analysis`, `/strategy-performance`, `/model-metrics`, `POST /train` |
| [`research.py`](../backend/app/routes/research.py) | `/api/research` | `GET /overview`, `GET /signals`, `GET /signals/{signal_id}`, `GET /performance`, `GET /regimes/current`, `GET /context/{signal_id}`, `POST/GET/PUT/DELETE /journal[/{entry_id}]`, `POST/GET /conversations[/{conversation_id}]`, `POST /conversations/{conversation_id}/messages` |
| [`assistant.py`](../backend/app/routes/assistant.py) | `/api/assistant` | `GET /health`, `POST /chat` (rate-limited: `10 req / 60s` per `Request.client.host`, ignoring untrusted `X-Forwarded-For`) |

---

## 5. SQLite Database Architecture ([`backend/research/database.py`](../backend/research/database.py))

Resolved from `DATABASE_URL` (default `sqlite:///./trademind.db` under `backend/`). Connections enforce `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, parameterized queries only, and non-destructive versioned migrations tracked in `schema_migrations`:

- **`schema_migrations`**: `(version PRIMARY KEY, name, applied_at)`
- **`journal_entries`**: `(id, title, content, signal_id NULL, symbol, direction, tags JSON, created_at, updated_at)` with indexes on `signal_id`, `(symbol, created_at DESC)`, and `direction`.
- **`conversations`**: `(id, title, created_at, updated_at)` with index on `updated_at DESC`.
- **`conversation_messages`**: `(id, conversation_id FK -> conversations.id ON DELETE CASCADE, role CHECK('user','assistant','system'), content, created_at, evidence_metadata JSON NULL)` with composite index `(conversation_id, created_at ASC, id ASC)`.

API keys and credentials are never stored in the database.

---

## 6. Offline Research Components (Not Integrated Into Active App)

| Component | Implementation | Artifact Storage | Active App Integration |
|---|---|---|---|
| **Active B8.1 Regime Engine** | [`backend/ml/regime/model.py`](../backend/ml/regime/model.py) | `data/models/regime/v8_1/` | Wired into `/api/regimes/*`, B9.1 `RegimeRepository`, `/api/v1/health`, and React UI |
| **Offline B8.2 Validation Engine** | [`backend/ml/regime/validation_v8_2.py`](../backend/ml/regime/validation_v8_2.py) | `data/models/regime/v8_2/` | **None** — offline research only; zero API, Research layer, or frontend wiring |

- **Strict Artifact Isolation**: [`backend/ml/regime/persistence.py`](../backend/ml/regime/persistence.py) enforces separate loaders (`load_regime_model()` for B8.1, `load_regime_model_v8_2()` for B8.2), rejects cross-version writes into `v8_1/` or the legacy B8 root, and disables automatic fallback or promotion between B8.1 and B8.2.
- **Research Record**: Full methodology, split boundaries, B8.1 comparison, and post-hoc B5/B7 attribution are documented in [`docs/research/b8-2-validation.md`](research/b8-2-validation.md).

---

## 7. TradingView Pine Script ([`tradingview/indicators/TradeMind_SmartTrend_v1.pine`](../tradingview/indicators/TradeMind_SmartTrend_v1.pine))

Standalone 1,424-line Pine Script v6 chart overlay implementing confirmed-bar 15M/1H/4H trend alignment, RSI/MACD filters, ATR/Swing stop-loss geometry, T1/T2/T3 targets, alerts, and optional timestamp-based historical inspection. It executes independently inside TradingView; Python-vs-TradingView parity on `COINBASE:BTCUSD` remains **`UNVERIFIED`** (`20` samples pending manual verification).

---

## 8. Security & Architectural Boundaries (Not Implemented)

- **No authentication, authorization, or multi-user ownership**: All API routes and SQLite tables assume a single local research user.
- **Unprotected training endpoint**: `POST /api/regimes/train` relies on frontend confirmation ([`ConfirmTrainDialog.jsx`](../frontend/src/components/regimes/ConfirmTrainDialog.jsx)) for accidental-click protection, not server-side authentication or rate limiting.
- **Process-local rate limiting**: [`SlidingWindowRateLimiter`](../backend/assistant/rate_limiter.py) is in-memory and resets on server restart; multi-worker deployments require shared storage (e.g., Redis).
- **No live market feeds or broker execution**: All market data is a static historical snapshot (`COINBASE:BTC-USD` 15m).
- **Not production-ready**: Public deployment requires authentication, per-user DB ownership (e.g., PostgreSQL), server-side guards on training endpoints, HTTPS/reverse-proxy configuration, and explicit production `CORS_ORIGINS`.
