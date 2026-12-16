# TradeMind SmartTrend v1.2 — TradingView vs. Python Signal Parity Report (Module B3)

**Reference Pine Indicator (Unmodified):** `tradingview/indicators/TradeMind_SmartTrend_v1.pine`  
**Python Replay Engine:** `backend/backtesting/` (`indicators.py`, `signal_engine.py`, `engine.py`, `metrics.py`, `parity.py`)  
**Dataset Used:** `data/raw/COINBASE_BTCUSD_15m.csv` (`COINBASE:BTC-USD` spot, `70,045` closed `15m` candles, `2024-12-04T05:45:00Z` → `2026-12-04T05:45:00Z`)  
**Matching TradingView Chart for Parity:** **`COINBASE:BTCUSD` (`15m`)** *(do not compare against composite `CRYPTO:BTCUSD`, which is a different feed)*  
**Machine-Readable Exports (gitignored):**
- `data/processed/smarttrend_parity_sample.json`
- `data/processed/smarttrend_parity_template.csv`

---

## 1. Honest Verification Status & Baseline Backtest Reminder

| Parity Verification Status | Count |
| :--- | :---: |
| **Verified Matches (Confirmed in Live TradingView)** | **0 / 20** |
| **Verified Mismatches** | **0 / 20** |
| **Unverified Samples (Pending Manual TradingView Inspection)** | **20 / 20** |

> **Zero Fabricated Results:** No TradingView comparison values have been filled in or assumed. Every sample below is explicitly marked **`UNVERIFIED`** until manually checked on a live `COINBASE:BTCUSD` (`15m`) TradingView chart.
>
> **Unchanged Baseline Backtest Reality:** As documented in `tradingview/documentation/backtesting_engine_report.md`, unmodified SmartTrend v1.2 rules produced **`-6.78%`** (`PF 0.9448`, `-0.0016 R`) at zero cost and **`-67.20%`** (`PF 0.4508`, `-0.5314 R`, `$6,287.92` total fee/slippage drag across `552` trades) under realistic `0.06%` taker fees + slippage on `COINBASE:BTC-USD` `15m`. **No trading rules were altered and no parameters were optimized in Module B3.**

---

## 2. Stratified 20-Signal Historical Sample (10 BUY + 10 SELL Across 14 Months)

*All timestamps are **candle open time in UTC** (confirmed candle closes 15 minutes later). All signals satisfy `configValid`, `15m` chart enforcement, `dataReady`, `4H` & `1H` closed-bar alignment, `15M` EMA 9/21 crossover, `RSI(14)`, and `MACD(12,26,9)`.*

### A. 10 Representative BUY Signals

| # | Setup ID | UTC Candle Open (Close `+15m`) | Entry | SL | T1 (`1R`) | T2 (`2R`) | T3 (`3R`) | 15M / 1H / 4H | RSI(14) | MACD (Line / Sig / Hist) | ATR(14) | Python Outcome | TV Free (`<=52d`) |
| :-: | :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: |
| 1 | `9` | `2025-01-18T11:45:00Z` | `103,538.57` | `102,966.12` | `104,111.02` | `104,683.47` | `105,255.92` | Bull / Bull / Bull | `54.74` | `-35.93 / -133.00 / +97.08` | `381.63` | `EXPIRED (AFTER T2)` | Replay / Paid |
| 2 | `102` | `2025-05-12T06:30:00Z` | `104,350.90` | `103,957.34` | `104,744.46` | `105,138.02` | `105,531.58` | Bull / Bull / Bull | `59.80` | `-3.91 / -44.41 / +40.50` | `262.37` | `CLOSED: T3 HIT` | Replay / Paid |
| 3 | `143` | `2025-07-03T05:15:00Z` | `109,157.75` | `108,861.71` | `109,453.79` | `109,749.83` | `110,045.87` | Bull / Bull / Bull | `56.90` | `-8.65 / -52.28 / +43.63` | `197.36` | `CLOSED: T3 HIT` | Replay / Paid |
| 4 | `197` | `2025-09-13T19:45:00Z` | `115,860.71` | `115,639.59` | `116,081.83` | `116,302.95` | `116,524.07` | Bull / Bull / Bull | `56.87` | `-26.88 / -66.16 / +39.28` | `147.41` | `EXPIRED (AFTER T1)` | Replay / Paid |
| 5 | `367` | `2026-04-16T16:00:00Z` | `74,684.96` | `74,128.58` | `75,241.34` | `75,797.72` | `76,354.10` | Bull / Bull / Bull | `56.71` | `-44.72 / -121.86 / +77.13` | `370.92` | `SL HIT (BEFORE T1)` | Replay / Paid |
| 6 | `449` | `2026-07-31T01:00:00Z` | `65,124.25` | `64,871.69` | `65,376.81` | `65,629.37` | `65,881.93` | Bull / Bull / Bull | `65.03` | `+29.78 / +19.84 / +9.94` | `168.37` | `SL HIT (BEFORE T1)` | Replay / Paid |
| 7 | `497` | `2026-10-12T04:30:00Z` | `83,994.65` | `83,738.36` | `84,250.94` | `84,507.23` | `84,763.52` | Bull / Bull / Bull | `65.11` | `+17.89 / +13.30 / +4.59` | `170.86` | `SL HIT (BEFORE T1)` | Near Edge (~53d) |
| 8 | `498` | `2026-10-13T14:15:00Z` | `83,554.64` | `83,129.22` | `83,980.06` | `84,405.48` | `84,830.90` | Bull / Bull / Bull | `56.34` | `+8.89 / -10.24 / +19.13` | `283.62` | `SL HIT (BEFORE T1)` | **Yes (`<=52d`)** |
| 9 | `501` | `2026-10-14T12:00:00Z` | `83,757.32` | `83,466.97` | `84,047.67` | `84,338.02` | `84,628.37` | Bull / Bull / Bull | `63.23` | `+6.20 / -26.44 / +32.64` | `193.57` | `SL HIT (BEFORE T1)` | **Yes (`<=52d`)** |
| 10 | `504` | `2026-10-21T07:15:00Z` | `82,999.99` | `82,771.51` | `83,228.47` | `83,456.95` | `83,685.43` | Bull / Bull / Bull | `64.30` | `+6.80 / -15.20 / +22.00` | `152.32` | `CLOSED: T3 HIT` | **Yes (`<=52d`)** |

### B. 10 Representative SELL Signals

| # | Setup ID | UTC Candle Open (Close `+15m`) | Entry | SL | T1 (`1R`) | T2 (`2R`) | T3 (`3R`) | 15M / 1H / 4H | RSI(14) | MACD (Line / Sig / Hist) | ATR(14) | Python Outcome | TV Free (`<=52d`) |
| :-: | :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: |
| 11 | `1` | `2025-01-09T02:15:00Z` | `94,417.38` | `95,089.17` | `93,745.59` | `93,073.80` | `92,402.01` | Bear / Bear / Bear | `44.41` | `+18.65 / +93.69 / -75.04` | `447.86` | `EXPIRED (AFTER T2)` | Replay / Paid |
| 12 | `59` | `2025-03-17T06:15:00Z` | `82,894.38` | `83,271.56` | `82,517.20` | `82,140.02` | `81,762.84` | Bear / Bear / Bear | `40.15` | `+26.20 / +94.27 / -68.07` | `251.45` | `SL HIT (BEFORE T1)` | Replay / Paid |
| 13 | `209` | `2025-09-28T10:45:00Z` | `109,413.15` | `109,548.17` | `109,278.13` | `109,143.11` | `109,008.09` | Bear / Bear / Bear | `44.09` | `-3.73 / +5.05 / -8.78` | `90.01` | `SL HIT (AFTER T1)` | Replay / Paid |
| 14 | `264` | `2025-11-19T15:30:00Z` | `90,640.00` | `91,330.89` | `89,949.11` | `89,258.22` | `88,567.33` | Bear / Bear / Bear | `38.46` | `-55.45 / -9.22 / -46.23` | `460.60` | `CLOSED: T3 HIT` | Replay / Paid |
| 15 | `318` | `2026-02-03T09:15:00Z` | `77,875.47` | `78,422.96` | `77,327.98` | `76,780.49` | `76,233.00` | Bear / Bear / Bear | `39.56` | `-38.22 / +11.17 / -49.39` | `364.99` | `SL HIT (BEFORE T1)` | Replay / Paid |
| 16 | `404` | `2026-06-01T04:15:00Z` | `73,300.66` | `73,602.56` | `72,998.76` | `72,696.86` | `72,394.96` | Bear / Bear / Bear | `39.21` | `-20.99 / -4.59 / -16.40` | `201.27` | `CLOSED: T3 HIT` | Replay / Paid |
| 17 | `463` | `2026-08-16T20:15:00Z` | `63,024.66` | `63,098.04` | `62,951.28` | `62,877.90` | `62,804.52` | Bear / Bear / Bear | `44.44` | `+6.33 / +19.31 / -12.98` | `48.92` | `CLOSED: T3 HIT` | Replay / Paid |
| 18 | `505` | `2026-10-25T05:45:00Z` | `80,500.48` | `80,655.80` | `80,345.16` | `80,189.84` | `80,034.52` | Bear / Bear / Bear | `38.99` | `+14.97 / +63.19 / -48.21` | `103.55` | `CLOSED: T3 HIT` | **Yes (`<=52d`)** |
| 19 | `529` | `2026-11-11T09:30:00Z` | `73,550.39` | `73,853.18` | `73,247.60` | `72,944.81` | `72,642.02` | Bear / Bear / Bear | `45.42` | `+5.25 / +29.23 / -23.98` | `201.86` | `SL HIT (BEFORE T1)` | **Yes (`<=52d`)** |
| 20 | `553` | `2026-12-04T00:45:00Z` | `52,776.37` | `53,828.42` | `51,724.32` | `50,672.27` | `49,620.22` | Bear / Bear / Bear | `47.72` | `+7.42 / +50.35 / -42.93` | `701.36` | `OPEN_AT_END` | **Yes (`<=52d`)** |

---

## 3. Step-by-Step TradingView Manual Verification Checklist

### Preparation (One-Time Setup on TradingView)
1. **Select Exact Matching Symbol:** Type **`COINBASE:BTCUSD`** in the TradingView symbol search (do **not** use `CRYPTO:BTCUSD` or `BINANCE:BTCUSDT`).
2. **Set Chart Timeframe:** Select **`15m`** (confirm the SmartTrend panel does not show `INVALID TF`).
3. **Set Chart Timezone to UTC:** Click the clock at the bottom-right of the TradingView chart and choose **`UTC`** (so candle open times match `signal_time_utc` directly without timezone conversion errors; for IST users, `UTC + 05:30` = IST).
4. **Confirm Default Indicator Settings:** Attach `TradeMind SmartTrend - BTC Intraday v1.2` with all default inputs untouched (`4H`, `1H`, `ATR 14 × 1.5`, `1R/2R/3R`, `Expiry = 32`, `Cooldown = 2`, `Allow Opposite Replacement = OFF`, all strict/cap toggles `OFF`).
5. **Open the Data Window:** Click the **Data Window** icon on the right sidebar so hovering over any historical candle displays `Entry`, `SL`, `T1`, `T2`, `T3`, and `Dir` (`1` = BUY, `-1` = SELL) even if the `"BUY"`/`"SELL"` text label aged out of the 25-label pool.

### Locating & Checking Each Candle
1. **Start With the 6 TradingView-Free-Accessible Signals First:**
   - **BUY:** `#498` (`2026-10-13 14:15 UTC`), `#501` (`2026-10-14 12:00 UTC`), `#504` (`2026-10-21 07:15 UTC`)
   - **SELL:** `#505` (`2026-10-25 05:45 UTC`), `#529` (`2026-11-11 09:30 UTC`), `#553` (`2026-12-04 00:45 UTC`)
2. Press **`Alt + G`** (*Go to...* in TradingView), select **Date**, enter the UTC date and time (e.g., `2026-10-21`, `07:15`), and click **Go to**.
3. Hover the crosshair directly over the **`15m` candle opening at that exact UTC timestamp**.
4. Check for a **green upward triangle** (`BUY`) below the bar or **red downward triangle** (`SELL`) above the bar (`plotshape` markers are never pruned).
5. Read **`Entry`**, **`SL`**, **`T1`**, **`T2`**, **`T3`**, and **`Dir`** from the **Data Window** and record them in Section 4 (or `data/processed/smarttrend_parity_template.csv`).
6. *(Optional for older 2025 / early-2026 rows)* If on a paid TradingView plan (`10k–40k` bars) or Deep Backtesting/Bar Replay, repeat steps 2–5 for the remaining 14 historical signals (`#1` through `#497`).

---

## 4. Parity Comparison Template (All 20 Samples Currently `UNVERIFIED`)

*Fill in `TV Signal`, `TV Entry`, `TV SL`, `TV T1/T2/T3`, compute `Diff = TV - Python`, and mark `MATCH` (exact signal & `|diff| <= $0.10` or `<= 0.02%`) or `MISMATCH` with notes.*

| Setup ID | UTC Open | Python Signal | TV Signal | Python Entry | TV Entry | Entry Diff | SL Diff | T1 / T2 / T3 Diff | Status |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `9` | `2025-01-18T11:45:00Z` | BUY | — | `103,538.57` | — | — | — | — | `UNVERIFIED` |
| `102` | `2025-05-12T06:30:00Z` | BUY | — | `104,350.90` | — | — | — | — | `UNVERIFIED` |
| `143` | `2025-07-03T05:15:00Z` | BUY | — | `109,157.75` | — | — | — | — | `UNVERIFIED` |
| `197` | `2025-09-13T19:45:00Z` | BUY | — | `115,860.71` | — | — | — | — | `UNVERIFIED` |
| `367` | `2026-04-16T16:00:00Z` | BUY | — | `74,684.96` | — | — | — | — | `UNVERIFIED` |
| `449` | `2026-07-31T01:00:00Z` | BUY | — | `65,124.25` | — | — | — | — | `UNVERIFIED` |
| `497` | `2026-10-12T04:30:00Z` | BUY | — | `83,994.65` | — | — | — | — | `UNVERIFIED` |
| **`498`** | **`2026-10-13T14:15:00Z`** | **BUY** | — | `83,554.64` | — | — | — | — | `UNVERIFIED` |
| **`501`** | **`2026-10-14T12:00:00Z`** | **BUY** | — | `83,757.32` | — | — | — | — | `UNVERIFIED` |
| **`504`** | **`2026-10-21T07:15:00Z`** | **BUY** | — | `82,999.99` | — | — | — | — | `UNVERIFIED` |
| `1` | `2025-01-09T02:15:00Z` | SELL | — | `94,417.38` | — | — | — | — | `UNVERIFIED` |
| `59` | `2025-03-17T06:15:00Z` | SELL | — | `82,894.38` | — | — | — | — | `UNVERIFIED` |
| `209` | `2025-09-28T10:45:00Z` | SELL | — | `109,413.15` | — | — | — | — | `UNVERIFIED` |
| `264` | `2025-11-19T15:30:00Z` | SELL | — | `90,640.00` | — | — | — | — | `UNVERIFIED` |
| `318` | `2026-02-03T09:15:00Z` | SELL | — | `77,875.47` | — | — | — | — | `UNVERIFIED` |
| `404` | `2026-06-01T04:15:00Z` | SELL | — | `73,300.66` | — | — | — | — | `UNVERIFIED` |
| `463` | `2026-08-16T20:15:00Z` | SELL | — | `63,024.66` | — | — | — | — | `UNVERIFIED` |
| **`505`** | **`2026-10-25T05:45:00Z`** | **SELL** | — | `80,500.48` | — | — | — | — | `UNVERIFIED` |
| **`529`** | **`2026-11-11T09:30:00Z`** | **SELL** | — | `73,550.39` | — | — | — | — | `UNVERIFIED` |
| **`553`** | **`2026-12-04T00:45:00Z`** | **SELL** | — | `52,776.37` | — | — | — | — | `UNVERIFIED` |

*(Bold setup IDs fall inside TradingView Free's ~52-day `15m` lookback window as of `2026-12-04`.)*

---

## 5. Technical Analysis of Potential Parity Differences

If any mismatch appears during manual verification on `COINBASE:BTCUSD` (`15m`), diagnose it using these 6 known Pine-vs-Python parity mechanics:

1. **Indicator Warm-Up & EMA Initialization (`4H EMA 200` Seeding):**
   - Both Pine `ta.ema` and Python `ema_series` use an SMA seed over the first `length` bars followed by recursive smoothing $\alpha = 2 / (L + 1)$.
   - **Difference risk:** TradingView's `request.security(..., "240", ...)` can request deeper historical `4H` bars predating `2024-12-04`, whereas Python seeds `4H EMA 200` from `2024-12-04`. After `k` additional `4H` bars, seed weight decays by $(1 - 2/201)^k$: at `k = 200` (~33 days, Feb 2025) seed residual is `~13.5%`; by `k = 600` (~100 days, Apr 2025) it drops below `0.25%`; by late 2026 (`k > 3,500`) it is effectively `0.00%` (`< 1e-15`). Therefore, early-2025 signals (`#1`, `#9`) have the highest chance of tiny `4H EMA 200` boundary divergence, while late-2026 Free-window signals (`#498`–`#553`) should match tightly!
2. **Higher-Timeframe (`1H` / `4H`) Candle Alignment:**
   - Pine uses `request.security(syminfo.tickerid, effTf, fn(), gaps=barmerge.gaps_off, lookahead=barmerge.lookahead_on)` where `fn()` returns `[1]`.
   - Python maps each `15m` bar in bucket `B = floor(t, tf_sec)` to the last real HTF bar with `bucket_open < B`. Because crypto trades 24/7 on UTC boundaries (`00:00, 04:00, 08:00, 12:00, 16:00, 20:00 UTC`), alignment matches unless Coinbase's `3` maintenance outages (`2025-10-25`, `2026-05-08`) caused TradingView to render a synthetic flat bar where Coinbase's REST API omitted candles.
3. **Confirmed Candle Timing (Open vs. Close Timestamp Labeling):**
   - TradingView labels every `15m` bar by its **UTC open time** (e.g., `07:15` covers `07:15:00Z`–`07:30:00Z` and confirms at `07:30:00Z`), matching our `signal_time_utc`. Make sure TradingView's chart clock is set to **UTC** (not local IST) before jumping via `Alt + G`.
4. **Crossover & Floating-Point Boundary Sensitivity:**
   - `ta.crossover(ema9, ema21)` requires `ema9[t-1] <= ema21[t-1]` and `ema9[t] > ema21[t]`. If `ema9` and `ema21` are within `1e-6` on a razor-thin touch, tiny float rounding differences between Pine's 64-bit engine and Python could shift a cross by 1 bar—check adjacent bars (`±1` `15m` bar) if a candle appears shifted.
5. **RSI(14), MACD(12,26,9) & ATR(14) Initialization:**
   - Python matches Pine's exact Wilder RMA (`ta.rma`) for `RSI(14)` and `ATR(14)`, and SMA-seeded EMA for `MACD(12,26,9)`. Because `15m` RSI/MACD/ATR have short decay constants (`14`–`26` bars), any initial-history difference from TradingView's deeper start date vanishes completely within ~2–3 days (`< 300` bars), so `SL`/`T1`/`T2`/`T3` computed from `ATR(14) × 1.5` should match to within `$0.01–$0.05` (`1–5` ticks) unless TradingView's Coinbase feed differs slightly in OHLC tick aggregation.
6. **Signal Lifecycle & State-Machine Chaining (`32`-Bar Expiry & Cooldown):**
   - Because `allow_opposite_replacement = False` blocks overlapping setups and `min_bars_cooldown = 2` enforces post-close cooldown, a single upstream difference in whether an earlier setup touched `SL` or `T3` (e.g., by `$0.01` on a wick) can shift which subsequent candidate opens vs. is blocked during an active trade. Checking the **first** mismatched bar chronologically isolates any chain-effect difference immediately.

---

## 6. Parity Pass Criteria (Before Any Strategy Research or Tuning)

1. Verify at least the **6 TradingView-Free signals** (`#498`, `#501`, `#504`, `#505`, `#529`, `#553`) on `COINBASE:BTCUSD` (`15m`, UTC).
2. Confirm:
   - **Direction & Timestamp Parity:** Same `BUY`/`SELL` direction on the exact UTC `15m` candle (`100%` target).
   - **Level Parity:** `Entry` exact (`$0.00` diff on identical OHLC close), and `SL`/`T1`/`T2`/`T3` within `<= 0.02%` (attributable solely to tick/feed rounding).
   - **Lifecycle Parity:** Same `T1`/`T2`/`T3`/`SL`/`EXPIRED` outcome on checked setups.
3. Only after parity is empirically verified (or any real discrepancy is isolated and fixed) should future research modules investigate strategy improvements out-of-sample.
