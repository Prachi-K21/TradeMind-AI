# TradeMind SmartTrend v1.2 — Backtesting Accounting Corrections Report (Module B5)

**Date:** 2026-12-04  
**Project:** `d:\trademind-ai`  
**Audit Reference:** [backtesting_financial_audit.md](file:///d:/trademind-ai/tradingview/documentation/backtesting_financial_audit.md)  
**Preserved Baseline Reference:** [backtesting_engine_report.md](file:///d:/trademind-ai/tradingview/documentation/backtesting_engine_report.md)  
**Input Dataset:** [COINBASE_BTCUSD_15m.csv](file:///d:/trademind-ai/data/raw/COINBASE_BTCUSD_15m.csv) (`COINBASE:BTC-USD`, 15-minute spot OHLCV — **not** exact TradingView `CRYPTO:BTCUSD`)  
**Verdict:** **`PASS WITH LIMITATIONS`**

---

## 1. Executive Summary

Module B5 implements controlled, test-verified accounting corrections for all four financial accounting defects identified in the Module B4 audit ([backtesting_financial_audit.md](file:///d:/trademind-ai/tradingview/documentation/backtesting_financial_audit.md)):

1. **Fix 1 — Independent BUY-only and SELL-only equity accounting:** Replaced combined-equity attribution slices with three genuinely independent compounded accounts (`BUY_ONLY_ACCOUNT`, `SELL_ONLY_ACCOUNT`, and `COMBINED_ACCOUNT`), each starting at `$10,000.00` and compounding strictly its own realized equity.
2. **Fix 2 — Strict `1.0x` spot notional cap reserving entry fee:** Enforced `entry_notional_usd + entry_fee_usd <= equity * max_position_notional_pct` (zero implicit leverage when `max_position_notional_pct <= 1.0`), consistent downward quantity flooring (`qty_precision_decimals = 8`), and explicit reporting of `configured_risk_per_trade_pct` alongside `avg_actual_risk_pct`, `median_actual_risk_pct`, and `cap_bound_trades`.
3. **Fix 3 — Bankruptcy protection:** Added `min_equity_floor` (default `0.0`) halting new entries when `equity <= min_equity_floor`, preventing negative-equity position sizing and recording explicit `"HALTED: ACCOUNT BANKRUPT (EQUITY <= FLOOR)"` audit events.
4. **Fix 4 — Stale entry cancellation after missing next candle:** Added `cancel_entry_on_missing_next_bar = True` for `entry_mode == "next_open"` so signals whose expected `t + 15m` candle is missing (`missing_before[entry_bar] > 0`) are explicitly cancelled (`"CANCELLED: MISSING NEXT 15M CANDLE"`) rather than filled on a delayed post-outage candle, with a structured `SkippedSetupEvent` audit log.

### Scope Integrity Verification
- **Pine Script indicator untouched:** [TradeMind_SmartTrend_v1.pine](file:///d:/trademind-ai/tradingview/indicators/TradeMind_SmartTrend_v1.pine) was **not** modified.
- **Layer 1 signal logic untouched:** [signal_engine.py](file:///d:/trademind-ai/backend/backtesting/signal_engine.py) and [indicators.py](file:///d:/trademind-ai/backend/backtesting/indicators.py) were **not** modified. Layer 1 produces the exact same `553` setups (`235` BUY, `318` SELL / `317` completed, `1` open at end) with identical hit/SL/expiry/ambiguity statistics.
- **Original B2 baseline preserved:** All original B2 JSON outputs in `data/processed/` and [backtesting_engine_report.md](file:///d:/trademind-ai/tradingview/documentation/backtesting_engine_report.md) remain untouched. All corrected B5 outputs were written to separate files under `data/processed/b5_corrected/`.
- **No optimization or concealment:** Strategy parameters, fees, slippage, and negative performance results were not altered or hidden. The strategy remains strongly unprofitable under realistic Coinbase spot fees and slippage (`-67.18%` combined, `-38.47%` standalone BUY-only, `-46.65%` standalone SELL-only).

---

## 2. Exact Files & Functions Modified

| Fix | Defect Addressed | Files & Exact Functions Modified |
| --- | --- | --- |
| **Fix 1** | Directional BUY/SELL equity curves were previously attribution slices sized from combined account equity | [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L437-L666): added `_simulate_account_stream()`, updated `run_backtest()` to simulate three independent `$10,000` streams (`BUY`, `SELL`, `COMBINED`), extended `BacktestReport` (`buy_only_trades`, `sell_only_trades`, `skipped_events`) and `summary_dict()` (`layer2_execution_independent_accounts`).<br>[metrics.py](file:///d:/trademind-ai/backend/backtesting/metrics.py#L106-L344): added `accounting_mode` to `ExecutionBucketMetrics` and `compute_execution_metrics()`. |
| **Fix 2** | `1.0x` notional cap previously allowed `entry_notional + entry_fee` to exceed equity by `0.06%` (`$6` on `$10,000`) and hid cap-bound effective risk | [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L46-L86), [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L160-L265): added `qty_precision_decimals` to `ExecutionConfig`, added `_floor_qty()`, updated `_simulate_single_setup()` to divide spot cap by `entry_fill * (1 + fee_rate_per_side)` when `max_position_notional_pct <= 1.0`, floor `qty`, and record `entry_notional_usd`, `entry_fee_usd`, `configured_risk_pct`, `actual_risk_pct`, `notional_cap_bound`.<br>[metrics.py](file:///d:/trademind-ai/backend/backtesting/metrics.py#L31-L69), [metrics.py](file:///d:/trademind-ai/backend/backtesting/metrics.py#L121-L125), [metrics.py](file:///d:/trademind-ai/backend/backtesting/metrics.py#L292-L319): added per-trade and bucket-level configured vs. actual risk reporting (`avg_actual_risk_pct`, `median_actual_risk_pct`, `cap_bound_trades`). |
| **Fix 3** | No equity floor guard existed to halt new trades if equity reached `<= 0` | [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L61-L83), [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L195-L199), [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L459-L529): added `min_equity_floor` to `ExecutionConfig`, guarded `_simulate_single_setup()` and `_simulate_account_stream()`, recorded `trading_halted_bankrupt`, `bankruptcy_time_utc`, `halted_after_bankruptcy`, and `SkippedSetupEvent` entries.<br>[metrics.py](file:///d:/trademind-ai/backend/backtesting/metrics.py#L15-L29), [metrics.py](file:///d:/trademind-ai/backend/backtesting/metrics.py#L131-L133): added `SkippedSetupEvent` and bankruptcy audit fields. |
| **Fix 4** | Pending `next_open` entries were previously filled on delayed post-gap candles when the expected `t + 15m` bar was missing | [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L62), [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L207-L211), [engine.py](file:///d:/trademind-ai/backend/backtesting/engine.py#L491-L520): added `cancel_entry_on_missing_next_bar = True`, cancelled entries in `_simulate_single_setup()` when `missing_before[entry_bar] > 0`, counted `cancelled_missing_next_bar`, and logged `SkippedSetupEvent(reason="CANCELLED: MISSING NEXT 15M CANDLE")`. |

---

## 3. Side-by-Side Comparison: Original B2 Baseline vs. Corrected B5 Results

All runs below evaluate the exact same dataset ([COINBASE_BTCUSD_15m.csv](file:///d:/trademind-ai/data/raw/COINBASE_BTCUSD_15m.csv), `70,045` bars, `66,852` post-warmup bars from `2025-01-06T12:00:00Z` to `2026-12-04T05:45:00Z`) with identical Layer 1 signals (`235` BUY setups, `318` SELL setups / `317` completed, `1` open at end).

### 3.1 Primary Baseline Profile — `scaled_33_33_34` (`0.06%` fee/side, `2 bps` base + `5 bps` extra SL slippage)

| Account Scope | Metric | Original B2 Baseline (Attribution for BUY/SELL) | Corrected B5 (Independent Accounts + Fee-Reserved Cap) | Delta (B5 − B2) |
| --- | --- | ---: | ---: | ---: |
| **BUY** (`235` trades) | Accounting Mode | Combined-equity slice | Independent `$10,000` BUY-only account | — |
| | Final Equity | `$7,085.26` | **`$6,152.77`** | `-$932.49` |
| | Net Return | `-29.15%` | **`-38.47%`** | `-9.32 pp` |
| | Net P&L | `-$2,914.74` | **`-$3,847.23`** | `-$932.49` |
| | Gross P&L | `-$135.22` | `-$249.62` | `-$114.40` |
| | Total Fees / Slippage | `$1,761.86` / `$1,017.66` | `$2,278.77` / `$1,318.83` | `+$516.91` / `+$301.17` |
| | Profit Factor | `0.3972` | **`0.3853`** | `-0.0119` |
| | Max Drawdown (%) | `29.72%` (`$2,990.93`) | **`39.10%`** (`$3,934.49`) | `+9.38 pp` |
| | Average Net R / Gross R | `-0.5852 R` / `+0.0034 R` | `-0.5852 R` / `+0.0034 R` | `0.0000 R` |
| | Configured vs. Actual Risk | `1.00%` (actual unreported) | `1.00%` cfg / **`0.3796%` avg (`0.3664%` med)** | `234/235` cap-bound |
| **SELL** (`317` trades) | Accounting Mode | Combined-equity slice | Independent `$10,000` SELL-only account | — |
| | Final Equity | `$6,195.04` | **`$5,334.98`** | `-$860.06` |
| | Net Return | `-38.05%` | **`-46.65%`** | `-8.60 pp` |
| | Net P&L | `-$3,804.96` | **`-$4,665.02`** | `-$860.06` |
| | Gross P&L | `-$296.55` | `-$316.40` | `-$19.85` |
| | Total Fees / Slippage | `$2,210.52` / `$1,297.89` | `$2,743.74` / `$1,604.87` | `+$533.22` / `+$306.98` |
| | Profit Factor | `0.4858` | **`0.4871`** | `+0.0013` |
| | Max Drawdown (%) | `39.65%` (`$4,025.42`) | **`48.55%`** (`$4,928.52`) | `+8.90 pp` |
| | Average Net R / Gross R | `-0.4916 R` / `-0.0100 R` | `-0.4916 R` / `-0.0100 R` | `0.0000 R` |
| | Configured vs. Actual Risk | `1.00%` (actual unreported) | `1.00%` cfg / **`0.4988%` avg (`0.4631%` med)** | `305/317` cap-bound |
| **COMBINED** (`552` trades) | Accounting Mode | Combined `$10,000` account | Independent `$10,000` COMBINED account | — |
| | Final Equity | `$3,280.30` | **`$3,282.49`** | `+$2.19` |
| | Net Return | `-67.20%` | **`-67.18%`** | `+0.02 pp` |
| | Net P&L | `-$6,719.70` | **`-$6,717.51`** | `+$2.19` |
| | Gross P&L | `-$431.77` | `-$431.50` | `+$0.27` |
| | Total Fees / Slippage | `$3,972.37` / `$2,315.55` | `$3,971.17` / `$2,314.84` | `-$1.20` / `-$0.71` |
| | Profit Factor | `0.4508` | **`0.4508`** | `0.0000` |
| | Max Drawdown (%) | `68.37%` (`$6,940.15`) | **`68.34%`** (`$6,937.88`) | `-0.03 pp` |
| | Average Net R / Gross R | `-0.5314 R` / `-0.0043 R` | `-0.5314 R` / `-0.0043 R` | `0.0000 R` |
| | Configured vs. Actual Risk | `1.00%` (actual unreported) | `1.00%` cfg / **`0.4480%` avg (`0.4061%` med)** | `539/552` cap-bound |
| | Safety Counters | Not tracked | `0` bankruptcy halts, `0` missing-next-bar cancels, `0` entry-gap skips | Verified |

### 3.2 Alternative Exit Profiles & Zero-Cost Reference

| Profile & Cost Regime | Scope | B2 Final Equity (Return) | B5 Final Equity (Return) | B2 Max DD | B5 Max DD | B2 PF | B5 PF |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`t1_full`** (baseline costs, `553` trades*) | BUY (`235`) | `$7,424.54` (`-25.75%`) | **`$6,614.66` (`-33.85%`)** | `26.09%` | **`34.19%`** | `0.3840` | `0.3730` |
| | SELL (`318`*) | `$6,117.54` (`-38.82%`) | **`$5,358.24` (`-46.42%`)** | `40.46%` | **`48.42%`** | `0.4387` | `0.4373` |
| | COMBINED (`553`*) | `$3,542.08` (`-64.58%`) | **`$3,544.29` (`-64.56%`)** | `65.90%` | **`65.88%`** | `0.4181` | `0.4181` |
| **`t2_full`** (baseline costs, `552` trades) | BUY (`235`) | `$6,804.78` (`-31.95%`) | **`$5,867.06` (`-41.33%`)** | `32.72%` | **`42.10%`** | `0.4161` | `0.4084` |
| | SELL (`317`) | `$6,490.98` (`-35.09%`) | **`$5,621.21` (`-43.79%`)** | `37.50%` | **`46.41%`** | `0.5661` | `0.5699` |
| | COMBINED (`552`) | `$3,295.76` (`-67.04%`) | **`$3,298.00` (`-67.02%`)** | `68.58%` | **`68.56%`** | `0.5056` | `0.5056` |
| **`scaled_33_33_34` Zero-Cost** (`0%` fee, `0 bps` slip) | BUY (`235`) | `$9,635.46` (`-3.65%`) | **`$9,610.64` (`-3.89%`)** | `7.31%` | **`7.65%`** | `0.9174` | `0.9147` |
| | SELL (`317`) | `$9,686.49` (`-3.14%`) | **`$9,699.62` (`-3.00%`)** | `13.55%` | **`13.53%`** | `0.9602` | `0.9620` |
| | COMBINED (`552`) | `$9,321.95` (`-6.78%`) | **`$9,321.95` (`-6.78%`)** | `12.89%` | **`12.89%`** | `0.9448` | `0.9448` |

*\*Note on `t1_full` count (`553` vs. `552`): Setup `#553` (SELL) reached T1 prior to the final candle of the dataset and remained open for T2/T3 at dataset end; thus it completed under `t1_full` (`318` SELL / `553` Combined) while remaining `OPEN_AT_END` under `t2_full` and `scaled_33_33_34` (`317` SELL / `552` Combined).*

---

## 4. Why the Corrected Numbers Differ From Original B2

1. **Why BUY-only and SELL-only losses and drawdowns are materially deeper under B5 (Fix 1):**
   - In B2, every trade's position size was calculated from the **combined** account's running equity, which dropped steadily toward `$3,280` because *both* BUY and SELL trades were losing. When B2 later partitioned those trades into BUY and SELL buckets starting from `$10,000`, later BUY trades were artificially sized on `$4,000–$6,000` equity (already shrunk by SELL losses) while measured against a `$10,000` starting denominator — systematically **understating** both directional losses and directional drawdowns (and making `BUY net P&L + SELL net P&L == COMBINED net P&L`).
   - In B5, the BUY-only account compounds strictly from its own `$10,000` equity (`$10,000 -> $6,152.77`, `-38.47%`, Max DD `39.10%`), and the SELL-only account compounds strictly from its own `$10,000` equity (`$10,000 -> $5,334.98`, `-46.65%`, Max DD `48.55%`). Because each standalone account retains more capital longer than the combined account, its position sizes stay larger on later losing trades, truthfully revealing standalone directional risk.
   - Notably, **average R-multiples are completely invariant** (`-0.5852 R` BUY, `-0.4916 R` SELL, `-0.5314 R` Combined), confirming that per-trade execution fills and outcomes were untouched and only equity compounding changed.
2. **Why Combined Final Equity shifts by `+$2.19` under baseline costs and `$0.00` under zero costs (Fix 2):**
   - Under `fee_rate_per_side = 0.0006`, reserving the entry fee inside `1.0x` equity divides the cap-bound quantity by `1.0006` (`-0.06%` notional per cap-bound trade, affecting `539/552` trades) and floors `qty` to 8 decimal places (satoshis). Because the strategy has negative expectancy, deploying `0.06%` less capital per cap-bound trade reduces total dollar fees (`$3,971.17` vs. `$3,972.37`), slippage (`$2,314.84` vs. `$2,315.55`), and net loss (`-$6,717.51` vs. `-$6,719.70`) by `~$2.19` (`+0.02 pp`).
   - Under **zero costs** (`fee_rate_per_side = 0.0`), `1 + fee_rate_per_side == 1.0`, so the Combined account finishes at **`$9,321.95`** (`-6.78%`, PF `0.9448`, Max DD `12.89%`) — matching original B2 **to the exact cent**, proving zero unintended arithmetic drift.
3. **Why `actual_risk_pct` (~`0.41%` median) is well below `configured_risk_per_trade_pct` (`1.00%`):**
   - On 15-minute BTC-USD, the `1.5x ATR(14)` stop distance is typically `~0.41%` of price. Risking a full `1.00%` of equity on a `0.41%` stop would require `~2.44x` leverage. Because TradeMind enforces a strict unleveraged `1.0x` spot cap (`max_position_notional_pct = 1.0`), `539/552` (`97.64%`) trades are cap-bound and actually risk a median of `0.4061%` of equity (`0.4480%` mean). B5 now reports both numbers explicitly so this cap effect is never hidden.
4. **Why Fix 3 (Bankruptcy Floor) and Fix 4 (Missing Next-Bar Cancellation) recorded `0` triggers on `COINBASE_BTCUSD_15m.csv`:**
   - The lowest combined equity reached on the historical dataset was `~$3,280`, well above `min_equity_floor = $0.00`.
   - None of the `3` Coinbase maintenance outages (`36` missing 15m bars) landed immediately between a signal bar `t` and its `t + 1` entry bar.
   - Both safeguards were explicitly validated with dedicated synthetic stress tests (Section 5) and are active by default for all future datasets.

---

## 5. Automated Test Suite Verification

Executed `d:\trademind-ai\backend\venv\Scripts\python.exe -m pytest d:\trademind-ai\backend\tests -v -o pythonpath=d:\trademind-ai\backend` — **35/35 tests passed** (`7.07s`).

| Test Module | Tests Passed | Module B5 Verification Highlights |
| --- | :---: | --- |
| [test_backtesting.py](file:///d:/trademind-ai/backend/tests/test_backtesting.py) | `16 / 16` | Includes updated Scenario 4 hand-calculated audit check plus 4 new dedicated B5 tests:<br>- `test_b5_fix1_independent_buy_and_sell_equity_accounts` (verifies independent `$10,000` BUY-only, SELL-only, and Combined compounding diverge cleanly and never leak equity across directions)<br>- `test_b5_fix2_strict_1x_spot_cap_reserves_entry_fee_on_narrow_stops` (verifies `entry_notional_usd + entry_fee_usd <= equity`, 8-decimal flooring, `notional_cap_bound == True`, and `actual_risk_pct < configured_risk_pct`)<br>- `test_b5_fix3_bankruptcy_floor_halts_trading_cleanly` (verifies extreme-loss stress test sets `trading_halted_bankrupt == True`, records `bankruptcy_time_utc`, halts subsequent setups with `SkippedSetupEvent`, and prevents negative-equity sizing)<br>- `test_b5_fix4_missing_next_bar_cancels_stale_entry_with_audit_record` (verifies normal contiguous next bar executes cleanly while a missing `t + 15m` bar cancels entry with `"CANCELLED: MISSING NEXT 15M CANDLE"`, increments `cancelled_missing_next_bar`, and logs `SkippedSetupEvent`) |
| [test_data_validator.py](file:///d:/trademind-ai/backend/tests/test_data_validator.py) | `11 / 11` | Validates Coinbase downloader pagination, retries, deduplication, provenance labeling, gap/spike checks, and warmup coverage. |
| [test_health.py](file:///d:/trademind-ai/backend/tests/test_health.py) | `8 / 8` | Validates FastAPI routes, CORS, error handlers, and scientific library imports. |

---

## 6. Output Artifacts Provenance

### Untouched Original B2 Baseline Files (Preserved)
- [data/processed/smarttrend_backtest_scaled_33_33_34.json](file:///d:/trademind-ai/data/processed/smarttrend_backtest_scaled_33_33_34.json)
- [data/processed/smarttrend_backtest_t1_full.json](file:///d:/trademind-ai/data/processed/smarttrend_backtest_t1_full.json)
- [data/processed/smarttrend_backtest_t2_full.json](file:///d:/trademind-ai/data/processed/smarttrend_backtest_t2_full.json)
- [data/processed/zero_cost/smarttrend_backtest_scaled_33_33_34.json](file:///d:/trademind-ai/data/processed/zero_cost/smarttrend_backtest_scaled_33_33_34.json)
- [tradingview/documentation/backtesting_engine_report.md](file:///d:/trademind-ai/tradingview/documentation/backtesting_engine_report.md)

### New Module B5 Corrected Output Files
- [data/processed/b5_corrected/smarttrend_backtest_scaled_33_33_34.json](file:///d:/trademind-ai/data/processed/b5_corrected/smarttrend_backtest_scaled_33_33_34.json)
- [data/processed/b5_corrected/smarttrend_backtest_t1_full.json](file:///d:/trademind-ai/data/processed/b5_corrected/smarttrend_backtest_t1_full.json)
- [data/processed/b5_corrected/smarttrend_backtest_t2_full.json](file:///d:/trademind-ai/data/processed/b5_corrected/smarttrend_backtest_t2_full.json)
- [data/processed/b5_corrected/zero_cost/smarttrend_backtest_scaled_33_33_34.json](file:///d:/trademind-ai/data/processed/b5_corrected/zero_cost/smarttrend_backtest_scaled_33_33_34.json)

---

## 7. Remaining Limitations & Honesty Disclosure

Even after all four accounting defects are resolved, the following real-world and methodological limitations remain and must be disclosed in every downstream evaluation:

1. **Short-selling mechanics & carry costs unmodeled:** SELL trades simulate spot short exposure without margin borrow fees, perpetual futures funding rates, or forced liquidation thresholds.
2. **Unrealized P&L on `OPEN_AT_END` setup:** Setup `#553` (SELL) remains open at the final candle under `scaled_33_33_34` and `t2_full` and is excluded from realized closed-trade P&L (transparently reported as `open_at_end: 1`).
3. **Intra-bar ambiguity (`4` setups, `0.72%`):** Four historical setups hit both SL and a target within the same 15-minute bar and are settled conservatively as stop-loss hits (`conservative_sl`) without tick-level order-book replay.
4. **Exchange feed & manual TradingView parity still pending:** All backtests ran on Coinbase spot `BTC-USD` (`COINBASE:BTC-USD`), not exact TradingView `CRYPTO:BTCUSD`. The 20-signal manual TradingView parity checklist ([signal_parity_report.md](file:///d:/trademind-ai/tradingview/documentation/signal_parity_report.md)) remains `UNVERIFIED` pending manual chart inspection.
5. **No profitability claim:** Under realistic spot execution costs (`0.06%` taker fee/side + `2 bps` base / `5 bps` extra SL slippage), SmartTrend v1.2 is deeply unprofitable across every tested profile (`-64.56%` to `-67.18%` combined; `-33.85%` to `-41.33%` BUY-only; `-43.79%` to `-46.65%` SELL-only).

---

## 8. Final Verdict

**Verdict: `PASS WITH LIMITATIONS`**

All four accounting defects audited in Module B4 are cleanly resolved, independently reproduced, preserved side-by-side against the original B2 baseline, and verified by 35/35 passing backend unit tests with zero modifications to signal logic, Pine Script, or frontend code. The `WITH LIMITATIONS` qualification reflects the unmodeled short-carry/funding costs, pending manual TradingView chart parity verification, and non-equivalence between `COINBASE:BTC-USD` and `CRYPTO:BTCUSD`.
