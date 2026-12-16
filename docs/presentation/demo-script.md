# TradeMind AI — 3–5 Minute Live Demonstration Script

**Target Duration:** ~4 minutes (fits cleanly within a 3–5 minute college viva, demo day, or portfolio walkthrough)  
**Pre-Demo Setup:** Start FastAPI on `http://127.0.0.1:8000` and Vite on `http://127.0.0.1:5173`. Confirm `backend/.env` has a valid `GEMINI_API_KEY` if you plan to ask a live question (or reopen an existing saved thread if running offline).

---

## 1. Opening & Project Introduction (0:00 – 0:30)

`[Open Dashboard at http://127.0.0.1:5173/]`

> "Hi everyone. Today I'm presenting **TradeMind AI**, a Multi-Asset Trading Intelligence and Strategy Research Platform.
>
> Before I show the interface, I want to clarify one important boundary up front: TradeMind AI is strictly a **historical research and analytics platform**. It is not a broker, not an automated trading bot, and it does not stream live market prices. Right now, it runs on a static historical dataset of **70,045 15-minute Bitcoin (BTC-USD) candles** from Coinbase spanning **December 2024 to December 2026**."

---

## 2. Problem Statement & Motivation (0:30 – 1:00)

`[Stay on Dashboard — point briefly to the "Static Historical Snapshot (Not Live)" badge and topbar status]`

> "The motivation for building this came from four common flaws in retail trading tools:
> 1. Visual indicators often repaint or hide historical losses.
> 2. Naive backtests ignore exchange fees, slippage, and capital caps, making losing strategies look profitable.
> 3. Machine learning models in finance frequently suffer from lookahead bias and data leakage.
> 4. Generic AI chatbots hallucinate prices and statistics when asked about trading data.
>
> TradeMind AI solves these by keeping **Python as the single source of truth**, enforcing strict chronological causality, reporting honest cost-adjusted performance—even when it's negative—and grounding an AI research assistant strictly in verified local artifacts."

---

## 3. Technology Stack & Architecture (1:00 – 1:25)

`[Briefly hover over the left sidebar showing the 6 primary pages and Advanced Research]`

> "On the engineering side, the frontend is built with **React 19, Vite 6, Tailwind CSS v4, and Recharts**, using route-level lazy loading across 11 routes. The backend is a **FastAPI** server with 29 endpoints, **Pandas and NumPy** for causal backtesting, **scikit-learn** for K-Means market-regime clustering, **SQLite** for research journals and chat history, a **TradingView Pine Script v6** indicator, and Google's official **`google-genai`** SDK for the AI assistant."

---

## 4. Dashboard & Historical Market Analysis (1:25 – 2:00)

`[On Dashboard, highlight the Latest Historical Signal card (ST-0553), Latest Available Market Condition card, and BTC-USD chart]`

> "On the Dashboard, you immediately see the latest confirmed historical signal—**ST-0553**, a SELL setup from `2026-12-04 00:45 UTC` with its Entry, Stop Loss, and three targets—next to the latest completed-candle market regime (**Bearish Trending · High Volatility** at `2026-12-04 05:45 UTC`), and the real Coinbase BTC-USD close-price chart.
>
> Notice the asset tabs at the top right—Gold, Nifty 50, Bank Nifty, and Coal are listed in our multi-asset universe, and if I click one, the UI explicitly tells you no feed is connected instead of faking prices."

`[Click Gold briefly to show the honest "Not Connected" state, then click Bitcoin]`  
`[Navigate to Market Analysis (/markets)]`

> "In **Market Analysis**, users can inspect the full historical chart and search across all **553 generated signal setups**. Clicking **Inspect** on any row opens the exact RSI, MACD, ATR, multi-timeframe trends, and associated market regime at that candle."

`[Click Inspect on ST-0553 to show the inline signal details panel]`

---

## 5. Strategy Performance & Honest Backtesting (2:00 – 2:40)

`[Navigate to Strategy Performance (/performance)]`

> "Next is **Strategy Performance**, powered by our corrected Module B5 backtesting engine. Notice two deliberate design choices here:
> - First, we separate **553 generated signal setups** from **552 closed backtest trades**, because the final setup is still open at the end of the dataset.
> - Second, BUY-only, SELL-only, and Combined are simulated as **three independent `$10,000` compounding accounts** under a strict 1× spot capital cap that reserves entry fees, with realistic Coinbase fees (`0.06%` per side) and slippage.
>
> And we report the real numbers honestly: after costs, the combined strategy returns **`-67.18%`** with a **`0.45`** profit factor and **`68.34%`** max drawdown. If I toggle to **Before Costs**, the combined return is **`-6.78%`** (`0.94` profit factor)—proving empirically that this intraday strategy has no raw edge and that fees and slippage compound the loss dramatically."

`[Click "Before Costs", pause 2 seconds, then switch back to "After Costs"]`

---

## 6. ML Market Regime Classification (2:40 – 3:15)

`[Navigate to Advanced Research (/advanced), then click Market Regime Model Lab (/market-regimes)]`

> "Under Advanced Research, our **Market Regime Model Lab** (Module B8.1) uses unsupervised **K-Means clustering (`k = 3`)** on **11 strictly causal completed-candle features** to classify historical BTC conditions into descriptive trend and volatility regimes.
>
> To prevent data leakage, `StandardScaler` and K-Means are fit strictly on the chronological first 70% of bars, and we validate stability using non-overlapping expanding windows aligned with the Hungarian algorithm. We also explicitly disclose in Section 8 that the 30% evaluation split contributed to selecting `k = 3`, so it is **not an independent holdout**, and clustering is strictly **descriptive—never a price predictor**. Also, clicking **Train & Save Model** opens a confirmation dialog to prevent accidental artifact overwrites."

`[Scroll briefly to Section 8 "Not an Independent Holdout" banner, then click "Train & Save Model" -> click "Cancel"]`

---

## 7. Gemini AI Research Assistant & Research Journal (3:15 – 4:00)

`[Navigate to AI Research Assistant (/ai-assistant)]`

> "Now let's look at the **AI Research Assistant**, built with Google's `google-genai` SDK (`gemini-3.5-flash-lite`). Every question goes through FastAPI—the API key stays strictly in `backend/.env`, never in React. Before calling Gemini, our B9.1 grounding layer fetches real signals, B5 performance, B8.1 regimes, and journal notes from Python, wraps them as untrusted data to resist prompt injection, and sends a stateless request with **`store=False`**. Let's ask it a question."

`[Ask Gemini a question, e.g. click "What does a 0.45 profit factor mean?" or reopen the saved thread "what is the price of bitcoin now?"]`  
`[Expand the "Evidence & Data Sources" panel beneath the reply]`

> "Notice how it explains the exact computed numbers without inventing live prices, and every reply attaches an expandable **Evidence & Data Sources** panel listing the model, latest historical candle timestamp, consulted sources, and known limitations. Chat is also protected by a per-IP rate limiter (`10` requests per minute)."

`[Navigate to Research Journal (/journal)]`

> "Finally, the **Research Journal** stores structured notes in **SQLite** with full CRUD, search, tags, and optional signal-ID links (`ST-xxxx`), which the AI assistant can also pull into context when you ask about your notes."

---

## 8. Limitations, Future Work & Closing (4:00 – 4:30)

`[Navigate briefly to Settings (/settings) showing live /api/v1/health subsystem statuses]`

> "To wrap up with complete transparency on current limitations:
> - Market data is currently a static BTC-USD historical snapshot; the other 4 assets are future scope.
> - Python-to-TradingView parity is still **UNVERIFIED** across our 20 stratified samples (ready for manual review in the Signal Inspector).
> - And because authentication, multi-user ownership, and server-side protection on `POST /api/regimes/train` are not yet implemented, this is a single-user local research application—not ready for public production deployment.
>
> Next steps would be completing TradingView parity checks, adding a nested untouched ML holdout, implementing user authentication with PostgreSQL, and adding CI tests.
>
> Overall, TradeMind AI demonstrates end-to-end full-stack engineering, rigorous financial accounting, leakage-aware ML validation, and grounded LLM integration—backed by **98 passing automated backend tests**. Thank you, and I'd be happy to take your questions."
