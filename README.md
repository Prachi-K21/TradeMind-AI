# TradeMind AI

**Multi-Asset Trading Intelligence & Strategy Research Platform**

TradeMind AI is a full-stack quantitative trading research platform for historical technical signal inspection, cost-adjusted strategy backtesting, robustness diagnostics, causal unsupervised market-regime analysis, structured research journaling, and evidence-grounded AI research assistance.

> **Important Disclaimer:** TradeMind AI is strictly a **historical research and educational analytics platform**. It is **not** a broker, exchange, financial advisor, portfolio manager, or automated order-execution system. It does **not** stream live market prices, does **not** execute trades, does **not** claim trading profitability or predictive accuracy, and is **not** ready for public production deployment.

---

## Project Purpose & Problem Statement

Retail trading indicators are frequently evaluated using visual cherry-picking, repainting multi-timeframe rules, zero-cost backtests, or black-box AI summaries that hallucinate metrics. TradeMind AI addresses these failure modes by enforcing strict empirical discipline across one cohesive research workspace:

- **Causal, non-repainting historical replay** separating generated setups from executed trades.
- **Independent, cost-adjusted backtest accounting** (Module B5) exposing the real drag of exchange fees, slippage, and 1× spot capital limits — including negative net returns.
- **Causal ML market-regime discovery** (Module B8.1) evaluated chronologically and explicitly separated from price prediction.
- **Evidence-grounded LLM research assistance** (Module B9.2) where Python remains the sole numerical source of truth and every response attaches structured provenance and limitations.

---

## Key Features

- **Historical Market Analysis & Signal Explorer**: Interactive historical BTC-USD close-price charting (`Recharts`), paginated SmartTrend v1.2 signal table (`553` setups), and inline indicator/regime inspection.
- **Authoritative B5 Backtesting Engine**: Independent `$10,000` BUY-only, SELL-only, and Combined accounts; strict 1× spot notional cap reserving entry fees; bankruptcy equity floor; stale-entry cancellation across missing-candle gaps; and baseline vs. zero-cost comparison.
- **Strategy Robustness & Performance Diagnostics Lab (Module B7)**: Monthly/yearly returns (preserving zero-trade periods), equity and drawdown curves, fee/slippage sensitivity matrices, causal rule-based market regimes, trade concentration/outlier diagnostics, and chronological stability analysis.
- **Historical Signal Inspector & Parity Workbench (Module B6)**: Exact UTC timestamp lookup (never snapping to nearest bars or across gaps) plus a manual TradingView comparison panel for 20 stratified parity samples.
- **ML Market Regime Detection Engine (Module B8.1)**: Strictly causal 11-feature K-Means (`k = 3`) clustering, chronological `StandardScaler`, non-overlapping expanding-window stability refits with Hungarian centroid alignment, B7 cross-tabulation, B5 regime attribution, and overwrite-protected explicit training.
- **Unified Research Data Layer & SQLite Journal (Module B9.1)**: Idempotent SQLite storage (`journal_entries`, `conversations`, `conversation_messages`) with full CRUD, search, tags, and signal-ID linking (`ST-xxxx`).
- **Gemini AI Research Assistant (Module B9.2)**: Server-side `google-genai` integration (`gemini-3.5-flash-lite`, `store=False`), grounded in local B9.1/B5/B6/B7/B8.1/journal data, XML-fenced prompt-injection defense, expandable provenance panel, and per-IP sliding-window rate limiting (`10 req/min`).
- **TradingView Pine Script v6 Indicator**: Standalone 1,424-line indicator at [`tradingview/indicators/TradeMind_SmartTrend_v1.pine`](tradingview/indicators/TradeMind_SmartTrend_v1.pine).

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 19, Vite 6, Tailwind CSS v4, React Router v7, Recharts v3, Lucide Icons |
| **Backend API** | Python 3.11+ (tested on 3.14), FastAPI, Uvicorn, Pydantic v2, `python-dotenv`, HTTPX |
| **Quantitative & ML** | Pandas, NumPy, scikit-learn (plus transitive SciPy/Joblib) |
| **Database** | SQLite 3 (WAL mode, `PRAGMA foreign_keys = ON`, versioned migrations) |
| **AI Integration** | Official Google GenAI Python SDK (`google-genai`), default model `gemini-3.5-flash-lite` |
| **Chart Indicator** | TradingView Pine Script v6 |
| **Testing** | Pytest (`125` automated backend tests, including `27` isolated B8.2 validation tests) |

---

## Application Architecture Overview

TradeMind AI separates presentation, quantitative computation, persistence, and AI inference cleanly:

1. **Historical Data Pipeline (`backend/data/`)** downloads and validates closed 15-minute `COINBASE:BTC-USD` candles into `data/raw/`.
2. **Backtesting & Diagnostics (`backend/backtesting/`)** computes causal indicators, replays SmartTrend v1.2 setups, runs B5 independent-account execution, and generates B7 diagnostics.
3. **ML Regime Engine (`backend/ml/regime/`)** computes 11 causal features, trains chronological K-Means (`k = 3`), and persists versioned artifacts under `data/models/regime/v8_1/`.
4. **Research Data Layer (`backend/research/`)** unifies B5, B6, B7, strict B8.1 (no silent fallback to legacy B8), and SQLite persistence (`backend/trademind.db`).
5. **Gemini Assistant (`backend/assistant/`)** builds bounded, provenance-tagged research context from B9.1 and sends stateless (`store=False`) requests to Gemini strictly from the backend.
6. **React SPA (`frontend/src/`)** consumes FastAPI REST endpoints with route-level `React.lazy()` code splitting, shared formatters, and single-flight backend caching.

For the full component breakdown, API route table, database schema, and Mermaid data-flow diagram, see [`docs/architecture.md`](docs/architecture.md).

---

## Application Screenshots

> *All screenshots below were captured against the local static historical Coinbase `BTC-USD` 15-minute dataset (`2024-12-04` to `2026-12-04`, latest closed candle `2026-12-04T05:45:00Z`), not a live streaming market feed.*

### Dashboard (`/`)
Latest historical SmartTrend signal (`ST-0553`), latest available B8.1 market regime (`Bearish Trending · High Volatility`), asset selector, and historical BTC-USD close-price chart.

![TradeMind AI Dashboard](docs/screenshots/Screenshot%202026-12-16%20192143.png)

### Market Analysis (`/markets`)
Historical BTC-USD close-price chart with `Recent Window` / `Full History` toggle, regime summary, and searchable SmartTrend signal explorer.

![TradeMind AI Market Analysis](docs/screenshots/Screenshot%202026-12-16%20192202.png)

### Strategy Performance (`/performance`)
Authoritative Module B5 independent `$10,000` BUY-only, SELL-only, and Combined accounts with exit-profile and After-Costs vs. Before-Costs toggles, transparently reporting negative net returns (`-67.18%`, PF `0.45`).

![TradeMind AI Strategy Performance](docs/screenshots/Screenshot%202026-12-16%20192208.png)

### AI Research Assistant (`/ai-assistant`)
Gemini-powered research analyst (`gemini-3.5-flash-lite`, `store=False`) with SQLite conversation history, explicit static-snapshot disclosures, and expandable provenance (`Evidence & Data Sources`).

![TradeMind AI Research Assistant](docs/screenshots/Screenshot%202026-12-16%20192218.png)

### Research Journal (`/journal`)
Local SQLite research note composer supporting signal-ID linking (`ST-xxxx`), categories, tags, search, and honest empty states without fabricated sample notes.

![TradeMind AI Research Journal](docs/screenshots/Screenshot%202026-12-16%20192225.png)

### Settings & Subsystem Health (`/settings`)
Live `/api/v1/health` telemetry separating historical market-data status (`HISTORICAL ONLY`) from FastAPI, B5/B7, B8.1, Gemini, and SQLite readiness.

![TradeMind AI Settings and Health](docs/screenshots/Screenshot%202026-12-16%20192230.png)

### Advanced Research (`/advanced`)
Deep Analysis hub organizing Signal Verification (`/signal-inspector`), Strategy Robustness & Diagnostics (`/diagnostics`), Market Regime Model Lab (`/market-regimes`), and Research Data Layer Explorer (`/research`).

![TradeMind AI Advanced Research](docs/screenshots/Screenshot%202026-12-16%20192239.png)

---

## Main Application Routes

### Primary Navigation (6 Routes)

| Route | Page | Purpose |
|---|---|---|
| `/` | Dashboard | Latest confirmed historical signal, latest available market condition, BTC-USD close chart, and B5 headline metrics |
| `/markets` | Market Analysis | Historical BTC-USD price chart, paginated 553-signal table, and inline signal indicator/regime inspection |
| `/performance` | Strategy Performance | Independent BUY, SELL, and Combined B5 accounts with exit-profile and After-Costs vs. Before-Costs toggles |
| `/ai-assistant` | AI Research Assistant | Evidence-grounded Gemini research analyst with SQLite conversation history and expandable provenance panel |
| `/journal` | Research Journal | SQLite research notes with full CRUD, search, direction filters, tags, and signal-ID linking |
| `/settings` | Settings | Live `/api/v1/health` telemetry across all 5 backend subsystems and data-transparency disclosures |

### Advanced Research Area (5 Routes)

| Route | Page | Purpose |
|---|---|---|
| `/advanced` | Advanced Research | Hub linking the four technical research and audit tools |
| `/signal-inspector` | Historical Signal Inspector | Exact UTC timestamp lookup (B6) and manual TradingView level parity workbench |
| `/diagnostics` | Strategy Diagnostics | Full B7 robustness lab: monthly/yearly returns, drawdown, cost sensitivity, causal rule regimes, outliers, and stability |
| `/market-regimes` | Market Regimes | Full B8.1 K-Means (`k = 3`) analysis, centroids, transitions, B7 cross-tab, B5 attribution, and confirmation-gated retraining |
| `/research` | Research Workspace | Unified B9.1 data-layer explorer across signals, B5 performance, B8.1 regime, journal, and saved conversations |

*(Legacy redirects `/backtesting` → `/performance`, `/strategy-lab` → `/performance`, `/indicators` → `/advanced`, and `*` → `/` are preserved.)*

---

## Historical Data Source & Supported Instruments

- **Active historical dataset**: Coinbase Advanced Trade public spot market (`COINBASE:BTC-USD`, 15-minute closed candles, UTC).
- **Dataset period**: `2024-12-04T05:45:00Z` to `2026-12-04T05:45:00Z` (**730.0 days**).
- **Dataset size**: **70,045 candles** (`3,193` warm-up bars for 4H EMA 200 readiness; `66,852` evaluated bars starting `2025-01-06T12:00:00Z`).
- **Missing candles**: 3 gap events totaling 36 missing 15m candles (largest gap: 23 candles / 345 min on `2025-10-25`). Missing candles are explicitly logged and **never synthesized**.
- **Feed transparency**: This is a **static historical snapshot — there is no live market streaming**, and it is explicitly marked `is_exact_tradingview_crypto_btcusd: false`.
- **Other listed instruments**: Gold (`XAU-USD`), Nifty 50 (`NIFTY 50`), Bank Nifty (`BANK NIFTY`), and Coal (`COAL`) appear in the asset selector as **Not Connected** and display honest unavailable states without fabricated prices.

---

## Backtesting Methodology & Honest Performance Summary

SmartTrend v1.2 is evaluated in two strictly separated layers ([`backend/backtesting/engine.py`](backend/backtesting/engine.py)):

- **Layer 1 (Signal Generation)**: Confirmed-bar 15M EMA 9/21 crossover aligned with 1H EMA 21/50, 4H EMA 50/200, RSI(14), and MACD(12,26,9), producing **553 total setups** (**235 BUY**, **318 SELL**; **552 completed**, **1 SELL open at dataset end**).
- **Layer 2 (Authoritative B5 Execution)**: Independent `$10,000` compounding accounts (`BUY_ONLY`, `SELL_ONLY`, `COMBINED`), `next_open` entries, 1.0% configured risk capped strictly at **1× spot notional including entry fee**, `0.06%` fee per side, `2 bps` base slippage + `5 bps` extra SL slippage, gap-aware stop fills, conservative SL-first tie-breaking on ambiguous bars, bankruptcy equity floor (`$0.00`), and stale-entry cancellation if the next 15m bar is missing.
- **Signals vs. Executed Trades**: **553 generated setups** vs. **552 closed backtest trades** (the 1 open setup at the final bar is excluded from closed-trade P&L).

### Authoritative B5 Results (`scaled_33_33_34` Exit Profile)

| Independent Account (`$10,000` Start) | Closed Trades | Win Rate | Baseline Net Return | Baseline Profit Factor | Baseline Max DD | Zero-Cost Net Return (PF) |
|---|---:|---:|---:|---:|---:|---:|
| **BUY-Only** | 235 | 31.06% | `-38.47%` (`-$3,847.23`) | `0.3853` | `39.10%` | `-3.89%` (`0.9147`) |
| **SELL-Only** | 317 | 33.75% | `-46.65%` (`-$4,665.02`) | `0.4871` | `48.55%` | `-3.00%` (`0.9620`) |
| **Combined** | 552 | 32.61% | **`-67.18%`** (`-$6,717.51`) | `0.4508` | `68.34%` | **`-6.78%`** (`0.9448`) |

- **Empirical conclusion**: The strategy is slightly negative even before costs (`-6.78%`), and realistic Coinbase fees (`$3,971.17`) plus slippage (`$2,314.84`) dominate the `-67.18%` combined loss.
- **TradingView parity status**: **`UNVERIFIED`** — all 20 stratified samples in `smarttrend_parity_sample.json` remain `PENDING` manual TradingView chart verification.

---

## ML Market Regime Detection & Validation Limitations (Module B8.1)

- **Model**: Unsupervised K-Means (`k = 3`, `random_state = 42`) trained on **11 strictly causal completed-candle features** (`ema_9_21_gap_pct`, `ema_21_50_gap_pct`, `ema_50_200_gap_pct`, `rsi_14`, `macd_hist_pct`, `atr_14_pct`, `realized_vol_20_pct`, `rolling_return_16_pct`, `candle_body_ratio_sma_8`, `volume_change_20_log`, `adx_14`; `199` warm-up bars, `69,846` valid bars).
- **Chronological split**: 70% training (`48,892` bars, `2024-12-06` → `2026-04-29`) and 30% evaluation (`20,954` bars, `2026-04-29` → `2026-12-04`). `StandardScaler` is fit strictly on training bars only.
- **Descriptive, not predictive**: Clusters classify contemporaneous completed-candle states (trend and volatility separated). Clustering does **not** predict future Bitcoin price movements and is **not** a trading signal.
- **Holdout limitation**: The 30% chronological evaluation split contributed to selecting `k = 3` across `k ∈ {3, 4, 5}`. Accordingly, reported evaluation metrics (e.g., silhouette `0.2526`, persistence `16.74` bars) are **model-selection comparison metrics, not independent holdout generalization proof**.
- **Version isolation**: Production artifacts live under `data/models/regime/v8_1/` and the research layer enforces strict B8.1 loading with zero fallback to legacy B8 models.

### Offline Research Milestone: Module B8.2 Three-Way Chronological Validation

- **Methodology**: Isolated offline validation engine ([`backend/ml/regime/validation_v8_2.py`](backend/ml/regime/validation_v8_2.py)) using a strict three-way chronological split — Inner Train (`50%`, `34,923` bars), Validation (`20%`, `13,969` bars), and an **Algorithmically Locked Retrospective Historical Holdout** (`30%`, `20,954` bars) — with `0%` holdout participation during scaling, K-selection, stability folds, or cluster interpretation.
- **Controlled Real-Data Results**: Selected **`k = 3`** strictly on Inner Train + Validation (`0.8581` composite score), then refit once on Development (`70%`) and evaluated frozen (`transform`/`predict` only) on the `20,954`-bar retrospective locked holdout: holdout silhouette **`0.2548`** (descriptive separation, not prediction accuracy), Inner-Train vs. Development holdout agreement ARI **`0.9645`**, and **negative post-hoc B5 holdout attribution** (`-$1,321.65` combined net P&L across `174` holdout trades; all three regimes negative).
- **Offline-Only Status**: B8.2 is an offline research experiment persisted strictly under `data/models/regime/v8_2/` and is **not** integrated into active APIs, the Research Data Layer, or the React frontend; **B8.1 remains the active application implementation**. Full research record: [`docs/research/b8-2-validation.md`](docs/research/b8-2-validation.md).

---

## Gemini AI Research Assistant (Module B9.2)

- Uses Google's official `google-genai` SDK ([`backend/assistant/gemini_client.py`](backend/assistant/gemini_client.py)) with configurable `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) and server-side-only `GEMINI_API_KEY` loaded exclusively from `backend/.env`.
- Calls the Interactions API with **`store=False`** (with stateless `generate_content` fallback) so conversation history is kept locally in SQLite rather than stored server-side by Gemini. *Note: `store=False` disables server-side interaction storage for the request; it is **not** a formal Zero Data Retention (ZDR) certification, as prompts and retrieved research snippets are still sent to Google's API for inference.*
- Grounds every answer in local B9.1/B5/B6/B7/B8.1/SQLite journal data wrapped in `<UNTRUSTED_RESEARCH_DATA>` and `<UNTRUSTED_JOURNAL_ENTRIES>` XML fences for prompt-injection defense, attaches structured provenance (`EvidencePanel`), and enforces a per-IP sliding-window rate limit (`10` requests per `60` seconds by default) with CORS-exposed `Retry-After` headers.

---

## Project Directory Structure

```text
trademind-ai/
├── .gitignore                        # Excludes .env, *.db, data/raw, data/processed, data/models, venv, node_modules
├── README.md                         # Project guide, setup, data regeneration, and limitations
├── docs/
│   ├── architecture.md               # System architecture, API map, DB schema, and Mermaid diagram
│   └── research/
│       └── b8-2-validation.md        # Offline B8.2 three-way chronological validation research record
├── indicators/
│   └── README.md                     # Pointer to active Pine Script v6 indicator in tradingview/indicators/
├── tradingview/
│   ├── indicators/
│   │   └── TradeMind_SmartTrend_v1.pine   # Pine Script v6 multi-timeframe indicator (1,424 lines)
│   └── documentation/                # 15 engineering, backtesting, parity, and ML audit reports
├── data/                             # Local gitignored datasets, B5 outputs, and B8.1 models (regenerable via CLI)
│   ├── raw/                          # COINBASE_BTCUSD_15m.csv + .meta.json
│   ├── processed/b5_corrected/       # Authoritative B5 backtest JSONs, signals CSV, parity samples
│   └── models/regime/v8_1/           # Persisted B8.1 K-Means joblib + metadata JSON
├── backend/
│   ├── .env.example                  # Backend environment variable template (placeholders only)
│   ├── requirements.txt              # Python dependencies
│   ├── app/
│   │   ├── main.py                   # FastAPI factory, hardened CORS, exception handlers
│   │   ├── core/config.py            # Environment & CORS validation
│   │   ├── routes/                   # health, signals, diagnostics, regimes, research, assistant
│   │   ├── schemas/                  # Pydantic v2 response/request models
│   │   └── services/                 # Single-flight caches & health/signal/diagnostics/regime services
│   ├── data/                         # B1 Coinbase downloader (downloader.py) & validator (validator.py)
│   ├── backtesting/                  # Indicators, signal_engine, B5 engine, metrics, parity, B6 inspector, B7 diagnostics
│   ├── ml/regime/                    # Active B8.1 (features, model, interpretation, train_cli) + offline B8.2 (validation_v8_2)
│   ├── research/                     # B9.1 SQLite DB/migrations, repositories, data_service, context_builder
│   ├── assistant/                    # B9.2 Gemini client, grounding, prompts, rate_limiter, service
│   └── tests/                        # 12 pytest modules (125 automated tests)
└── frontend/
    ├── .env.example                  # Frontend VITE_API_BASE_URL template
    ├── package.json                  # React 19 + Vite 6 + Tailwind v4 + Recharts v3
    ├── vite.config.js                # Vite server & plugin configuration
    └── src/
        ├── App.jsx                   # React.lazy() routes, Suspense fallback, RouteErrorBoundary
        ├── config/                   # assets.js (5 listed, BTC connected) & navigation.js
        ├── hooks/                    # useBackendHealth.js
        ├── layouts/                  # DashboardLayout.jsx
        ├── services/                 # api.js (centralized FastAPI client)
        ├── utils/                    # formatters.js (shared fmtUsd, fmtPct, fmtNum, fmtUtc)
        ├── components/               # Sidebar, Topbar, RealPriceChart, EvidencePanel, ConfirmTrainDialog, etc.
        └── pages/                    # 6 primary + 5 advanced research pages
```

---

## Prerequisites

- **Windows 10/11** with PowerShell 5.1+ (or equivalent macOS/Linux shell with path adjustments)
- **Python 3.11+** (tested on Python 3.14)
- **Node.js 20+** and **npm**
- *(Optional, for AI Assistant chat)* A Google Gemini API key placed locally in `backend/.env`

---

## Quick Start (Windows PowerShell)

> **Important Note for Fresh Clones:** Because `.gitignore` intentionally excludes large datasets, generated artifacts, model binaries, and local SQLite databases (`data/raw/`, `data/processed/`, `data/models/`, `*.db`), a fresh clone starts cleanly but will display unavailable/untrained states on data-backed pages until you run the **Regenerating Ignored Data & Model Artifacts** workflow below.

### 1. Clone & Configure Environment Files

```powershell
git clone <your-repository-url>
cd trademind-ai

Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

*(Optional)* Open `backend\.env` and add your personal `GEMINI_API_KEY` if you want live AI Research Assistant chat. All other pages work without a Gemini key. Never commit `.env` files.

### 2. Backend Installation & Startup

```powershell
cd D:\trademind-ai\backend

# Create and activate virtual environment (first time only)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install Python dependencies
pip install -r requirements.txt

# Start FastAPI server
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend URLs:
- API Root: `http://127.0.0.1:8000/`
- Basic Health: `http://127.0.0.1:8000/api/health`
- Detailed Subsystem Health: `http://127.0.0.1:8000/api/v1/health`
- OpenAPI / Swagger Docs: `http://127.0.0.1:8000/docs`

### 3. Frontend Installation & Startup

Open a second PowerShell terminal:

```powershell
cd D:\trademind-ai\frontend

# Install Node dependencies (first time only)
npm install

# Start Vite development server
npm run dev -- --host 127.0.0.1 --port 5173
```

Open the application at `http://127.0.0.1:5173`.

---

## Environment Configuration

### Backend (`backend/.env` — template in [`backend/.env.example`](backend/.env.example))

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `TradeMind AI` | FastAPI display title |
| `APP_VERSION` | `0.1.0` | API semantic version |
| `ENVIRONMENT` | `development` | Runtime mode (`development`/`local`/`test` default to local Vite CORS; non-dev fails closed if `CORS_ORIGINS` is unset) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated explicit browser origins (wildcards `*` are rejected) |
| `DATABASE_URL` | `sqlite:///./trademind.db` | Local SQLite database path resolved relative to `backend/` |
| `GEMINI_API_KEY` | *(empty placeholder)* | Server-side Gemini API key (read strictly from `backend/.env`, never exposed) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Configurable Gemini model name |
| `GEMINI_TIMEOUT_SECONDS` | `30` | Request timeout in seconds (clamped `5`–`120`) |
| `ASSISTANT_MAX_HISTORY_MESSAGES` | `12` | Bounded prior SQLite messages sent per turn (clamped `2`–`40`) |
| `ASSISTANT_MAX_MESSAGE_CHARS` | `4000` | Maximum user message length (clamped `200`–`16000`) |
| `ASSISTANT_RATE_LIMIT_REQUESTS` | `10` | Sliding-window chat limit per client IP (clamped `1`–`1000`) |
| `ASSISTANT_RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate-limit window length in seconds (clamped `1`–`3600`) |

### Frontend (`frontend/.env` — template in [`frontend/.env.example`](frontend/.env.example))

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Base URL for all FastAPI requests |

---

## Regenerating Ignored Data, Backtest & ML Artifacts

Run these commands **in order** from `D:\trademind-ai\backend` after installing backend dependencies. Do not commit the generated files.

### Step 1: Download & Validate Historical Coinbase BTC-USD 15m Data (Module B1)

```powershell
cd D:\trademind-ai\backend

# Downloads 730 days of closed 15m BTC-USD candles from Coinbase public API
# Outputs: ..\data\raw\COINBASE_BTCUSD_15m.csv and ..\data\raw\COINBASE_BTCUSD_15m.meta.json
.\venv\Scripts\python.exe -m data.downloader --days 730

# Optional: re-run standalone validation check
.\venv\Scripts\python.exe -m data.validator
```

*(Note: Downloading fresh data fetches the trailing 730 days relative to the current date, so exact candle counts and strategy metrics will differ slightly from the audited `2024-12-04` to `2026-12-04` snapshot.)*

### Step 2: Generate Authoritative B5 Backtest Artifacts (Modules B2 & B5)

```powershell
cd D:\trademind-ai\backend

# Baseline cost-adjusted profiles (0.06% fee/side, 2 bps slippage, +5 bps SL slippage)
.\venv\Scripts\python.exe -m backtesting.engine --exit-profile scaled_33_33_34 --out-dir ..\data\processed\b5_corrected
.\venv\Scripts\python.exe -m backtesting.engine --exit-profile t1_full --out-dir ..\data\processed\b5_corrected
.\venv\Scripts\python.exe -m backtesting.engine --exit-profile t2_full --out-dir ..\data\processed\b5_corrected

# Zero-cost comparison baseline
.\venv\Scripts\python.exe -m backtesting.engine --exit-profile scaled_33_33_34 --fee-rate 0 --slippage-bps 0 --sl-extra-slippage-bps 0 --out-dir ..\data\processed\b5_corrected\zero_cost
```

### Step 3: Train & Persist the B8.1 ML Market Regime Model (Module B8.1)

```powershell
cd D:\trademind-ai\backend

# Chronological 70/30 split, auto data-driven k selection across k=3,4,5, seed=42
# Outputs: ..\data\models\regime\v8_1\latest_regime_model_v8_1.joblib + _meta.json
.\venv\Scripts\python.exe -m ml.regime.train_cli
```

*(You can also trigger training from `/market-regimes` using the confirmation-gated **Train & Save Model** button.)*

### Step 4: SQLite Database Initialization (Module B9.1)

No manual SQL command is needed. On first startup/API request touching `/api/research/*`, `/api/assistant/*`, or `/api/v1/health`, `ResearchDatabase` automatically creates `backend/trademind.db` and applies idempotent migration `1` (`b9_1_create_journal_and_conversations`).

---

## Running Tests & Production Build

### Full Backend Test Suite (125 Tests)

```powershell
cd D:\trademind-ai\backend
.\venv\Scripts\python.exe -m pytest -v
```

*(All Gemini assistant tests use mocked clients and run offline without requiring a real `GEMINI_API_KEY`.)*

### Frontend Production Build

```powershell
cd D:\trademind-ai\frontend
npm run build
```

---

## Troubleshooting

- **Pages show "Missing Dataset" or "No Trained ML Regime Artifact" after cloning**: Raw CSVs, B5 JSONs, and B8.1 `.joblib` files are gitignored. Run Steps 1–3 under **Regenerating Ignored Data, Backtest & ML Artifacts**.
- **AI Research Assistant reports `Not Configured` (HTTP 503)**: Confirm `backend/.env` exists and contains a valid `GEMINI_API_KEY`, then restart Uvicorn.
- **PowerShell blocks `Activate.ps1`**: Either run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or invoke `.\venv\Scripts\python.exe` directly as shown in the commands above.
- **Browser CORS errors**: Verify the frontend origin (`http://127.0.0.1:5173` or `http://localhost:5173`) matches `CORS_ORIGINS` in `backend/.env`. Wildcard `*` is rejected by design.
- **HTTP 429 on `/api/assistant/chat`**: The local rate limiter caps chat at `10` requests per `60` seconds per client IP. Wait for the `Retry-After` duration or adjust `ASSISTANT_RATE_LIMIT_REQUESTS` in `backend/.env`.

---

## Technical Documentation & Audit Reports

Detailed methodology, accounting audits, and ML validation reports are preserved in [`tradingview/documentation/`](tradingview/documentation/):
- [`backtesting_engine_report.md`](tradingview/documentation/backtesting_engine_report.md), [`backtesting_financial_audit.md`](tradingview/documentation/backtesting_financial_audit.md), [`accounting_corrections_report.md`](tradingview/documentation/accounting_corrections_report.md)
- [`historical_signal_inspector_report.md`](tradingview/documentation/historical_signal_inspector_report.md), [`signal_parity_report.md`](tradingview/documentation/signal_parity_report.md)
- [`strategy_robustness_report.md`](tradingview/documentation/strategy_robustness_report.md)
- [`ml_market_regime_report.md`](tradingview/documentation/ml_market_regime_report.md), [`b8_independent_audit.md`](tradingview/documentation/b8_independent_audit.md), [`b8_1_correction_report.md`](tradingview/documentation/b8_1_correction_report.md), [`b8_1_final_validation_audit.md`](tradingview/documentation/b8_1_final_validation_audit.md), and offline B8.2 research record [`docs/research/b8-2-validation.md`](docs/research/b8-2-validation.md)
- [`research_data_layer_report.md`](tradingview/documentation/research_data_layer_report.md)
- [`indicator_guide.md`](tradingview/documentation/indicator_guide.md), [`indicator_audit_report.md`](tradingview/documentation/indicator_audit_report.md), [`btcusd_validation_plan.md`](tradingview/documentation/btcusd_validation_plan.md), [`free_data_sources.md`](tradingview/documentation/free_data_sources.md)

---

## Known Limitations

1. **Historical snapshot only**: Market data is a static Coinbase BTC-USD 15m snapshot (`2024-12-04` to `2026-12-04`, `70,045` candles); there is no live streaming feed.
2. **Single connected instrument**: Gold, Nifty 50, Bank Nifty, and Coal are listed in the UI as `Not Connected` until licensed data feeds are integrated.
3. **Negative historical strategy performance**: SmartTrend v1.2 yields `-67.18%` combined cost-adjusted (`-6.78%` zero-cost); no profitability is claimed.
4. **TradingView parity `UNVERIFIED`**: All 20 stratified parity samples await manual verification on TradingView (`COINBASE:BTCUSD`).
5. **No prospective ML holdout**: Active B8.1's 30% evaluation split contributed to selecting `k = 3`, so its evaluation metrics are model-selection metrics rather than independent holdout proof. Offline B8.2 removed K-selection leakage via a `20,954`-bar retrospective locked holdout ([`docs/research/b8-2-validation.md`](docs/research/b8-2-validation.md)), but genuinely prospective validation requires new candles collected after model freeze. Regimes are descriptive only, never predictive.
6. **Gemini privacy boundary**: `store=False` disables Gemini server-side interaction storage per request, but is **not** formal Zero Data Retention (ZDR) certification.
7. **Not ready for public production deployment**: No user authentication, authorization, or per-user ownership on SQLite tables; `POST /api/regimes/train` has no server-side auth/rate-limit; chat rate limiting is process-local in-memory; no HTTPS/reverse-proxy deployment configuration exists.
8. **No automated frontend test suite or CI pipeline**: Automated testing currently covers the backend (`125` pytest tests) plus `npm run build`.

---

## Future Improvements

- Complete manual TradingView parity verification across the 20 stratified samples.
- Add nested chronological validation with a strictly untouched final holdout for future ML regime iterations.
- Add GitHub Actions CI (`pytest` + `npm run build`) and lightweight Vitest unit tests for frontend utilities.
- Before any public deployment: add user authentication/authorization, per-user ownership in PostgreSQL, server-side protection on `POST /api/regimes/train`, Redis-backed distributed rate limiting, and explicit HTTPS `CORS_ORIGINS`.
- Connect licensed historical data adapters for additional asset classes.

---

## Contributors

Developed as the **TradeMind AI** multi-module quantitative trading research project. Contributions and issue reports should preserve strict empirical transparency (never fabricating live feeds, hiding negative backtest results, or committing secrets/raw datasets).
