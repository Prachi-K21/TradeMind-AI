# TradeMind AI — Architecture Notes

## Architectural Separation

- **Frontend (`frontend/`)**: React + Vite + Tailwind CSS SPA responsible strictly for research workflows, data visualization, input validation feedback, and API presentation. Contains no API secrets and performs no unverified financial calculations.
- **Backend (`backend/`)**: FastAPI application responsible for data ingestion, validation, technical/backtesting computations (Pandas/NumPy), ML regime detection (Scikit-learn), persistence (SQLAlchemy on SQLite -> PostgreSQL), and server-side Gemini API orchestration.
- **TradingView Indicators (`indicators/`)**: Independent Pine Script v6 scripts executed inside TradingView; tracked alongside research specifications in the web app.

## Day 1 Foundation Decisions

1. **Versioned API Routing**: All API routes live under `/api/v1` (with `/health` exposed as a convenience liveness alias) to support backward-compatible evolution across the 30-day MVP.
2. **Environment-Driven CORS**: Allowed origins are parsed from `CORS_ORIGINS` rather than hardcoded wildcards (`*`), restricting browser access to explicitly configured frontend origins.
3. **Strict Empirical Integrity**: All unimplemented modules and disconnected financial instruments render explicit `Unavailable` / `Not Configured` / `Planned` states with provenance fields (`Data Provider`, `Instrument`, `Exchange/Benchmark`, `Timeframe`, `Timezone`, `Historical Range`, `Data Freshness`) instead of fabricated metrics.
4. **Shared Health Telemetry**: A single `useBackendHealth` hook drives both the global top-bar status pill and detailed diagnostic cards on Overview and Settings, avoiding duplicate polling loops.

## Planned Evolution

- **Day 2–7**: Licensed historical dataset ingestion adapters + metadata provenance schema + Market Analysis charting.
- **Day 8–14**: Module A (Pine Script v6 indicator) + Module B (Backtesting engine with cost/slippage modelling and unit tests).
- **Day 15–22**: Module C (Scikit-learn K-Means market regime detector + rule-based baseline comparison + regime-strategy matrix).
- **Day 23–30**: Module D (SQLite trading journal CSV upload + empirical behavioural analytics + Gemini AI research assistant).
