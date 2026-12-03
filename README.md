# TradeMind AI

**Multi-Asset Trading Intelligence & Strategy Research Platform**

TradeMind AI is a quantitative trading research toolkit for technical market analysis, chronological strategy backtesting, machine learning market regime detection, and empirical trading-journal diagnostics across **Bitcoin, Gold, Nifty 50, Bank Nifty, and Coal**.

> **Important Notice:** TradeMind AI is a research and analytics system only. It is **not** a broker, exchange, portfolio manager, or automated order-execution platform. It never fabricates live prices, historical performance, or backtest statistics.

---

## Current Status — Day 1 Foundation

Day 1 establishes the production-grade project skeleton:
- React + Vite + Tailwind CSS frontend with a dark quantitative-finance dashboard shell.
- Compact responsive sidebar navigation across all 9 workspace sections.
- Clearly labelled placeholder pages for upcoming modules (zero fabricated market or P&L data).
- FastAPI backend with environment-driven CORS configuration and `/api/v1/health` telemetry.
- Live frontend health-status components connected to the FastAPI health endpoint with loading, online, and error states.
- Automated backend tests (`pytest`) verifying health responses and CORS origin rules.

---

## Project Structure

```text
trademind-ai/
├── .gitignore
├── README.md
├── docs/
│   └── architecture.md          # Architectural decisions & 30-day incremental roadmap
├── indicators/
│   └── README.md                # Future Module A: TradingView Pine Script v6 indicators
├── backend/
│   ├── .env.example             # Backend environment template (never commit .env)
│   ├── requirements.txt         # FastAPI, Uvicorn, Pandas, NumPy, SQLAlchemy, Pydantic
│   ├── venv/                    # Local Python virtual environment (gitignored)
│   ├── app/
│   │   ├── main.py              # FastAPI app factory, CORS, global error handlers, /
│   │   ├── core/config.py       # Environment-variable settings loader
│   │   ├── routes/health.py     # GET /api/health and GET /api/v1/health
│   │   ├── services/health_service.py # Business & telemetry assembly logic
│   │   └── schemas/health.py    # Pydantic response & error schemas
│   └── tests/
│       └── test_health.py       # Pytest API, CORS, Swagger, and library tests
└── frontend/
    ├── .env.example             # Frontend environment template
    ├── index.html
    ├── package.json
    ├── vite.config.js
    ├── tailwind.config.js
    ├── postcss.config.js
    └── src/
        ├── App.jsx              # Router & global backend health state
        ├── index.css            # Tailwind directives & TradeMind AI design tokens
        ├── config/              # Navigation & supported asset universe definitions
        ├── services/api.js      # Centralized FastAPI client
        ├── hooks/               # useBackendHealth hook
        ├── components/          # AppShell, Sidebar, TopBar, HealthStatusCard, Placeholders
        └── pages/               # Overview + 8 module pages
```

---

## Prerequisites

- **Node.js** 20+ and **npm**
- **Python** 3.11+ (tested on Python 3.14)

---

## Local Setup & Execution

### 1. Backend (FastAPI)

From `trademind-ai/backend`:

```powershell
# Create virtual environment (first time only)
python -m venv venv

# Activate virtual environment (PowerShell)
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Optional: copy environment template
Copy-Item .env.example .env

# Run FastAPI development server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend URLs once running:
- Root endpoint: `http://127.0.0.1:8000/`
- Health endpoint: `http://127.0.0.1:8000/api/health`
- Detailed telemetry health endpoint: `http://127.0.0.1:8000/api/v1/health`
- Interactive Swagger UI docs: `http://127.0.0.1:8000/docs`

### 2. Frontend (React + Vite + Tailwind CSS)

In a separate terminal, from `trademind-ai/frontend`:

```powershell
# Install dependencies (first time only)
npm install

# Optional: copy environment template
Copy-Item .env.example .env

# Start Vite development server
npm run dev
```

Frontend URL once running:
- Application: `http://127.0.0.1:5173`

---

## Running Tests & Production Build

### Backend Tests

```powershell
cd trademind-ai\backend
.\venv\Scripts\python.exe -m pytest -v
```

### Frontend Production Build

```powershell
cd trademind-ai\frontend
npm run build
```

---

## Environment Variables

| Location | Variable | Default | Purpose |
| --- | --- | --- | --- |
| `backend/.env` | `APP_NAME` | `TradeMind AI API` | API display name |
| `backend/.env` | `APP_VERSION` | `0.1.0` | API semantic version |
| `backend/.env` | `ENVIRONMENT` | `development` | Runtime environment label |
| `backend/.env` | `API_V1_PREFIX` | `/api/v1` | Versioned API path prefix |
| `backend/.env` | `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed browser origins |
| `backend/.env` | `GEMINI_API_KEY` | *(empty)* | Future Module D Gemini API key (server-side only) |
| `backend/.env` | `DATABASE_URL` | `sqlite:///./trademind.db` | Future SQLAlchemy database URI |
| `frontend/.env` | `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Base URL for FastAPI requests |

---

## Core Modules Roadmap

1. **Module A — TradingView Indicator (`indicators/`)**: Pine Script v6 non-repainting multi-timeframe indicator (EMA 9/21/50/200, RSI, MACD, ATR, S/R, breakouts, dynamic SL/TP, alerts).
2. **Module B — Strategy Backtesting Engine (`backend/`)**: Python/Pandas/NumPy engine with transaction costs, slippage, zero look-ahead bias, and chronological out-of-sample testing.
3. **Module C — ML Market Regime Analyzer (`backend/`)**: Scikit-learn K-Means clustering benchmarked against rule-based baselines to evaluate adaptive strategy performance across regimes.
4. **Module D — Trading Journal & AI Research Assistant (`backend/` + `frontend/`)**: Validated CSV trade-log ingestion, SQLite/PostgreSQL persistence, and Gemini API Q&A strictly grounded in computed results.
