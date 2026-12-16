# TradeMind SmartTrend v1.2 — Historical `CRYPTO:BTCUSD` Validation Plan & Step-by-Step Testing Guide

**Reference Indicator (Unmodified):** `tradingview/indicators/TradeMind_SmartTrend_v1.pine`  
**Initial TradingView Reference Symbol:** `CRYPTO:BTCUSD`  
**Entry Timeframe:** `15m` (15-minute closed candles)  
**Confirmation Timeframes:** `1H` (`EMA 21 / 50`) and `4H` (`EMA 50 / 200`), strictly closed-bar `[1]` values  
**Status:** Validation Plan Prepared — **No historical backtest run has been executed yet. Zero historical metrics are fabricated or assumed, and no profitability is claimed.**

> **Important Scope Boundary:** This plan evaluates the **existing** TradeMind SmartTrend v1.2 trading rules without modifying them. Do not optimize, loosen thresholds, or tune parameters until baseline out-of-sample measurements are recorded.

---

## 1. Indicator Signals vs. Strategy / Backtest Results

To keep research rigorous and honest, validation is strictly separated into **two distinct layers**:

| Layer | What It Measures | What It Does **NOT** Measure |
| :--- | :--- | :--- |
| **Layer 1: Indicator Signal Validation** | Verifies that `TradeMind_SmartTrend_v1.pine` signals match the exact mathematical specification on real historical candles, checks BUY/SELL parity, and counts raw outcome events (`T1`, `T2`, `T3`, `SL`, `Expired`, `Ambiguous`) from frozen reference levels. | Does **not** measure real account P&L, drawdown, position sizing, fee drag, slippage, or funding costs. |
| **Layer 2: Strategy / Backtest Simulation** | Applies explicit execution rules (entry fill model, partial target exit weights, stop-order slippage, exchange maker/taker fees, perpetual funding rates, and capital risk per trade) in a dedicated Python Backtesting Engine (Module B) or separate TradingView `strategy()` script. | Never alters the underlying indicator rules or conflates raw hit rates with net profitability. |

---

## 2. Data Requirements & How to Obtain Data from TradingView

### A. Required Dataset Schema
Every exported CSV file used for validation must contain:
- `time`: Bar open timestamp in **UTC** (ISO-8601 or Unix seconds)
- `open`, `high`, `low`, `close`: Candle OHLC prices (preserve full tick precision of `CRYPTO:BTCUSD`, typically `mintick = 0.01` or `1.0` depending on feed—verify directly from TradingView Symbol Info)
- `volume` (optional; not required by SmartTrend v1.2 rules, useful for liquidity diagnostics)

### B. Minimum History & Warm-Up Requirements
1. **Indicator Warm-Up Exclusion:** `4H EMA 200` requires `200` completed `4H` candles (`800` hours ≈ **33.3 days**, or `3,200` `15m` bars) before `dataReady` activates. All candles during warm-up must be excluded from evaluation counts.
2. **Recommended Evaluation Window:** Target **6–12 months** (`~17,500–35,000` `15m` bars after warm-up) spanning at least one bullish `4H` regime, one bearish `4H` regime, and one range-bound regime, aiming for **≥ 30–50 setups per direction** (BUY and SELL separately) before drawing statistical conclusions.
3. **TradingView Plan Bar-Limit Awareness:**
   - TradingView Free (`~5,000` bars on `15m` ≈ **52 days**) yields only **~18–19 post-warmup days** if `4H` EMA is computed solely from exported `15m` bars.
   - TradingView Essential (`10,000` bars ≈ **104 days**), Plus/Premium (`20,000` bars ≈ **208 days**), and Ultimate (`40,000` bars ≈ **416 days**) provide progressively broader multi-regime history.
   - *Tip:* Exporting `CRYPTO:BTCUSD` `4H` and `1H` CSVs alongside `15m` allows seeding `EMA 50/200 (4H)` and `EMA 21/50 (1H)` from earlier history **and** verifying 100% alignment with TradingView's `request.security()` values.

### C. Step-by-Step: Exporting `CRYPTO:BTCUSD` Data from TradingView
1. Open TradingView and load **`CRYPTO:BTCUSD`**.
2. Set the chart timeframe to **`15m`** (verify the chart header shows `15m` and the indicator panel does **not** display `INVALID TF (USE 15M)`).
3. Scroll left as far as TradingView allows so maximum historical bars are loaded into memory.
4. Click the **Manage Layouts (`▾`)** dropdown in the top-right toolbar → click **Export chart data...**.
5. Choose:
   - **Chart:** Current `CRYPTO:BTCUSD` (`15m`)
   - **Time format:** **ISO time** (UTC)
6. Save locally under `data/raw/` (already gitignored in `.gitignore`) as:
   - `data/raw/CRYPTO_BTCUSD_15m.csv`
7. *(Recommended for MTF parity & warm-up seeding)* Repeat steps 2–6 on **`1H`** and **`4H`** for `CRYPTO:BTCUSD` and save as:
   - `data/raw/CRYPTO_BTCUSD_60m.csv`
   - `data/raw/CRYPTO_BTCUSD_240m.csv`
8. Record `syminfo.mintick` from TradingView (`Right-click chart → Symbol Info` or Data Window) and verify whether the `CRYPTO:BTCUSD` export also includes indicator plot columns (`Entry`, `SL`, `T1`, `T2`, `T3`, `Dir`) when exported with the indicator attached—these columns allow direct bar-by-bar parity checks against Python!

### D. Important Venue Caveat for `CRYPTO:BTCUSD`
`CRYPTO:BTCUSD` is a composite crypto index reference, **not** an executable order book. Once signal parity and baseline behavior are validated on `CRYPTO:BTCUSD`, run a secondary validation on the exact venue you plan to trade (e.g., spot vs. perpetual futures on a specific exchange) because wicks, spreads, fees, and funding rates differ materially across venues.

---

## 3. Non-Negotiable Validation Integrity Rules

1. **Zero Future Data Leakage:**
   - A `15m` signal at bar `t` may only read `15m` OHLC values up to bar `t` close.
   - `1H` indicators (`EMA 21`, `EMA 50`) at `15m` bar `t` must strictly come from the **most recently closed `1H` candle** whose close timestamp is `<= t_close` (equivalent to Pine's `request.security(..., [1], lookahead = barmerge.lookahead_on, gaps = barmerge.gaps_off)`).
   - `4H` indicators (`EMA 50`, `EMA 200`) at `15m` bar `t` must strictly come from the **most recently closed `4H` candle** whose close timestamp is `<= t_close`.
   - Never resample with `label="left"` without shifting closed higher-timeframe bars by 1 completed period; verify every HTF timestamp against TradingView's Data Window before running metrics.
2. **Frozen Levels:** Once a BUY or SELL setup opens on bar `t`, `Entry`, `SL`, `T1`, `T2`, and `T3` are frozen and evaluated only on subsequent bars (`bar_index > t`).
3. **Strict Same-Candle Ambiguity Policy:**
   - If a subsequent `15m` candle touches **both** `SL` and any unreached target (`T1`, `T2`, or `T3`), **never assume the target was hit before `SL`**.
   - Classify the setup strictly as **`AMBIGUOUS`**.
   - In Layer 2 (Strategy/Backtest), report both:
     - **Conservative Stress Case:** Treat all `AMBIGUOUS` setups as `SL HIT` (worst-case outcome).
     - **Excluded / Lower-TF Audit:** Inspect `1m` candles (if available) only as a clearly labeled secondary check.
4. **Neutral Expiry Accounting:**
   - Setups reaching `maxSetupBars` (default `32` closed `15m` candles = 8 hours) without hitting `SL` or `T3` are recorded as **`EXPIRED`** (`EXPIRED (TIME LIMIT)`, `EXPIRED (AFTER T1)`, or `EXPIRED (AFTER T2)`).
   - Never count an expired setup as a `T3` win or an `SL` loss in Layer 1 hit rates. In Layer 2 backtesting, mark expired residual position size to market at the expiry candle's close (plus exit fee and slippage).
5. **Separate BUY and SELL Evaluation:**
   - Always compute and report BUY and SELL metrics in separate columns/tables so strong performance in one market regime never masks weakness in the opposite direction.

---

## 4. Metrics & Reporting Schema (No Fabricated Numbers)

All historical runs must populate this exact schema using actual measured counts (all values below are blank placeholders pending real data):

### A. Layer 1 — Indicator Signal Outcome Matrix (`CRYPTO:BTCUSD`, `15m`)

| Metric | BUY Setups | SELL Setups | Combined | Formula / Definition |
| :--- | :---: | :---: | :---: | :--- |
| **Evaluation Period (UTC)** | `TBD` | `TBD` | `TBD` | First post-warmup bar to last bar |
| **Total Confirmed Setups ($N$)** | `TBD` | `TBD` | `TBD` | Count of valid confirmed setups opened |
| **T1 Hit Count & Rate** | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | Setups reaching `T1` before `SL` / `Ambiguous` / `Expired` ÷ $N$ |
| **T2 Hit Count & Rate** | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | Setups reaching `T2` before `SL` / `Ambiguous` / `Expired` ÷ $N$ |
| **T3 Hit Count & Rate** | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | Setups completing full `T3` (`CLOSED: T3 HIT`) ÷ $N$ |
| **Stop-Loss Hit Count & Rate (Total)** | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | All `SL HIT` closures ÷ $N$ |
| — *SL Before T1* | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `CLOSED: SL HIT (BEFORE T1)` ÷ $N$ |
| — *SL After T1* | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `CLOSED: SL HIT (AFTER T1)` ÷ $N$ |
| — *SL After T2* | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `CLOSED: SL HIT (AFTER T2)` ÷ $N$ |
| **Expired Setups (Total)** | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | All `EXPIRED` closures ÷ $N$ (broken down: No Target / After T1 / After T2) |
| **Ambiguous Same-Candle Outcomes** | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `TBD` (`TBD%`) | `CLOSED: AMBIGUOUS (SL & TARGET SAME BAR)` ÷ $N$ |
| **Rejected Candidates (Invalid SL)** | `TBD` | `TBD` | `TBD` | Candidates blocked by min/max ATR stop gate |
| **Active / Open at End of Sample** | `TBD` | `TBD` | `TBD` | Excluded from completed-rate denominator and reported separately |

*Cross-check invariant:* For every direction,
$$\text{T3 Hit} + \text{SL Hit (Total)} + \text{Expired (Total)} + \text{Ambiguous} + \text{Open at Sample End} = N$$
*(Note: `T1 Hit` and `T2 Hit` are cumulative milestone rates, since a single setup can hit `T1`, then `T2`, then `T3` or `SL`.)*

### B. Layer 2 — Configurable Execution, Fee & Slippage Assumptions (Strategy / Backtest Only)

Because `TradeMind_SmartTrend_v1.pine` outputs 3 targets (`1R`, `2R`, `3R`) and does not enforce a single execution model, Layer 2 backtesting must explicitly configure and report:

| Parameter | Default Baseline Assumption | Stress-Test Assumption | Notes |
| :--- | :--- | :--- | :--- |
| **Entry Fill Model** | Next `15m` bar `open` + slippage | Next `15m` bar `open` + 2× slippage | Avoids assuming frictionless fill at exact signal candle `close` |
| **Taker Fee (Per Side)** | `0.06%` (`0.12%` round-trip) | `0.10%` (`0.20%` round-trip) | Configurable per exchange tier (spot vs. perpetual futures) |
| **Slippage (Entry & Targets)** | `0.02%` per fill | `0.05%` per fill | Market/stop orders experience wider slippage than resting limits |
| **Stop-Loss Extra Slippage** | `0.05%` on SL trigger | `0.10%` on SL trigger | Accounts for volatility spikes at stop cascades |
| **Perpetual Funding (Optional)** | `0.01%` per 8h interval | `0.03%` per 8h interval | Required when evaluating short (`SELL`) execution on perpetual swaps |
| **Exit Allocation Policy** | Tested across 3 explicit profiles: **(1)** 100% exit at `T1`, **(2)** 100% exit at `T2`, **(3)** 33%/33%/34% scaling across `T1/T2/T3` with fixed `SL` | Compare fixed `SL` vs. move-SL-to-BE after `T1` | Must be explicitly stated — raw hit rates alone cannot determine net P&L |
| **Ambiguous Bar Policy** | Conservative: count as `SL HIT` | Exclude vs. count as `SL HIT` | Never assume target filled before `SL` |

Layer 2 outputs (all `TBD` until executed): Net Return (`%`), Expectancy (`R` per trade gross & net of fees), Profit Factor, Max Drawdown (`%`), Sharpe Ratio, Average Hold Duration (bars), and Fee/Slippage Drag (`%` of gross P&L) — reported separately for **BUY**, **SELL**, and **Combined**.

---

## 5. Step-by-Step Historical Validation Guide

### Step 1: Lock Baseline Settings in TradingView
1. Open `CRYPTO:BTCUSD` on the **`15m`** chart with `TradeMind_SmartTrend_v1.pine` (v1.2 unmodified) attached.
2. Verify all indicator settings are at default baseline:
   - `Enforce 15-Minute Entry Chart Timeframe = ON`
   - `Higher Timeframe = 4H (240)`, `Intermediate Timeframe = 1H (60)`
   - `4H / 1H / 15M EMA Cross / RSI / MACD Confirmations = ON`
   - `Strict Modes / RSI Cap / MACD Zero-Line = OFF`
   - `Stop-Loss Method = ATR-Based`, `ATR = 14`, `Multiplier = 1.5`, `Min = 0.5x`, `Max = 4.0x`
   - `T1 = 1.0R`, `T2 = 2.0R`, `T3 = 3.0R`
   - `Enable Maximum Setup Duration Expiry = ON`, `Max Setup Duration = 32`
   - `Allow Opposite Signal to Replace Active Setup = OFF`, `Cooldown = 2`
3. Confirm the dashboard shows neither `INVALID CONFIG` nor `INVALID TF (USE 15M)`.

### Step 2: Export Historical Data from TradingView
1. Scroll left on `CRYPTO:BTCUSD` (`15m`) to load maximum chart history, then export CSV to `data/raw/CRYPTO_BTCUSD_15m.csv` (UTC ISO timestamps).
2. Export `1H` and `4H` CSVs (`CRYPTO_BTCUSD_60m.csv`, `CRYPTO_BTCUSD_240m.csv`) for warm-up seeding and MTF alignment verification.
3. Log exact date range, bar count, and `syminfo.mintick` in the validation run metadata.

### Step 3: Parity Check (TradingView Chart vs. Python Replay)
Before trusting any aggregate metrics:
1. Sample at least **5 historical BUY setups** (from a bullish `4H` window) and **5 historical SELL setups** (from a bearish `4H` window) directly on the TradingView `CRYPTO:BTCUSD` `15m` chart (using Bar Replay or scrolling left and inspecting the green/red `plotshape` triangles and Data Window).
2. Verify that the Python validation runner reproduces **100% of sampled setups** on the exact same UTC candle timestamp with matching `Entry`, `SL`, `T1`, `T2`, `T3`, and outcome (`T1/T2/T3/SL/Expired/Ambiguous`).
3. If any discrepancy exists (e.g., UTC `4H` candle boundary offset or EMA seeding difference), resolve the data-alignment discrepancy before computing statistics.

### Step 4: Run Layer 1 (Indicator Signal Evaluation)
1. Run the Python validator over the entire post-warmup `CRYPTO:BTCUSD` `15m` dataset without altering any trading rules.
2. Export a per-setup trade log CSV (`setup_id`, `direction`, `signal_time_utc`, `entry`, `sl`, `t1`, `t2`, `t3`, `risk`, `atr`, `rsi`, `t1_hit_time`, `t2_hit_time`, `t3_hit_time`, `exit_time_utc`, `outcome_status`, `bars_held`).
3. Populate the **Layer 1 Outcome Matrix** separately for BUY, SELL, and Combined, plus a regime breakdown (Bullish 4H vs. Bearish 4H vs. Transition/Choppy).

### Step 5: Run Layer 2 (Strategy / Backtest Cost & Sensitivity Evaluation)
1. Using the exact same signal log from Step 4, simulate net performance under the configurable fee, slippage, funding, and target-scaling profiles in Section 4B.
2. Run a sensitivity check comparing:
   - Gross (0 fees/slippage) vs. Baseline costs vs. Stress-test costs
   - `AMBIGUOUS` setups treated as `SL HIT` vs. inspected on `1m` data
   - `ATR-Based` stop vs. `Swing Structure` stop (separate comparison run — never mixed into baseline)
3. Record all findings honestly, including failure modes, drawdown clusters, and regimes where signals underperform.

### Step 6: Document Results & Decide Next Research Actions
- Record measured metrics in `tradingview/documentation/indicator_audit_report.md` (with exact dataset hash/date range and cost assumptions).
- Only after baseline validation is complete and documented should any parameter or filter hypothesis be tested—strictly using an out-of-sample split to avoid overfitting.
