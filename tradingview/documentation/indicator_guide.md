# TradeMind SmartTrend – BTC Intraday v1.2 (Final Specification Guide)

**Indicator File:** `tradingview/indicators/TradeMind_SmartTrend_v1.pine`  
**Platform:** TradingView (`Pine Script v6` Overlay Indicator)  
**Asset & Style:** Bitcoin — Intraday (BUY & SELL)  
**Default Timeframes:** Entry `15m` (chart default) · Intermediate `1H` (`60`) · Higher `4H` (`240`)  
**Market / Exchange:** Market-independent (uses active TradingView chart symbol via `syminfo.tickerid`)

> **Research & Risk Disclaimer:** TradeMind SmartTrend is a technical analysis and strategy research indicator, **not** an automated trading bot or financial advice. Signals do **not** guarantee accuracy, target achievement, or profitability. Live execution will differ from reference close levels due to bid-ask spread, slippage, exchange fees, liquidity, and perpetual funding rates.

---

## 1. Market Independence & Exchange / Instrument Differences

TradeMind SmartTrend **never hardcodes** `BTCUSDT` or any specific exchange. It binds dynamically to the active chart through `syminfo.tickerid` and displays the active exchange prefix and ticker (`syminfo.prefix:syminfo.ticker`, falling back to `syminfo.ticker` if no exchange prefix is provided).

### Why Different Exchanges and Instruments Produce Different Signals
Bitcoin trades across many spot exchanges, perpetual swap venues, and regulated futures markets. Applying this indicator to different charts can produce **different signal timestamps, stop distances, and target hits** because:
1. **Price Feed & Wick Variance:** Spot feeds (e.g., Coinbase, Kraken, Binance Spot) and derivatives feeds (e.g., Binance Perpetuals, Bybit, OKX, CME Futures) have distinct order books, liquidity depth, and liquidation wicks—affecting `EMA`, `RSI`, `MACD`, `ATR`, and whether a candle touches `SL` or `T1/T2/T3`.
2. **Tick Size Differences:** Minimum price increments (`syminfo.mintick`) vary across venues (`0.01`, `0.1`, `0.5`, `1.0`, `5.0`). The indicator automatically rounds `Entry`, `SL`, `T1`, `T2`, and `T3` to the open chart's `syminfo.mintick`.
3. **Spot vs. Perpetual Futures Cost & Execution Differences:**
   - **Spot** has maker/taker fees and bid-ask spread, no funding rate, and usually requires margin/borrowing to short (`SELL` signals).
   - **Perpetual Futures** support native `BUY` (long) and `SELL` (short) execution, have different maker/taker fee tiers, carry periodic **funding rates** (typically every 8 hours), track a **mark price / liquidation engine** separate from last-traded price, and can experience basis divergence from spot during volatility spikes.
   - **Never assume** a strategy tested on one venue or instrument type translates identically to another. Always select the exact exchange/contract you intend to research and model venue-specific costs in Python backtesting (Module B).

---

## 2. Intraday BUY / SELL Signal Rules

All parameters and filter toggles are configurable in TradingView Settings. Under default settings, the indicator strictly enforces the confirmed intraday specification on closed `15m` candles (`barstate.isconfirmed`) once all indicator series have warmed up (`dataReady == true`):

### BUY Signal (All 6 Conditions Required)
1. **4H Higher Timeframe:** Confirmed closed `4H` bar has **`EMA 50 > EMA 200`**.
2. **1H Intermediate Confirmation:** Confirmed closed `1H` bar has **`EMA 21 > EMA 50`**.
3. **15M Entry Trigger:** **`EMA 9` crosses above `EMA 21`** (`ta.crossover`).
4. **Momentum (RSI):** Entry **`RSI(14) > 50`**.
5. **Momentum (MACD):** Entry **`MACD line > Signal line`** (`12, 26, 9`).
6. **Candle Confirmation & Valid Stop:** Confirmed `15m` candle close + stop distance passes min/max ATR validation.

### SELL Signal (All 6 Conditions Required)
1. **4H Higher Timeframe:** Confirmed closed `4H` bar has **`EMA 50 < EMA 200`**.
2. **1H Intermediate Confirmation:** Confirmed closed `1H` bar has **`EMA 21 < EMA 50`**.
3. **15M Entry Trigger:** **`EMA 9` crosses below `EMA 21`** (`ta.crossunder`).
4. **Momentum (RSI):** Entry **`RSI(14) < 50`**.
5. **Momentum (MACD):** Entry **`MACD line < Signal line`** (`12, 26, 9`).
6. **Candle Confirmation & Valid Stop:** Confirmed `15m` candle close + stop distance passes min/max ATR validation.

### WAIT / NO TRADE
Whenever `4H` and `1H` trends disagree, momentum conditions conflict (e.g., `RSI == 50.0` or `MACD == Signal`), indicator warm-up is incomplete, or the calculated stop distance fails validation, the dashboard displays **`WAIT / NO TRADE`** (or `WAIT / NO TRADE (CONFLICT)`) and suppresses signal generation.

### Optional Stricter Filters (Default `OFF`)
For research comparisons, you can optionally enable stricter rules in Settings without editing code:
- **`4H Strict Mode`**: Also requires closed `4H` price above `EMA 50` (BUY) / below `EMA 50` (SELL).
- **`1H Strict Mode`**: Also requires closed `1H` price vs `EMA 21` and `1H RSI(14)` alignment (`> 50` / `< 50`).
- **`Cap Extreme RSI`**: Rejects extended entries above `75` (BUY) or below `25` (SELL).
- **`Require MACD Zero-Line Alignment`**: Requires `MACD > 0` for BUY and `MACD < 0` for SELL.

---

## 3. Entry & Stop-Loss Methodology

### Reference Entry
- **Formula:** $\text{Entry} = \text{round\_to\_mintick}(\text{close})$ on the confirmed signal candle.
- **Execution Note:** Reference close is an analytical anchor, not a guaranteed live fill price.

### Stop-Loss Methods (`6. Stop-Loss & Validation Settings`)
- **Method A — ATR-Based Stop Loss (Default):** Uses `ATR(14)` and multiplier `1.5` (`slAtrMult`):
  - **BUY:** $\text{SL} = \text{round\_to\_mintick}(\text{Entry} - \text{ATR}_{14} \times 1.5)$
  - **SELL:** $\text{SL} = \text{round\_to\_mintick}(\text{Entry} + \text{ATR}_{14} \times 1.5)$
- **Method B — Swing-Structure Stop Loss (Optional):** Uses non-repainting confirmed swing pivots (`ta.pivotlow` / `ta.pivothigh`, default `left = 5`, `right = 3`) plus an optional ATR buffer (`0.25 × ATR`):
  - **BUY:** $\text{SL} = \text{round\_to\_mintick}(\text{Confirmed Swing Low} - \text{ATR}_{14} \times 0.25)$
  - **SELL:** $\text{SL} = \text{round\_to\_mintick}(\text{Confirmed Swing High} + \text{ATR}_{14} \times 0.25)$

### Stop-Distance Validation Gate
Every candidate setup must satisfy:
1. $\text{Risk} > 0$, $\text{Entry} > 0$, and $\text{SL} > 0$ (and all targets $> 0$).
2. $\text{Risk} \ge \text{ATR}_{14} \times \text{Min Valid Stop Distance}$ (default `0.5x ATR`).
3. $\text{Risk} \le \text{ATR}_{14} \times \text{Max Valid Stop Distance}$ (default `4.0x ATR` — rejects excessively wide stops).

If any check fails (or no confirmed swing pivot exists under Method B), the candidate setup is **rejected** and logged in the panel footer (`Last candidate rejected: invalid SL distance`).

---

## 4. Target Calculations (T1, T2, T3)

Default risk multiples: **`T1 = 1R`**, **`T2 = 2R`**, **`T3 = 3R`** (independently configurable). All levels are computed independently for BUY and SELL, rounded with `math.round_to_mintick()`, and **frozen** at confirmation:

- **BUY:** $\text{Risk} = \text{Entry} - \text{SL}$
  $$T_1 = \text{Entry} + 1.0 \times \text{Risk}, \quad T_2 = \text{Entry} + 2.0 \times \text{Risk}, \quad T_3 = \text{Entry} + 3.0 \times \text{Risk}$$
- **SELL:** $\text{Risk} = \text{SL} - \text{Entry}$
  $$T_1 = \text{Entry} - 1.0 \times \text{Risk}, \quad T_2 = \text{Entry} - 2.0 \times \text{Risk}, \quad T_3 = \text{Entry} - 3.0 \times \text{Risk}$$

### Worked Verification Examples (`ATR = 400.0`, `SL = 1.5 × ATR = 600.0`, `mintick = 0.1`)
- **BUY:** Entry `90,000.0` → **SL `89,400.0`** → **T1 `90,600.0`** → **T2 `91,200.0`** → **T3 `91,800.0`**
- **SELL:** Entry `91,000.0` → **SL `91,600.0`** → **T1 `90,400.0`** → **T2 `89,800.0`** → **T3 `89,200.0`**

---

## 5. Multi-Timeframe Safety & Repainting Risks

### How Zero-Repainting Is Enforced
1. **Completed Higher-Timeframe Bars Only:** Both `1H` and `4H` series are fetched via `request.security(syminfo.tickerid, effTf, fn(), gaps = barmerge.gaps_off, lookahead = barmerge.lookahead_on)` where `fn()` explicitly indexes `[1]` (the most recently **closed** higher-timeframe candle). No incomplete higher-timeframe candle or future bar close is ever accessed.
2. **Closed Entry Candles Only:** New signals and lifecycle evaluations execute strictly inside `barstate.isconfirmed` checks, so intrabar flickering cannot create ghost historical signals.
3. **Confirmed Swing Pivots Only:** `ta.pivotlow` / `ta.pivothigh` only populate after `swingRightBars` closed candles confirm the pivot.
4. **Timeframe Clamping Protection:** If you view the indicator on a chart timeframe higher than `1H` or `4H` (e.g., `1D`), lower requested timeframes are automatically clamped up to the chart timeframe (`TF Clamped`) to prevent invalid lower-timeframe `request.security()` behavior.

### Trade-Off: Completed-Candle Delay
Prioritizing **signal stability over early repainting alerts** introduces an intentional, well-defined delay:
- A `1H` EMA 21/50 cross that happens mid-hour is recognized only after that `1H` candle closes (up to 45 minutes later on a `15m` chart).
- A `4H` EMA 50/200 cross that happens mid-block is recognized only after that `4H` candle closes (up to 3h 45m later on a `15m` chart).
- Because of this delay, historical chart markers match what would have actually fired in real time.

---

## 6. Signal Lifecycle & Ambiguity Handling

Once a setup confirms, its `Entry`, `SL`, `T1`, `T2`, and `T3` values are **frozen** in `var` state and never recalculated when ATR or price changes:
- **Active Setup:** Tracks `ACTIVE BUY` / `ACTIVE SELL` and extends horizontal level lines across subsequent bars.
- **Target Progression:** Evaluates subsequent confirmed candles (`bar_index > activeStartBar`):
  - Touching `T1` marks `T1 [HIT]` (`ACTIVE (T1 HIT)`).
  - Touching `T2` marks `T2 [HIT]` (`ACTIVE (T2 HIT)`).
  - Touching `T3` marks `T3 [HIT]` and closes the setup (`CLOSED: T3 HIT`).
- **Stop-Loss Hit:** Closes the setup and records whether SL occurred before T1 (`CLOSED: SL HIT (BEFORE T1)`), after T1, or after T2.
- **Same-Candle Ambiguous Touch:** If a single `15m` candle touches **both** `SL` and an unreached target (`T1`, `T2`, or `T3`), standard OHLC candle data cannot determine which price occurred first intrabar. The indicator **does not assume sequence**—it closes the setup as **`CLOSED: AMBIGUOUS (SL & TARGET SAME BAR)`** and plots an amber `AMBIGUOUS` marker.
- **Post-Completion Eligibility:** After a setup closes and `minBarsCooldown` closed bars elapse (never opening on the exact closing candle), the engine can open the next valid BUY or SELL setup.

---

## 7. Signal Dashboard Layout

The on-chart panel (`infoTable`, 16 rows) displays all required intraday research fields:

| Row | Field Displayed | Details |
| :--- | :--- | :--- |
| 0 | **Selected BTC Ticker & Exchange** | `EXCHANGE:TICKER (Chart TF)` via `syminfo.prefix` + `syminfo.ticker` |
| 2 | **15M Trend** | Entry timeframe `EMA 9/21` (`Bullish` / `Bearish` / `Neutral`) |
| 3 | **1H Trend** | Confirmed `1H EMA 21/50` (`Bullish` / `Bearish` / `Neutral`) |
| 4 | **4H Trend** | Confirmed `4H EMA 50/200` (`Bullish` / `Bearish` / `Neutral`) |
| 5 | **Signal (`BUY / SELL / WAIT`)** | `BUY SIGNAL`, `SELL SIGNAL`, `WAIT / NO TRADE`, or `WARMING UP (WAIT)` |
| 6 | **Lifecycle Status** | `ACTIVE BUY/SELL`, `ACTIVE (T1/T2 HIT)`, `CLOSED: T3/SL/AMBIGUOUS` |
| 7 | **RSI** | Numeric `RSI(14)` value + directional zone (`Bullish` / `Bearish` / `Neutral`) |
| 8 | **MACD Status** | `Bullish (MACD > Sig)`, `Bearish (MACD < Sig)`, or `Neutral` |
| 9 | **ATR** | Tick-formatted `ATR(14)` + active Stop-Loss method |
| 10–14 | **Entry / SL / T1 / T2 / T3** | Frozen tick-rounded prices with `[HIT]` tags on reached targets |
| 15 | **Footer Notice** | Rejection notice (if last candidate failed SL validation) or execution disclaimer |

---

## 8. Historical Signal Inspection Mode (Optional, Read-Only)

### Why the Live Dashboard Does Not Follow Mouse Hover
TradingView's Pine Script v6 executes sequentially bar-by-bar and renders on-chart `table` panels on `barstate.islast`. **Pine Script has no crosshair cursor listener or mouse-click event API**, so an on-chart dashboard cannot automatically refresh when you click or hover an older candle. *(Note: TradingView's built-in **Data Window** does update on hover for `Entry`/`SL`/`T1`/`T2`/`T3`/`Dir`, and hovering over a chart `BUY`/`SELL` label reveals its tooltip.)*

To inspect any older historical candle safely and deterministically — without unreliable workarounds, future data leakage, or fabricated values — TradeMind SmartTrend provides **two read-only historical inspection methods**:

### Method A: In-TradingView Timestamp Inspection (`10. Historical Signal Inspection`)
1. Open Indicator Settings and scroll to **`10. Historical Signal Inspection`**.
2. Check **`Enable Historical Signal Inspection Mode`** (default: **`OFF`**).
3. Set **`Inspect Historical Candle Timestamp (UTC)`** to the date and time of the closed 15-minute candle you want to inspect.
4. Click **OK**. The matching closed historical bar is subtly highlighted on the chart (cyan tint) and the dashboard switches into a clearly distinct **amber-accented `HISTORICAL INSPECTION` mode**:
   - **Header & Footer:** Clearly labeled **`HISTORICAL INSPECTION · <SYMBOL> (15M)`** and **`HISTORICAL MODE · Live status hidden (disable in Settings)`** so historical snapshots can never be confused with live status.
   - **Fields Displayed:** Exact **`Time (UTC)`**, **`15M` / `1H` / `4H` trends** at that bar, **`RSI (14)`**, **`MACD (L/S)`** status and values, **`ATR (14)`**, and **`Hist. Signal`**:
     - If a confirmed signal fired on that exact bar: displays **`HIST SIGNAL: BUY`** or **`HIST SIGNAL: SELL`** along with the frozen **`Entry`**, **`SL`**, **`T1`**, **`T2`**, and **`T3`**.
     - If **no signal fired** on that bar (or the timestamp falls outside loaded chart history / inside a missing-candle gap): displays **`NO SIGNAL ON SELECTED BAR`** and shows **`—`** for Entry, SL, T1, T2, and T3 (never leaks the latest live/active setup levels and never snaps across gaps).
5. Uncheck **`Enable Historical Signal Inspection Mode`** to immediately return to the live dashboard.

### Method B: Python Historical Signal Lookup (Full 2-Year Dataset)
For timestamps older than TradingView's visible chart history (~5,000 bars / ~52 days on TradingView Free), use the read-only Python lookup CLI in `backend/backtesting/inspector.py`:

```powershell
cd d:\trademind-ai\backend
.\venv\Scripts\python.exe -m backtesting.inspector --time "2025-01-18T11:45:00Z"
```

This prints a JSON historical snapshot (`mode: "HISTORICAL_INSPECTION"`, `is_live_status: false`) containing the exact UTC timestamp, `BUY`/`SELL` or `"NO SIGNAL ON SELECTED BAR"`, `entry`, `sl`, `t1`, `t2`, `t3`, `trend_15m`, `trend_1h`, `trend_4h`, `rsi`, `macd_line`, `macd_signal`, and `macd_status`, computed strictly on `df.iloc[: bar_index + 1]` (zero future data leakage).

> **Invariance Guarantee:** Both inspection methods are strictly read-only observers. They never modify trading rules, indicator parameters, alerts, or backtesting results.

---

## 9. Alerts & TradingView Installation

### Alerts
- **Dynamic `alert()` (Recommended):** Create Alert → Condition: `TradeMind SmartTrend - BTC Intraday v1.2` → **`Any alert() function call`**. Emits `alert.freq_once_per_bar_close` payloads with exchange+ticker, timeframe, direction, Entry, SL, T1, T2, and T3.
- **Named `alertcondition()` Hooks (8 total):** Dedicated conditions for `BUY Signal`, `SELL Signal`, `Stop Loss Hit`, `T1 Hit`, `T2 Hit`, `T3 Hit`, `Ambiguous Bar`, and `Setup Expired` using `{{exchange}}:{{ticker}}`, `{{interval}}`, and Data-Window `{{plot("Entry")}}` / `SL` / `T1` / `T2` / `T3`. Set Trigger to **`Once Per Bar Close`**.

### Installation / Update Steps
1. Open your preferred Bitcoin chart on TradingView and set the chart timeframe to **`15m`**.
2. Open **Pine Editor**, paste the contents of `tradingview/indicators/TradeMind_SmartTrend_v1.pine`, click **Save**, and click **Add to chart** (or **Update on chart**).

---

## 10. Known Limitations

1. **Completed Higher-Timeframe Lag:** Non-repainting `1H` and `4H` reads update only on completed bars; fast intraday reversals appear after HTF bar close.
2. **Intrabar Sequencing on Single Candles:** OHLC bars cannot resolve whether `SL` or a target was touched first inside the same bar; such bars are explicitly flagged `AMBIGUOUS` and require 1m/tick inspection or tick-level backtesting.
3. **Warm-Up Period:** `4H EMA 200` requires 200 completed `4H` candles (~33.3 days of BTC history) before `dataReady` activates.
4. **No Cost/Slippage Simulation on Chart:** Chart levels reflect raw reference prices without spread, fees, slippage, or funding. Evaluate statistical expectancy in the Python Backtesting Engine (Module B) before any live capital decisions.
5. **No Guarantee of Performance:** Technical confluence filters reduce noise in trending regimes but experience whipsaws during prolonged range-bound consolidation.
