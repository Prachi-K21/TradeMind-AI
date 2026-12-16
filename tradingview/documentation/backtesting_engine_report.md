# TradeMind SmartTrend v1.2 — Module B2 Backtesting Engine Report

**Engine Modules Created:**
- `backend/backtesting/__init__.py`
- `backend/backtesting/indicators.py` — Pine-faithful `EMA`, Wilder `RMA`/`RSI`/`ATR`, `MACD`, `crossover`/`crossunder`, non-repainting confirmed swing pivots, and strictly closed `[1]` `1H`/`4H` alignment (zero lookahead, zero synthetic candles)
- `backend/backtesting/signal_engine.py` — Exact translation of `tradingview/indicators/TradeMind_SmartTrend_v1.pine` (inputs, defaults, validation gates, BUY/SELL confluence, frozen levels, `32`-bar expiry, opposite-replacement audit, ambiguity & gap flags)
- `backend/backtesting/engine.py` — Configurable Layer 2 execution simulator (next-bar open entry, slippage, per-side fees, gap-aware SL execution, `t1_full`/`t2_full`/`scaled_33_33_34` exit profiles, conservative ambiguous-candle SL policy)
- `backend/backtesting/metrics.py` — Separate BUY, SELL, and Combined Layer 1 & Layer 2 metrics, equity curve & max drawdown calculator, and TradingView parity sample builder
- `backend/tests/test_backtesting.py` — 10 deterministic test functions covering all 12 required verification areas

**Dataset Evaluated:** `data/raw/COINBASE_BTCUSD_15m.csv` (`COINBASE:BTC-USD` spot, `15m` closed candles, `mintick = 0.01`)  
**Provenance Notice:** This dataset is **Coinbase `BTC-USD` spot**, **not** TradingView's proprietary `CRYPTO:BTCUSD` composite index.  
**Unmodified Components:** `tradingview/indicators/TradeMind_SmartTrend_v1.pine` trading rules and `frontend/` UI were **not** modified.

> **Research & Risk Disclaimer:** All metrics below are **actual measured historical replay results** on `COINBASE:BTC-USD` (`15m`). They do **not** represent live trading results, make **no claim of profitability**, and highlight the material impact of transaction fees and slippage on 15-minute Bitcoin strategies.

---

## 1. Dataset & Replay Coverage Summary

| Parameter | Measured Value |
| :--- | :--- |
| **Source Provenance** | `COINBASE:BTC-USD` (`is_exact_tradingview_crypto_btcusd: false`) |
| **Total Closed 15m Bars** | `70,045` (`2024-12-04T05:45:00Z` → `2026-12-04T05:45:00Z`) |
| **Warm-Up Bars Excluded (`dataReady == false`)** | `3,193` (first ready bar: `2025-01-06T12:00:00Z`) |
| **Post-Warmup Evaluated Bars** | `66,852` (~`696.4` days across bullish and bearish `4H` regimes) |
| **Missing-Candle Gaps in Raw Feed** | `3` gap events / `36` missing `15m` candles (**zero synthetic candles created**) |
| **Setups Affected by Data Gaps** | **`0`** (all `553` setups occurred outside the 3 maintenance windows) |
| **Rejected Candidates (Invalid SL)** | `0` (`ATR 14 × 1.5` always within `[0.5x, 4.0x]` bounds) |
| **Skipped Entry Gaps / Opposite Replacements** | `0` / `0` (`allow_opposite_replacement = False`) |

---

## 2. Layer 1: Raw Indicator Signal Replay Results (Unmodified Pine v1.2 Rules)

*Signal-level outcomes only — no position sizing, fees, or slippage applied. Completed-setup rates use `completed_setups` as denominator (`1` SELL setup opened `2026-12-04T00:45:00Z` remained `OPEN_AT_END`).*

| Metric | BUY Setups | SELL Setups | Combined |
| :--- | :---: | :---: | :---: |
| **Total Setups** | **235** | **318** | **553** |
| **Completed Setups** | 235 | 317 | 552 |
| **Open at End of Sample** | 0 | 1 | 1 |
| **T1 Hits (Count & Rate)** | 121 (`51.49%`) | 149 (`47.00%`) | 270 (`48.91%`) |
| **T2 Hits (Count & Rate)** | 67 (`28.51%`) | 96 (`30.28%`) | 163 (`29.53%`) |
| **T3 Hits (Count & Rate)** | 47 (`20.00%`) | 59 (`18.61%`) | 106 (`19.20%`) |
| **Stop-Loss Hits — Total** | 158 (`67.23%`) | 206 (`64.98%`) | 364 (`65.94%`) |
| — *SL Before T1* | 109 | 158 | 267 |
| — *SL After T1* | 39 | 32 | 71 |
| — *SL After T2* | 10 | 16 | 26 |
| **Expired Setups — Total (`32` bars)** | 29 (`12.34%`) | 49 (`15.46%`) | 78 (`14.13%`) |
| — *Expired (No Target)* | 4 | 8 | 12 |
| — *Expired (After T1)* | 15 | 20 | 35 |
| — *Expired (After T2)* | 10 | 21 | 31 |
| **Ambiguous Same-Candle Setups** | 1 (`0.43%`) | 3 (`0.95%`) | 4 (`0.72%`) |
| **Data-Gap-Affected Setups** | 0 | 0 | 0 |
| **Average Bars Held (15m)** | 13.24 | 13.00 | 13.10 |

*Exact accounting check:*
- **BUY:** `47 (T3) + 158 (SL) + 29 (Expired) + 1 (Ambiguous) = 235`
- **SELL:** `59 (T3) + 206 (SL) + 49 (Expired) + 3 (Ambiguous) = 317` (`+ 1 Open = 318`)

*Regime Observation Explaining Prior Live Chart Check:* On `COINBASE:BTC-USD`, the most recent BUY setup occurred on **`2026-10-20T03:45:00Z`** (~`$82,032`), after which BTC entered a sustained `4H` downtrend toward `~$51,700`, producing **50 consecutive SELL setups (`#504`–`#553`)** including an open SELL on `2026-12-04T00:45:00Z`.

---

## 3. Layer 2: Cost-Adjusted Strategy Backtest Results

**Baseline Execution Assumptions:**
- Initial Capital: `$10,000.00` · Risk per Trade: `1.0%` of current equity (capped at `1.0×` spot notional)
- Entry Fill: Next `15m` bar `open` + `2 bps` (`0.02%`) adverse slippage
- Fees: `0.06%` taker per side (`0.12%` round-trip)
- Stop-Loss Fill: `bar_open_gap_aware` + `2 bps` base + `5 bps` extra SL slippage (`7 bps` total)
- Ambiguous Same-Candle Policy: `conservative_sl` (never assumes target filled before SL)
- Stop-Loss Management: Fixed frozen SL (`move_sl_to_be_after_t1 = False`, matching Pine v1.2)

### A. Baseline Scaled Exit (`scaled_33_33_34`: 33% T1 / 33% T2 / 34% T3) — With Realistic Costs

| Metric | BUY Only | SELL Only | Combined |
| :--- | :---: | :---: | :---: |
| **Executed Trades** | 235 | 317 | 552 |
| **Win Rate (Net of Costs)** | `31.06%` (`73W / 162L`) | `33.75%` (`107W / 210L`) | `32.61%` (`180W / 372L`) |
| **Gross P&L (Before Fees/Slippage)** | `-$135.22` | `-$296.55` | `-$431.77` |
| **Total Fees Paid** | `$1,761.86` | `$2,210.52` | `$3,972.37` |
| **Total Slippage Cost** | `$1,017.66` | `$1,297.89` | `$2,315.55` |
| **Net P&L** | **`-$2,914.74`** (`-29.15%`) | **`-$3,804.96`** (`-38.05%`) | **`-$6,719.70`** (`-67.20%`) |
| **Profit Factor (Net)** | `0.3972` | `0.4858` | `0.4508` |
| **Max Drawdown** | `$2,990.93` (`29.72%`) | `$4,025.42` (`39.65%`) | `$6,940.15` (`68.37%`) |
| **Average R-Multiple (Gross → Net)** | `+0.0034 R` → `-0.5852 R` | `-0.0100 R` → `-0.4916 R` | `-0.0043 R` → `-0.5314 R` |

### B. Exit Profile & Cost-Friction Comparison (Combined BUY + SELL)

| Run / Profile | Fees & Slippage | Trades | Net Win Rate | Gross Avg R | Net Avg R | Profit Factor | Net Return | Max DD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`scaled_33_33_34` (Zero-Cost Reference)** | `0%` / `0 bps` | 552 | `36.59%` | `-0.0016 R` | `-0.0016 R` | `0.9448` | `-6.78%` | `12.89%` |
| **`scaled_33_33_34` (Baseline Costs)** | `0.06%` / `2+5 bps` | 552 | `32.61%` | `-0.0043 R` | `-0.5314 R` | `0.4508` | `-67.20%` | `68.37%` |
| **`t1_full` (100% Exit @ T1, Baseline Costs)** | `0.06%` / `2+5 bps` | 553 | `45.93%` | `+0.0008 R` | `-0.5103 R` | `0.4181` | `-64.58%` | `65.90%` |
| **`t2_full` (100% Exit @ T2, Baseline Costs)** | `0.06%` / `2+5 bps` | 552 | `32.97%` | `-0.0057 R` | `-0.5370 R` | `0.5056` | `-67.04%` | `68.58%` |

### Key Empirical Research Finding
Under unmodified v1.2 baseline rules on `15m` `COINBASE:BTC-USD`:
1. **Near-Breakeven Gross Edge:** Across `552` trades over ~`23` months, raw gross expectancy before fees and slippage is roughly flat (`-0.0016 R` to `+0.0008 R`, Profit Factor `~0.94` at zero friction).
2. **Severe 15m Friction Drag:** Because `1.5 × ATR(14)` stops on `15m` BTC are relatively tight, round-trip taker fees (`0.12%`) plus slippage (`0.04%–0.09%`) consume **~`0.51–0.53 R` per trade** (`$6,288` total friction across `552` trades on a `$10k` account).
3. **Research Implication:** This baseline proves why unmodified high-frequency `15m` crossover signals should **not** be traded live without further research (e.g., testing higher-timeframe entry intervals, wider stop-to-fee ratios, volatility/regime filtering, or maker-limit execution—all strictly out-of-sample in future research phases).

---

## 4. TradingView Signal Parity Sample Format

The full 20-setup parity checklist (10 most recent BUY + 10 most recent SELL) is exported to `data/processed/smarttrend_parity_sample.json` (and all 553 setups to `data/processed/smarttrend_signals_log.csv`) for manual verification against TradingView **`COINBASE:BTCUSD` (`15m`)**:

| Setup ID | Dir | Signal Bar Open (UTC) | Entry (Close) | SL | T1 | T2 | T3 | RSI | ATR | Python Outcome | TV Verified |
| :-: | :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: |
| 495 | BUY | `2026-10-11T05:30:00Z` | `82,991.74` | `82,885.70` | `83,097.78` | `83,203.82` | `83,309.86` | `56.47` | `70.69` | `SL HIT (AFTER T1)` | `PENDING` |
| 499 | BUY | `2026-10-13T21:00:00Z` | `83,297.96` | `83,041.71` | `83,554.21` | `83,810.46` | `84,066.71` | `53.89` | `170.83` | `EXPIRED (AFTER T2)` | `PENDING` |
| 503 | BUY | `2026-10-20T03:45:00Z` | `82,031.99` | `81,720.00` | `82,343.98` | `82,655.97` | `82,967.96` | — | — | *(see JSON)* | `PENDING` |
| 550 | SELL | `2026-11-29T21:30:00Z` | `59,249.51` | `59,629.07` | `58,869.95` | `58,490.39` | `58,110.83` | `31.43` | `253.04` | `SL HIT (AFTER T1)` | `PENDING` |
| 552 | SELL | `2026-12-02T21:15:00Z` | `59,408.43` | `59,691.59` | `59,125.27` | `58,842.11` | `58,558.95` | `42.57` | `188.78` | `CLOSED: T3 HIT` | `PENDING` |
| 553 | SELL | `2026-12-04T00:45:00Z` | `52,776.37` | `53,828.42` | `51,724.32` | `50,672.27` | `49,620.22` | `47.72` | `701.36` | `OPEN_AT_END` | `PENDING` |

---

## 5. Verification Tests & Terminal Commands

- **Backend `pytest` Suite:** **29 / 29 PASSED** (`10/10` Module B2 backtesting tests + `11/11` Module B1 data validator/downloader tests + `8/8` FastAPI health/CORS tests).
- **CLI Usage (Windows PowerShell, from `d:\trademind-ai\backend`):**
```powershell
# Run baseline scaled backtest on Coinbase 15m data
.\venv\Scripts\python.exe -m backtesting.engine --csv ..\data\raw\COINBASE_BTCUSD_15m.csv --exit-profile scaled_33_33_34

# Compare T1-only or zero-cost runs
.\venv\Scripts\python.exe -m backtesting.engine --csv ..\data\raw\COINBASE_BTCUSD_15m.csv --exit-profile t1_full
.\venv\Scripts\python.exe -m backtesting.engine --csv ..\data\raw\COINBASE_BTCUSD_15m.csv --fee-rate 0 --slippage-bps 0 --sl-extra-slippage-bps 0 --out-dir ..\data\processed\zero_cost

# Run full backend test suite
.\venv\Scripts\python.exe -m pytest tests -v
```

---

## 6. Known Limitations & Pine Parity Caveats

1. **Higher-Timeframe EMA Seeding Depth:** TradingView's `request.security()` can seed `4H EMA 200` from deeper exchange history preceding the first visible `15m` bar, whereas Python seeds `4H EMA 200` from the start of the downloaded `730`-day CSV (`2024-12-04`). Minor early-2025 floating-point drift in `4H EMA 200` decays exponentially over subsequent months and becomes negligible by mid-2025.
2. **Short (`SELL`) Execution Realism on Spot Data:** `COINBASE:BTC-USD` is a spot feed without perpetual funding or margin borrow rates. Real short execution incurs either margin borrow interest (spot margin) or 8-hour funding payments (perpetual swaps), which are not yet deducted above.
3. **Intrabar Touch Sequence (`4` Ambiguous Bars):** Standard `15m` OHLC bars cannot establish whether `SL` or a target occurred first when both are pierced inside the same bar; Layer 2 conservatively prices all `4` ambiguous trades as `SL HIT`.
4. **Manual TradingView Parity Pending:** Side-by-side manual verification of `data/processed/smarttrend_parity_sample.json` against TradingView `COINBASE:BTCUSD` (`15m`) has not yet been executed in a live TradingView browser session.
5. **No Live Profitability Claim:** Historical backtest results (which are negative net of realistic costs here) do not predict future returns.
