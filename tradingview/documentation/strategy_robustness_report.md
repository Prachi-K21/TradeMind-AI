# TradeMind AI — Module B7: Strategy Robustness & Performance Diagnostics Report

**Date:** 2026-12-06  
**Project:** `d:\trademind-ai`  
**Strategy Audited:** TradeMind SmartTrend v1.2 ([TradeMind_SmartTrend_v1.pine](file:///d:/trademind-ai/tradingview/indicators/TradeMind_SmartTrend_v1.pine) — **unmodified**)  
**Authoritative Execution Baseline:** Module B5 Corrected Independent Accounts ([accounting_corrections_report.md](file:///d:/trademind-ai/tradingview/documentation/accounting_corrections_report.md))  
**Dataset:** [COINBASE_BTCUSD_15m.csv](file:///d:/trademind-ai/data/raw/COINBASE_BTCUSD_15m.csv) (`COINBASE:BTC-USD`, 15-minute spot OHLCV, `70,045` bars; `66,852` post-warmup bars `2025-01-06T12:00:00Z` → `2026-12-04T05:45:00Z`)  
**TradingView Parity Status:** **`UNVERIFIED`** (manual chart check pending)

> **Research & Integrity Notice:** This report is a strictly empirical diagnostic of why SmartTrend v1.2 exhibits negative cost-adjusted historical performance. No parameters were optimized, no signal rules were modified, no B2/B5 baseline artifacts were altered, and no profitability is claimed.

---

## 1. Executive Conclusions

1. **No Raw Pre-Cost Edge:** Even with **zero fees and zero slippage**, SmartTrend v1.2 (`scaled_33_33_34`, next-bar open) loses **`-6.78%`** combined (`PF 0.9448`, Gross Avg R `-0.0016 R`; BUY `-3.89%`, SELL `-3.00%`).
2. **Execution Friction Dominates Total Losses (`-60.40 pp` drag):** Under authoritative B5 Coinbase spot costs (`0.06%`/side fee + `2 bps` base + `5 bps` extra SL slippage), combined return drops from `-6.78%` to **`-67.18%`** (`$3,282.49` final equity, `PF 0.4508`, Max DD `68.34%`). Trading fees represent **`63.17%`** (`$3,971.17`) of total costs (`-45.03 pp` standalone drag) and slippage represents **`36.83%`** (`$2,314.84`, `-29.71 pp` standalone drag).
3. **Both BUY and SELL Lose Consistently:** On independent `$10,000` accounts, **SELL** loses more total capital (**`-46.65%`**, `317` trades, Max DD `48.55%`) than **BUY** (**`-38.47%`**, `235` trades, Max DD `39.10%`) due to higher trade frequency, while **BUY** suffers worse per-trade efficiency (`PF 0.3853`, `Avg Net R -0.5852 R` vs. SELL `PF 0.4871`, `-0.4916 R`) because tighter median stops (`0.3664%` vs. `0.4631%`) magnify fixed percentage cost friction.
4. **Structural Over-Trading in Choppy & Low-Volatility Regimes:** `60.87%` of all trades (`336 / 552`) occur in causal **Sideways / Choppy** conditions (`-$3,932.39` net), and **Low Volatility** (`295` trades) collapses to `PF 0.3516` (`Avg Net R -0.6301 R`) despite positive gross R (`+0.0583 R`) because narrow ATR stops make round-trip costs dwarf `1R`. Even clean **Bullish Trends** (`+0.1068 R` gross) turn deeply negative after costs (`-0.4618 R` net, `PF 0.4716`).
5. **Not Caused by Outliers — Uniform Across Time:** Top 5 losers represent only **`3.90%`** of gross losses; removing them (DIAGNOSTIC ONLY) still leaves `-$6,240.90` (`PF 0.4691`). Every single one of the **8 standalone quarters (`2025-Q1` to `2026-Q4`) was unprofitable** (mean **`-12.98%`**, std dev `1.63%`, `0 / 8` profitable), with **`23` consecutive negative months** (`2025-01` through `2026-11`).

---

## 2. Data Sources, Financial Assumptions & Formulas

### Data Provenance
- **Source Feed:** Coinbase Public Candles API `BTC-USD` (`COINBASE:BTC-USD`, 15m spot) — **explicitly NOT** TradingView's composite `CRYPTO:BTCUSD`.
- **Coverage:** `70,045` closed 15m candles (`2024-12-04T05:45:00Z` → `2026-12-04T05:45:00Z`), `3,193` warm-up bars (`4H EMA200`), `66,852` evaluated bars (`2025-01-06T12:00:00Z` → `2026-12-04T05:45:00Z`), `3` real exchange maintenance gaps (`36` missing 15m bars, zero synthetic fabrication).

### Authoritative B5 Execution Assumptions (`scaled_33_33_34`)
- **Independent Accounts:** BUY-only, SELL-only, and Combined each start independently at `$10,000.00` and compound strictly their own realized equity.
- **Position Sizing & Spot Cap:** Configured risk `1.0%` of current equity (`risk_budget = equity * 0.01`), capped by strict unleveraged `1.0x` fee-reserved spot notional `qty = floor_8(min(risk_budget / effective_risk, equity / (entry_fill * (1 + fee_rate))))`. Because `1.5x ATR(14)` median stop distance is `~0.41%`, `539 / 552` (`97.64%`) trades are cap-bound (median actual risk `0.4061%`).
- **Entry & Exit:** Next closed 15m bar open (`next_open`); `33.33%` at T1 (`1R`), `33.33%` at T2 (`2R`), `33.34%` at T3 (`3R`); fixed frozen SL (`move_sl_to_be_after_t1 = False`); conservative same-candle ambiguity (`conservative_sl`, `4` setups); 32-bar expiry close.
- **Costs:** `0.06%` taker fee per side, `2 bps` adverse base slippage, `+5 bps` extra adverse stop-loss slippage (`7 bps` total on SL fills).

### Diagnostic Formulas
- **Monthly Return (%):** `((end_equity - start_equity) / start_equity) * 100` for every calendar month `YYYY-MM` (zero-trade months retain `start_equity == end_equity` and `0.00%` return).
- **Profit Factor:** `sum(net_pnl | net_pnl > 0) / abs(sum(net_pnl | net_pnl < 0))`.
- **Payoff Ratio:** `average_win_usd / abs(average_loss_usd)`.
- **Causal Trend Regime (at bar `i`, zero lookahead):** Uses strictly closed `[1]` `4H EMA 50/200`, closed `[1]` `1H EMA 21/50`, and trailing 42-bar (7-day) closed `4H` Kaufman Efficiency Ratio `ER(t) = |C_t - C_{t-42}| / sum_{k=t-41..t} |C_k - C_{k-1}|`:
  - `Sideways / Choppy`: `4H != 1H` OR `4H Neutral` OR `ER < 0.20`
  - `Bullish Trend`: `4H Bullish` AND `1H Bullish` AND `ER >= 0.20`
  - `Bearish Trend`: `4H Bearish` AND `1H Bearish` AND `ER >= 0.20`
- **Causal Volatility Regime (at bar `i`, zero lookahead):** `ATR%_i = (ATR(14)_i / Close_i) * 100` compared against its strictly trailing 2,880-bar (30-day) rolling median (minimum 96 bars): `High Volatility` if `ATR%_i >= median_30d`, else `Low Volatility`.

---

## 3. Actual Diagnostic Results (`COINBASE:BTC-USD`, `scaled_33_33_34`)

### A. Independent BUY vs. SELL vs. Combined Performance Breakdown

| Metric | BUY-Only (`$10k`) | SELL-Only (`$10k`) | Combined (`$10k`) |
| --- | ---: | ---: | ---: |
| Total Executed Trades | `235` | `317` | `552` |
| Winning / Losing Trades | `73 / 162` | `107 / 210` | `180 / 372` |
| Win Rate | `31.06%` | `33.75%` | `32.61%` |
| Final Equity | `$6,152.77` | `$5,334.98` | `$3,282.49` |
| Net P&L / Net Return | `-$3,847.23` (`-38.47%`) | `-$4,665.02` (`-46.65%`) | `-$6,717.51` (`-67.18%`) |
| Gross P&L (Before Costs) | `-$249.62` | `-$316.40` | `-$431.50` |
| Total Fees / Total Slippage | `$2,278.77` / `$1,318.83` | `$2,743.74` / `$1,604.87` | `$3,971.17` / `$2,314.84` |
| Profit Factor | `0.3853` | `0.4871` | `0.4508` |
| Average Net R / Gross R | `-0.5852 R` / `+0.0034 R` | `-0.4916 R` / `-0.0100 R` | `-0.5314 R` / `-0.0043 R` |
| Max Drawdown (% / $) | `39.10%` (`$3,934.49`) | `48.55%` (`$4,928.52`) | `68.34%` (`$6,937.88`) |
| Average Win / Average Loss | `$33.03` / `-$38.63` | `$41.40` / `-$43.31` | `$30.63` / `-$32.88` |
| Payoff Ratio | `0.8550` | `0.9559` | `0.9316` |
| Largest Win / Largest Loss | `$163.31` / `-$93.27` | `$145.45` / `-$110.14` | `$141.77` / `-$106.50` |
| Max Consecutive Wins / Losses | `4` / `10` | `4` / `11` | `4` / `11` |
| Median Actual Risk % (Cap-Bound) | `0.3664%` (`234/235`) | `0.4631%` (`305/317`) | `0.4061%` (`539/552`) |

### B. Trading Cost Sensitivity (Identical Signals & Risk Rules)

| Scenario | Fee / Slippage | Combined Return | Combined PF | Combined Max DD | Total Fees / Slippage | BUY Return | SELL Return |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Zero-Cost Baseline** | `0.00%` / `0+0 bps` | `-6.78%` | `0.9448` | `12.89%` | `$0.00` / `$0.00` | `-3.89%` | `-3.00%` |
| **Fees Only (B5 Fee)** | `0.06%` / `0+0 bps` | `-51.81%` | `0.5740` | `53.86%` | `$4,674.81` / `$0.00` | `-27.51%` | `-33.53%` |
| **Slippage Only (B5 Slip)** | `0.00%` / `2+5 bps` | `-36.49%` | `0.7119` | `39.77%` | `$0.00` / `$3,072.30` | `-18.43%` | `-22.14%` |
| **Lower-Cost Alternative** | `0.02%` / `1+2 bps` | `-37.23%` | `0.7002` | `40.36%` | `$1,752.67` / `$1,398.69` | `-18.84%` | `-22.66%` |
| **Authoritative B5 Baseline** | `0.06%` / `2+5 bps` | **`-67.18%`** | **`0.4508`** | **`68.34%`** | **`$3,971.17` / `$2,314.84`** | **`-38.47%`** | **`-46.65%`** |
| **Higher-Cost Stress** | `0.10%` / `5+10 bps` | `-87.10%` | `0.2566` | `87.34%` | `$4,671.77` / `$3,744.56` | `-58.72%` | `-68.75%` |

### C. Causal Market Regime Breakdown (Combined B5 Attribution Slices)

| Axis | Regime | Time % of Bars | Trades (B/S) | Win Rate | Gross P&L | Total Costs | Net P&L | PF | Avg Net R | Gross Avg R |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Trend** | Bullish Trend (`ER >= 0.20`) | `10.44%` | `96` (`96/0`) | `34.38%` | `+$132.15` | `$1,155.52` | `-$1,023.37` | `0.4716` | `-0.4618` | `+0.1068` |
| | Bearish Trend (`ER >= 0.20`) | `11.88%` | `120` (`0/120`) | `31.67%` | `-$513.21` | `$1,248.53` | `-$1,761.74` | `0.4466` | `-0.5053` | `-0.0748` |
| | Sideways / Choppy (`ER < 0.20` or MTF conflict) | `77.68%` | `336` (`139/197`) | `32.44%` | `-$50.43` | `$3,881.96` | `-$3,932.39` | `0.4470` | `-0.5607` | `-0.0109` |
| **Volatility** | High Volatility (`ATR% >= 30d med`) | `48.69%` | `257` (`93/164`) | `31.91%` | `-$338.79` | `$2,833.80` | `-$3,172.59` | `0.5310` | `-0.4181` | `-0.0762` |
| | Low Volatility (`ATR% < 30d med`) | `51.31%` | `295` (`142/153`) | `33.22%` | `-$92.71` | `$3,452.21` | `-$3,544.91` | `0.3516` | `-0.6301` | `+0.0583` |

### D. Monthly & Yearly Performance Summary

- **Combined (24 calendar months `2025-01` → `2026-12`):** `1` positive month (`2026-12`: `+0.04%`, `2` trades), `23` negative months, `0` zero-trade months, **`23` consecutive negative months** (`2025-01` → `2026-11`). Worst month: `2025-10` (`-9.08%`, `31` trades).
  - **2025:** `288` trades (`129` BUY / `159` SELL), `$10,000.00 → $5,655.04` (**`-43.45%`**, `PF 0.4610`).
  - **2026:** `264` trades (`106` BUY / `158` SELL), `$5,655.04 → $3,282.49` (**`-41.95%`**, `PF 0.4311`).
- **BUY-Only:** `1` positive month (`2025-09`: `+0.14%`), `16` negative months, `7` zero-trade months, max `5` consecutive negative months; `2025: -20.96%`, `2026: -22.15%`.
- **SELL-Only:** `2` positive months (`2025-06`: `+0.43%`), `19` negative months, `3` zero-trade months, max `13` consecutive negative months; `2025: -28.45%`, `2026: -25.44%`.

### E. Trade Concentration & Outlier-Excluded Sensitivity (Combined)

- **Gross winning trade P&L:** `$5,514.08` (top 5 winners = `12.47%`, top 10 = `20.91%`).
- **Gross losing trade P&L:** `-$12,231.59` (worst 5 losers = `3.90%`, worst 10 = `7.32%`).

| Scenario | Label | Trades | Net P&L | Implied Return | PF | Avg R |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| **Authoritative B5 Baseline (All Trades)** | **ACTUAL** | `552` | `-$6,717.51` | `-67.18%` | `0.4508` | `-0.5314` |
| Excluding Top 5 Winners | **DIAGNOSTIC ONLY** | `547` | `-$7,405.01` | `-74.05%` | `0.3946` | `-0.5518` |
| Excluding Worst 5 Losers | **DIAGNOSTIC ONLY** | `547` | `-$6,240.90` | `-62.41%` | `0.4691` | `-0.5250` |
| Excluding Top 5 Winners & Worst 5 Losers | **DIAGNOSTIC ONLY** | `542` | `-$6,928.40` | `-69.28%` | `0.4106` | `-0.5456` |

### F. Chronological Stability Evaluation (Fixed-Rule Strategy, Zero Trainable Parameters)

Because SmartTrend v1.2 has **zero trainable parameters**, this is strictly a chronological out-of-sample stability analysis (not pseudo-ML training). Each window begins fresh at `$10,000.00`:

| Chronological Window | Date Range (UTC) | Trades (B/S) | Win Rate | Net Return | PF | Max DD | Avg Net R |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Earlier Reference (First 60%)** | `2025-01-06` → `2026-02-28` | `338` (`139/199`) | `31.66%` | `-50.41%` | `0.4573` | `52.72%` | `-0.5287` |
| **Later Holdout (Final 40%)** | `2026-02-28` → `2026-12-04` | `214` (`96/118`) | `34.11%` | `-33.80%` | `0.4303` | `35.79%` | `-0.5356` |
| `2025-Q1` | `2025-01-06` → `2025-03-31` | `70` (`14/56`) | `28.57%` | `-14.37%` | `0.4822` | `15.65%` | `-0.5970` |
| `2025-Q2` | `2025-04-01` → `2025-06-30` | `72` (`61/11`) | `31.94%` | `-10.20%` | `0.5352` | `10.60%` | `-0.4508` |
| `2025-Q3` | `2025-07-01` → `2025-09-30` | `67` (`44/23`) | `29.85%` | `-13.54%` | `0.3276` | `13.86%` | `-0.6725` |
| `2025-Q4` | `2025-10-01` → `2025-12-31` | `79` (`10/69`) | `31.65%` | `-14.94%` | `0.4654` | `14.94%` | `-0.5280` |
| `2026-Q1` | `2026-01-01` → `2026-03-31` | `65` (`13/52`) | `38.46%` | `-14.26%` | `0.4526` | `15.13%` | `-0.3338` |
| `2026-Q2` | `2026-04-01` → `2026-06-30` | `79` (`38/41`) | `36.71%` | `-13.52%` | `0.4814` | `13.69%` | `-0.4549` |
| `2026-Q3` | `2026-07-01` → `2026-09-30` | `53` (`36/17`) | `26.42%` | `-12.29%` | `0.2318` | `12.30%` | `-0.7819` |
| `2026-Q4` (partial) | `2026-10-01` → `2026-12-04` | `67` (`19/48`) | `35.82%` | `-10.76%` | `0.4817` | `12.63%` | `-0.4962` |

---

## 4. Verification & Test Results

- **Backend `pytest` Suite:** **`54 / 54` passed** (`27.40s`), including `6 / 6` new tests in [test_diagnostics.py](file:///d:/trademind-ai/backend/tests/test_diagnostics.py):
  - `test_monthly_and_yearly_aggregation_preserves_zero_trade_months`
  - `test_trade_concentration_and_outlier_analysis_marked_diagnostic_only`
  - `test_causal_market_regime_classification_has_zero_lookahead`
  - `test_empty_dataset_handled_cleanly`
  - `test_diagnostics_api_invalid_inputs_and_missing_dataset`
  - `test_diagnostics_api_full_coinbase_matches_authoritative_b5_baseline` (verifies exact penny parity with B5 baseline & zero-cost JSONs!)
- **Frontend Production Build (`npm run build`):** **`vite v6.4.6` passed** (`2,279` modules transformed in `9.72s`, exit code `0`; `dist/index.html 0.96 kB`, `dist/assets/index-CJWOnSo0.css 42.49 kB`, `dist/assets/index-BdzeQqrj.js 888.24 kB`).

---

## 5. Known Limitations

1. **Exchange Feed Difference:** Evaluated strictly on Coinbase `BTC-USD` spot (`COINBASE:BTC-USD`), not TradingView composite `CRYPTO:BTCUSD`.
2. **Manual TradingView Parity Pending:** All 20 stratified parity samples remain `UNVERIFIED` until manually checked on TradingView.
3. **Unmodeled Short-Carry Frictions:** SELL setups do not model margin borrow interest, perpetual futures funding rates, or liquidation thresholds (real-world SELL performance would be even worse).
4. **Regime Slices Are Attribution Slices:** Per-regime net P&L figures come from partitioning the Combined B5 trade stream (not separate standalone `$10,000` accounts per regime).
5. **Ambiguous & Open-at-End Edge Cases:** `4` same-candle SL+target bars (`0.72%`) are conservatively settled as SL; setup `#553` (SELL) remains `OPEN_AT_END` under `scaled_33_33_34` and `t2_full`.
6. **Single-Bundle Vite Advisory:** Standard non-blocking >500 kB chunk warning from Recharts + React bundling.
