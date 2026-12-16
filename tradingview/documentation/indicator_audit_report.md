# TradeMind SmartTrend v1.2 — Independent Code Review & Audit Report

**Audited Indicator:** `tradingview/indicators/TradeMind_SmartTrend_v1.pine` (`Pine Script v6`, 1,258 lines)  
**Verification Harness:** Local static Pine Script v6 structural audit + 17 deterministic mathematical, lifecycle, validation, and alert-integrity test cases  
**TradingView Live Compilation Status:** **NOT performed in TradingView Pine Editor** (all findings below are from static source-code inspection and deterministic Python mirror simulation; live compilation in TradingView is still required before production chart deployment).

> **Research & Risk Disclaimer:** This indicator is a technical analysis and strategy research tool only. It is **not** financial advice or an automated trading system, and it makes **no claim of profitability or guaranteed accuracy**.

---

## 1. Summary of Changes Made

| # | Area | Issue Found in Pre-Review v1.2 | Fix Applied in `TradeMind_SmartTrend_v1.pine` |
| :-: | :--- | :--- | :--- |
| 1 | **15M Entry Timeframe Enforcement** | Indicator silently generated signals on any chart timeframe (`5m`, `1H`, `1D`, etc.) as if it were `15m`. | Added `enforce15mEntryTf` (default `true`) and `is15mChart = timeframe.isintraday and (chartSecs == 900)`. When `not chartTfValid`, all new signals are blocked and the panel displays **`INVALID TF (USE 15M)`** with **`Chart is <TF> · Switch to 15M`**. `1H` and `4H` inputs remain configurable. |
| 2 | **Target Ordering Validation** | No guard prevented invalid target multiples such as `T1 >= T2` or `T2 >= T3`, or tick-rounded target collapse. | Added `targetsOrderValid = (tp1Mult > 0.0) and (tp1Mult < tp2Mult) and (tp2Mult < tp3Mult)` at global config level AND inside `f_computeValidatedPlan()`, plus post-rounding monotonic checks (`sl < entry < t1 < t2 < t3` for BUY; `sl > entry > t1 > t2 > t3 > 0` for SELL). Invalid ordering blocks signals, suppresses target display, and shows **`INVALID CONFIG`**. |
| 3 | **Input Relationship Validation** | No checks for `MACD fast < slow`, `minStopAtrMult < maxStopAtrMult`, `rsiBullMin >= rsiBearMax`, `EMA fast < slow`, or `ITF <= HTF`. | Added `macdOrderValid`, `stopBoundsValid`, `rsiThreshValid`, `emaOrderValid`, `tfOrderValid`, and prioritized `configErrorMsg`. Added safe MACD fallback lengths (`safeMacdFast`, `safeMacdSlow`) so `ta.macd()` cannot throw a runtime error while `configValid == false` blocks all signals. |
| 4 | **Maximum Setup Duration & Expiry** | Active setups stayed open indefinitely if neither `SL` nor `T3` was reached. | Added `enableSetupExpiry` (default `true`) and `maxSetupBars` (default `32` closed candles = 8h on `15m`). Evaluates price hits first; if still unresolved at `barsElapsed >= maxSetupBars`, closes neutrally as **`EXPIRED (TIME LIMIT)`** / **`EXPIRED (AFTER T1)`** / **`EXPIRED (AFTER T2)`** (never labeled profitable or losing), freezes line endpoints, plots a neutral **`EXPIRED`** label, and enforces `minBarsCooldown` post-expiry. |
| 5 | **Explicit Opposite-Signal Replacement** | When `allowOppositeReplacement` was enabled, replacing an active setup silently overwrote its frozen Entry/SL/T1/T2/T3. | Kept `allowOppositeReplacement` default `false`. When enabled, snapshots the prior setup into `repEv*` before overwriting, increments `replacedCount`, logs `lastReplacedLog`, plots an explicit **`REPLACED BUY`** / **`REPLACED SELL`** label whose tooltip preserves the old setup's frozen Entry/SL/T1/T2/T3 and target progress, updates status to **`ACTIVE BUY (REPLACED SELL)`** / **`ACTIVE SELL (REPLACED BUY)`**, and emits a dedicated **`PREVIOUS SETUP REPLACED`** dynamic `alert()` carrying the old setup's frozen prices. |
| 6 | **Alert Isolation & Optional Lifecycle Alerts** | A single shared `evEntry/Sl/T1/T2/T3` snapshot risked letting a new setup's prices overwrite an old setup's `T1`/`T2` alert if opposite replacement triggered on the same bar. | Split snapshots strictly into `exitEv*` (existing/closing setup), `repEv*` (replaced setup), and `entryEv*` (new setup). Blocked new setup openings (including opposite replacement) on any bar where `anyLifecycleEv` (`SL/T1/T2/T3/Ambiguous/Expired`) occurred so Data-Window `plotEntry/Sl/T1/T2/T3/Dir` belong strictly to one setup per bar. Enforced `barstate.isconfirmed` on all `fire*` flags and added optional **`Ambiguous Bar`** and **`Setup Expired`** alert toggles + `alertcondition()` hooks (8 total). |
| 7 | **Dashboard Accuracy & Priority** | Panel needed sharper distinction between trend alignment, active confirmed setup, invalid timeframe, invalid configuration, and completed/expired states. | Implemented strict Signal Banner hierarchy: `INVALID CONFIG` → `INVALID TF (USE 15M)` → `WARMING UP (WAIT)` → `ACTIVE BUY SETUP` / `ACTIVE SELL SETUP` → `WAIT / NO TRADE (CONFLICT)` → `WAIT / NO TRADE`. Trend rows never trigger a `BUY`/`SELL` banner without a confirmed active setup; active duration (`X/32 bars`) is displayed when expiry is enabled; invalid configs suppress level rows (`—`). |
| 8 | **Filter-Aware MTF Conflict Banner** | `signalBanner` showed `WAIT / NO TRADE (CONFLICT)` whenever `mtfAlignment == 0`, even when `useHtfConfirm` or `useItfConfirm` was disabled. | Replaced unconditional `mtfAlignment == 0` with `mtfConflict = mtfFiltersEnabled and (not mtfBullAligned) and (not mtfBearAligned)` evaluated strictly over enabled MTF filters. If both filters are OFF, no MTF conflict warning is shown; if only one is ON, conflict status depends solely on that enabled filter. BUY/SELL gates and layout remain unchanged. |

---

## 2. Independent Static Pine Script v6 Audit Results

Static verification checked `tradingview/indicators/TradeMind_SmartTrend_v1.pine` directly:

- **Declaration & Syntax:** `//@version=6`, `indicator(...)` (not `strategy()`), balanced `()` and `[]` across all 1,258 lines, zero indented global-scope-only calls (`plot`, `plotshape`, `alertcondition`).
- **Market Independence:** Zero occurrences of hardcoded `BTCUSDT` or exchange names (`BINANCE`, `COINBASE`, `BYBIT`, `OKX`, `KRAKEN`, `DERIBIT`); uses `syminfo.tickerid`, `syminfo.prefix`, and `syminfo.ticker`.
- **Non-Repainting MTF Calls:** Exactly `2` `request.security()` calls (`4H` and `1H`), both using `[1]` closed-bar tuples with `gaps = barmerge.gaps_off` and `lookahead = barmerge.lookahead_on`.
- **Dashboard Table Bounds:** `3 × 16` table (`rows = 16`, `columns = 3`), `12` `table.merge_cells()` spans guarded by one-time `tableInitialized`, `34` `table.cell()` calls covering every row `0..15` with zero out-of-bounds indices.
- **Alerts & Plots:** `8` global `alertcondition()` hooks (`BUY`, `SELL`, `SL`, `T1`, `T2`, `T3`, `Ambiguous`, `Expired`), all gated by `barstate.isconfirmed`; `6` global Data-Window `plot()` calls wired to mutually exclusive `plotEntry`, `plotSl`, `plotT1`, `plotT2`, `plotT3`, `plotDir`.

---

## 3. Mathematical & Behavioral Test Suite (17 / 17 Passed)

### A. Mathematical BUY & SELL Target Calculations

- **BUY Formula** (`mintick = 0.1`, `Close = 90,000.0`, `ATR(14) = 400.0`, `SL = 1.5 × ATR`):
  - $\text{Entry} = 90,000.0$, $\text{Risk} = 400.0 \times 1.5 = 600.0$
  - $\text{SL} = 90,000.0 - 600.0 = 89,400.0$
  - $T_1 = 90,600.0\ (1R)$, $T_2 = 91,200.0\ (2R)$, $T_3 = 91,800.0\ (3R)$
  - Ordering verified: $89,400.0 < 90,000.0 < 90,600.0 < 91,200.0 < 91,800.0$ (**PASS**).
- **SELL Formula with Non-Integer Tick Rounding** (`mintick = 0.5`, `Close = 84,321.4`, `ATR(14) = 317.33`, `SL = 1.5 × ATR`):
  - $\text{Entry} = \text{round}_{0.5}(84,321.4) = 84,321.5$
  - $\text{Raw SL} = 84,321.5 + (317.33 \times 1.5) = 84,797.495 \rightarrow \text{SL} = \text{round}_{0.5}(84,797.495) = 84,797.5$
  - $\text{Risk} = 84,797.5 - 84,321.5 = 476.0$
  - $T_1 = 83,845.5\ (1R)$, $T_2 = 83,369.5\ (2R)$, $T_3 = 82,893.5\ (3R)$
  - Ordering verified: $84,797.5 > 84,321.5 > 83,845.5 > 83,369.5 > 82,893.5 > 0$ (**PASS**).

### B. Complete 17-Case Verification Matrix

| Case | Category | Test Scenario | Verified Result |
| :-: | :--- | :--- | :--- |
| **01** | BUY Math | BUY ATR 1.5× stop, `T1/T2/T3`, strict monotonic ordering | **PASS** |
| **02** | SELL Math | SELL ATR 1.5× stop with `0.5` tick rounding & strict descending ordering | **PASS** |
| **03** | Target Ordering | Invalid multiples `(2,2,3)`, `(2.5,2,3)`, `(1,3,2.5)`, `(1,2,2)` | **PASS** — blocked, `INVALID CONFIG`, targets never computed |
| **04** | MACD Validation | `macdFastLen = 26 >= macdSlowLen = 12` | **PASS** — blocked with `Invalid MACD: require Fast < Slow` |
| **05** | Stop Bounds | `minStopAtrMult = 4.0 >= maxStopAtrMult = 3.0` | **PASS** — blocked with `Invalid Stop Bounds: require Min < Max` |
| **06** | RSI / EMA / TF | `rsiBullMin < rsiBearMax`, `emaFast >= emaMid`, `ITF > HTF` | **PASS** — all rejected with specific config warnings |
| **07** | 15M Chart TF | Charts on `5M` (`300s`), `1H` (`3600s`), `1D` (`86400s`) with `enforce15mEntryTf = true` vs opt-out | **PASS** — blocked with `INVALID TF (USE 15M)` by default; allowed when explicitly disabled |
| **08** | Setup Expiry | Unresolved setup hits `maxSetupBars = 5`; check neutral label, alert, and 2-bar post-expiry cooldown | **PASS** — `EXPIRED (TIME LIMIT)`, optional alert fires with frozen prices, bar +1 blocked, bar +2 allowed |
| **09** | Final-Bar Target | `T3` hits on exact `barsElapsed == maxSetupBars` candle | **PASS** — resolves honestly to `CLOSED: T3 HIT`, not false expiry |
| **10** | SL / T1 / T2 / T3 | `BUY` → `T1` (with changed ATR) → `T2` → `SL` | **PASS** — all 4 alerts carry identical original frozen prices; status `CLOSED: SL HIT (AFTER T2)` |
| **11** | Replacement OFF | Opposite `SELL` while `BUY` is active (`allowOppositeReplacement = false`) | **PASS** — ignored, original `BUY` preserved |
| **12** | Replacement ON | Opposite `SELL` while `BUY` is active (`allowOppositeReplacement = true`) | **PASS** — emits `PREVIOUS SETUP REPLACED` with old `BUY` prices, then `SELL SIGNAL` with new `SELL` prices |
| **13** | Collision Guard | `T1` hit AND opposite `SELL` on the same bar with replacement ON | **PASS** — emits `T1 HIT` with old `BUY` prices only; blocks same-bar replacement so plots/alerts never mix |
| **14** | Duplicate Alerts | Unconfirmed intrabar bar, re-touched `T1`, duplicate `BUY` while active | **PASS** — fires only `["BUY SIGNAL", "T1 HIT"]` with zero duplicates |
| **15** | Ambiguous Alert | Same-bar `SL` + `T1` touch with `enableAmbiguousAlert` OFF vs ON | **PASS** — silent when OFF; fires `AMBIGUOUS BAR` with frozen prices when ON |
| **16** | Dashboard Accuracy | Bullish 4H/1H trend without confirmed setup, active setup, then post-SL completed state | **PASS** — shows `WAIT / NO TRADE` when no setup is active, `ACTIVE BUY SETUP` only when confirmed active, then `WAIT / NO TRADE` + `CLOSED: SL HIT (BEFORE T1)` |
| **17** | Filter-Aware MTF Conflict | All 4 `(useHtfConfirm, useItfConfirm)` toggle states with opposite, aligned, and neutral trends | **PASS** — both OFF never shows conflict; single ON checks only that enabled TF; both ON checks both TFs |

---

## 4. Remaining Limitations & Known Risks

1. **Live TradingView Pine Editor Compilation Pending:** Because this environment has no TradingView runtime compiler, syntax and runtime behavior were verified statically and via a deterministic Python mirror—not compiled on TradingView servers. Always verify clean compilation in TradingView's Pine Editor on a live `15m` BTC chart before enabling alerts.
2. **Completed Higher-Timeframe Delay:** Non-repainting `1H` and `4H` checks use `[1]` closed candles, introducing up to 45 minutes (`1H`) or 3h 45m (`4H`) lag during sudden trend reversals in exchange for zero repainting.
3. **Intrabar Sequencing Ambiguity:** Standard OHLC candles cannot determine whether `SL` or `T1/T2/T3` occurred first when both are touched inside a single `15m` bar; such setups are closed as `AMBIGUOUS` rather than assumed.
4. **Named `alertcondition()` vs. Dynamic `alert()` for Replacement Notices:** On an opposite-replacement bar, `PREVIOUS SETUP REPLACED` (carrying the old setup's frozen prices) is emitted via dynamic `alert()` (`Any alert() function call`) and recorded on the chart label/status row, while named `alertcondition()` hooks only expose a single `{{plot("Entry")}}` series per bar (bound cleanly to the new `BUY`/`SELL` signal). Users who enable `allowOppositeReplacement` should use **`Any alert() function call`** to receive both the replacement record and the new setup alert.
5. **Exchange / Instrument Variance & Unmodeled Trading Costs:** Spot and perpetual futures feeds across exchanges differ in wicks, tick size, spreads, fees, slippage, and funding rates. Chart reference close levels do not model live fill friction or guarantee profitability.
6. **Warm-Up Requirement:** `4H EMA 200` requires 200 completed `4H` bars (~33.3 days) before `dataReady` activates.

---

## 5. BUY Signal Symmetry & Reachability Audit (`CRYPTO:BTCUSD` 15m Observation)

### Audit Verdict: **No Bug Found — BUY Logic Is Exact Mirror of SELL and Fully Reachable**
A full line-by-line audit of `tradingview/indicators/TradeMind_SmartTrend_v1.pine` confirmed **zero code defects, zero unintended asymmetry, and zero unreachable conditions** in the BUY signal pipeline. Existing signal logic was **not modified**.

### Why No BUY Signal Appeared on the Observed `CRYPTO:BTCUSD` (15m) Chart
Every required BUY gate was legitimately `false` under the observed live market regime:
1. **4H Trend Bearish (`EMA 50 < EMA 200`):** `htfBuyOk == false`.
2. **1H Trend Bearish (`EMA 21 < EMA 50`):** `itfBuyOk == false`.
3. **15M Trend Bearish (`EMA 9 < EMA 21`):** `trigBuyOk == false` (no bullish `ta.crossover(ema9, ema21)`).
4. **RSI = `43.1` (`< 50`):** `rsiBuyOk == false`.
5. **MACD Bearish (`MACD < Signal`):** `macdBuyOk == false`.
6. **Active SELL Setup Open (`allowOppositeReplacement == false`):** `canOpenBuy == false` while an existing setup remains active.

Additionally, two normal chart-display factors can hide older historical BUY setups when visually scanning a `15m` chart:
- **Sustained Bearish 4H Regime:** If `4H EMA 50 < EMA 200` persisted across the visible weeks, BUY signals are intentionally suppressed throughout that downtrend.
- **Bounded Label Pool (`maxSignalLabels = 25`):** Signal text labels (`BUY`/`SELL`) share the 25-label pool with outcome labels (`T1 HIT`, `T2 HIT`, `SL HIT`, `EXPIRED`). Older `"BUY"` text labels can age out while **green upward `plotshape` triangles** below historical BUY candles remain visible.

### Side-by-Side BUY vs. SELL Symmetry Matrix

| Stage | BUY Expression (`TradeMind_SmartTrend_v1.pine`) | Inverse SELL Expression | Symmetry |
| :--- | :--- | :--- | :---: |
| **4H HTF** | `ema50Val > ema200Val` (+ optional `c > ema50Val`) → `htfTrend == 1` | `ema50Val < ema200Val` (+ optional `c < ema50Val`) → `htfTrend == -1` | Exact |
| **1H ITF** | `ema21Val > ema50Val` (+ optional `c > ema21Val and rsiV > bullMin`) → `itfTrend == 1` | `ema21Val < ema50Val` (+ optional `c < ema21Val and rsiV < bearMax`) → `itfTrend == -1` | Exact |
| **15M Trigger** | `ta.crossover(ema9, ema21)` (or `ema9 > ema21` if cross disabled) | `ta.crossunder(ema9, ema21)` (or `ema9 < ema21` if cross disabled) | Exact |
| **15M RSI** | `rsiVal > rsiBullMin` (`50.0`) (+ optional `<= 75.0`) | `rsiVal < rsiBearMax` (`50.0`) (+ optional `>= 25.0`) | Exact |
| **15M MACD** | `macdLine > macdSignal` (+ optional `macdLine > 0.0`) | `macdLine < macdSignal` (+ optional `macdLine < 0.0`) | Exact |
| **Stop Loss** | `entry - atr * 1.5` (or `swingLow - atr * 0.25`); `risk = entry - sl` | `entry + atr * 1.5` (or `swingHigh + atr * 0.25`); `risk = sl - entry` | Exact |
| **Targets** | `entry + risk * m_k`; validates `sl < entry < t1 < t2 < t3` | `entry - risk * m_k`; validates `sl > entry > t1 > t2 > t3 > 0` | Exact |
| **Eligibility** | `candidateBuy and not anyLifecycleEv` + cooldown / replacement gate | `candidateSell and not anyLifecycleEv` + cooldown / replacement gate | Exact |

### End-to-End Real-Indicator OHLC Reachability & Mirror Tests (All Passed)
Using true Pine-equivalent `EMA(9/21/50/200)`, Wilder `RSI(14)`, `MACD(12,26,9)`, and Wilder `ATR(14)` computed on deterministic BTC OHLC series (`mintick = 0.1`):

| Scenario | Market Path | Triggered Bar & Computed Values | Result |
| :--- | :--- | :--- | :---: |
| **Scenario A (BUY)** | Bullish `4H`/`1H` + 220-bar uptrend → 15-bar pullback → bullish resumption | **BUY @ Bar 242:** `Entry 85,105.0`, `SL 84,718.2`, `T1 85,491.8`, `T2 85,878.6`, `T3 86,265.4` (`Risk 386.8`, `ATR 257.89`, `RSI 65.1`, `MACD-Sig +115.59`) | **PASS** |
| **Scenario B (SELL)** | Exact mirror Bearish `4H`/`1H` + 220-bar downtrend → 15-bar bounce → breakdown | **SELL @ Bar 242:** `Entry 89,895.0`, `SL 90,281.8`, `T1 89,508.2`, `T2 89,121.4`, `T3 88,734.6` (`Risk 386.8`, `ATR 257.89`, `RSI 34.9`, `MACD-Sig -115.59`) | **PASS** |
| **Mirror Check** | Compare Scenario A vs. Scenario B | Same trigger bar (`242`), exact `RSI_buy + RSI_sell == 100.0`, identical `Risk (386.8)` and `ATR (257.89)` | **PASS** |
| **Scenario C (Bearish MTF + Bounce)** | Bearish `4H`/`1H` during 15M bullish bounce (mirrors `CRYPTO:BTCUSD`) | Pullback fires `SELL @ Bar 225`; bullish bounce at bar 242 produces **0 BUY** signals | **PASS** |
| **Scenario D (Conflict → WAIT)** | Bullish `4H` vs. Bearish `1H` | Pure **WAIT / NO TRADE** (`0` BUY, `0` SELL) | **PASS** |

*Note: All existing 17 static audit and deterministic test cases were re-run after this audit and passed (`17/17 PASS`). Local verification only — no TradingView compilation or real-market accuracy claim is made.*

---

## 6. Historical `CRYPTO:BTCUSD` Validation Plan (Prepared — Pending Data Export)

A dedicated step-by-step historical validation protocol has been prepared in **`tradingview/documentation/btcusd_validation_plan.md`** without modifying any trading rules in `TradeMind_SmartTrend_v1.pine`.

### Key Protocol Commitments
- **Reference Symbol & Timeframe:** `CRYPTO:BTCUSD` on `15m` closed candles, with strictly closed-bar `[1]` `1H` and `4H` alignment (zero future leakage).
- **Separate BUY & SELL Evaluation:** Total setups, `T1`/`T2`/`T3` hit rates, `SL` hit rates (`Before T1`, `After T1`, `After T2`), `Expired` counts, and `Ambiguous` same-candle outcomes will be measured and reported separately for BUY and SELL (plus combined totals).
- **Strict Ambiguity & Expiry Accounting:** Same-candle `SL` + target touches are **never** assumed to hit target first (`AMBIGUOUS`, stressed conservatively as `SL HIT` in Layer 2); expired setups are never counted as wins or losses.
- **Two-Layer Separation:**
  - **Layer 1 (Indicator Signal Validation):** Parity verification against TradingView's `CRYPTO:BTCUSD` chart + raw signal outcome rates (no P&L claims).
  - **Layer 2 (Strategy / Backtest Evaluation):** Configurable next-bar open fills, maker/taker fees (`0.06%` baseline / `0.10%` stress per side), entry/SL slippage, optional perpetual funding, and explicit `T1/T2/T3` exit-allocation rules.
- **Data Acquisition:** Export `CRYPTO:BTCUSD` `15m` (plus optional `1H` and `4H` for warm-up seeding and MTF parity verification) from TradingView via **`Layout menu (▾) → Export chart data...`** in UTC ISO format into `data/raw/` (gitignored).
- **Current Run Status:** **Not yet executed.** Zero historical performance figures have been generated or assumed; no profitability is claimed.

---

## 7. Historical Signal Inspection Mode Audit (Read-Only Extension)

### Architectural Determination
Pine Script v6 **cannot reliably detect a user's live mouse hover or arbitrary click on a chart candle** (there is no cursor/click event API, and on-chart `table` panels render on `barstate.islast`). Rather than implementing an unreliable workaround, two deterministic, non-repainting, strictly read-only alternatives were implemented:

1. **In-TradingView Timestamp Inspection (`tradingview/indicators/TradeMind_SmartTrend_v1.pine`, 1,424 lines):**
   - Added Group **`10. Historical Signal Inspection`** with `enableHistInspect` (default **`false`**) and `inspectTimeUtc = input.time(defval = timestamp("01 Jan 2026 00:00 +0000"), ...)` (intentionally without `confirm = true` so adding the indicator never interrupts live workflow).
   - Captures the exact matching closed historical candle forward-only (`isInspectedBar = enableHistInspect and barstate.isconfirmed and (time <= inspectTimeUtc) and (inspectTimeUtc < inspectBarEndMs)`) using fixed intraday bar duration (`time + chartSecs * 1000`) so missing-candle gaps never match or snap.
   - Displays a visually distinct amber-accented **`HISTORICAL INSPECTION`** panel showing exact UTC timestamp (`str.format_time(..., "UTC")`), `15M`/`1H`/`4H` trends, `RSI`, `MACD (L/S)`, `ATR`, and either **`HIST SIGNAL: BUY`/`SELL`** with frozen `Entry`/`SL`/`T1`/`T2`/`T3` or **`NO SIGNAL ON SELECTED BAR`** with `—` for all trade levels (never leaking live trade status).
   - Preserves all existing trading rules, input parameters/defaults, 2 non-repainting `request.security()` calls, 6 Data-Window `plot()` calls, 8 `alertcondition()` hooks, and live dashboard behavior when `enableHistInspect == false`.
2. **Python Historical Signal Lookup (`backend/backtesting/inspector.py`):**
   - Read-only CLI & library lookup (`inspect_historical_bar`) over the full 2-year local dataset (`70,045` bars), strictly slicing `df.iloc[: bar_index + 1]` before indicator computation and signal replay to guarantee zero future data leakage and zero backtest invariance drift.

### Validation Results
- **Automated Test Suite (`pytest`):** **`42 / 42` tests passed** (`8.88s`):
  - `test_historical_inspection.py` (`7/7` passed): static Pine Script v6 audit (`68` bounded `table.cell()` calls across Historical + Live branches, balanced delimiters, global-scope plots/alerts/bgcolor, zero hardcoded venues, exact `"NO SIGNAL ON SELECTED BAR"` & UTC formatting invariants) + BUY/SELL/non-signal/gap/out-of-range/zero-future-leakage/real-Coinbase tests.
  - `test_backtesting.py` (`16/16` passed), `test_data_validator.py` (`11/11` passed), `test_health.py` (`8/8` passed).
- **Live TradingView Compilation Status:** **NOT performed in TradingView Pine Editor** in this environment; verify clean compilation on a live TradingView `15m` chart before live use.
