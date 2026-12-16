# Module B4: TradeMind AI — Backtesting Financial Accuracy Audit

**Audit Scope:** Read-only financial calculation audit of `backend/backtesting/` (`engine.py`, `metrics.py`, `signal_engine.py`, `indicators.py`, `tests/test_backtesting.py`) against the unmodified baseline results in `tradingview/documentation/backtesting_engine_report.md`.  
**Baseline Preserved (Unmodified):** `$10,000` initial capital · `1%` risk per trade · next `15m` open entry · `0.06%` fee/side · `2 bps` base slippage + `5 bps` extra SL slippage · Combined baseline return **`-67.20%`** · Combined profit factor **`0.4508`** · Combined max drawdown **`68.37%`**.  
**Restrictions Honored:** Zero changes to Pine Script, trading rules, parameters, `engine.py`, `metrics.py`, or historical baseline files. Every defect or limitation discovered is documented transparently below with a separate proposed correction plan.

---

## Final Audit Verdict: **`PASS WITH LIMITATIONS`**

- **Core Per-Trade Financial Accounting:** **PASS (Exact to `$0.0001` across all 5 independent hand-calculated scenarios)** — position sizing caps implicit leverage cleanly, fees and slippage are neither double-charged nor omitted, partial exit weights reconcile to `100%` of quantity, gap-aware SL and conservative ambiguous-candle rules work as specified, and Combined equity/drawdown/R-multiples (`-67.20%`, `PF 0.4508`, `Max DD 68.37%`, `-0.5314 R`) are mathematically exact.
- **Documented Defects & Limitations Preventing Unconditional `PASS`:** One medium-severity accounting mismatch on standalone BUY-only / SELL-only equity compounding (attribution vs. independent accounts), three low-severity edge-case hardening gaps (bankruptcy floor, spot entry-fee cash reservation inside `1.0x` notional cap, stale entry across a missing-candle outage gap), and the empirical finding that `97.64%` of `15m` BTC trades hit the `1.0x` spot notional cap (median actual risk = `0.4063%` of equity rather than `1.00%`).

---

## 1. Detailed Audit Findings by Requirement

### 1.1 Position Sizing (`engine.py` L178–189)
- **Formula Audited:**
  $$\text{entry\_fill} = \text{raw\_entry} \times (1 \pm \text{slip\_rate}), \quad \text{effective\_risk} = |\text{entry\_fill} - \text{sl}|$$
  $$\text{raw\_qty} = \frac{\text{equity} \times 0.01}{\text{effective\_risk}}, \quad \text{max\_qty} = \frac{\text{equity} \times \text{max\_position\_notional\_pct}}{\text{entry\_fill}}, \quad \text{qty} = \min(\text{raw\_qty}, \text{max\_qty})$$
- **1% Risk Check:** When stop distance $\ge 1.0\%$ of entry price, `qty == raw_qty` and actual dollar risk `initial_risk_usd == qty * effective_risk` is **exactly `1.00%` of current account equity** (measured from actual slipped fill to stop).
- **Implicit Leverage & Narrow-Stop Protection:** Because `max_position_notional_pct = 1.0` by default, **zero implicit leverage or borrowed capital is assumed** on long spot trades, and narrow stops **cannot** cause runaway position sizes.
- **Critical Empirical Finding on `COINBASE_BTCUSD_15m.csv` (`552` Executed Trades):**
  - **`539 / 552` trades (`97.64%`) were capped by `max_qty`** because `1.5 × ATR(14)` on `15m` BTC is narrower than `1.0%` of price.
  - **Actual risk per trade:** Median **`0.4063%`** of equity (min `0.0887%`, max `1.0000%`), NOT `1.00%`. Without the `1.0x` cap, the narrowest stop (`0.0887%`) would have demanded `~11.3x` leverage.
  - **Direct explanation of `-0.5314 R` fee/slippage drag:** Because notional is capped at `100%` of equity while stop distance averages `~0.41%` of notional, round-trip taker fees (`0.12%`) + slippage (`0.04%–0.09%`) = `~0.16%–0.21%` of notional, which equals **`~40%–53%` of `1R` on every single trade**.
- **Minor Finding (Defect #3 — Low):** `max_qty = equity / entry_fill` allocates `100.00%` of equity to asset notional and deducts the `0.06%` entry fee separately (`100.06%` gross cash outlay). A strict unleveraged spot cash constraint would use `max_qty = equity / (entry_fill * (1 + fee_rate_per_side))`.

### 1.2 Transaction Costs: Fees & Slippage (`engine.py` L138–146, L196–219, L326)
- **Entry & Exit Fees:**
  - Entry fee charged once: `entry_fill * qty * fee_rate_per_side`.
  - Exit fee charged once per executed exit tranche `k`: `exit_fill_k * tranche_qty_k * fee_rate_per_side`.
  - Verified across `t1_full`, `t2_full`, and `scaled_33_33_34`: $\sum_k \text{tranche\_qty}_k = \text{qty}$ exactly — **no double-charging and no omitted fees**.
- **Slippage Direction & Cash-Flow Identity:**
  - BUY entry fills higher (`raw_entry * (1 + 2 bps)`); BUY exit fills lower (`raw_exit * (1 - bps)`).
  - SELL entry fills lower (`raw_entry * (1 - 2 bps)`); SELL exit fills higher (`raw_exit * (1 + bps)`).
  - Stop-loss exits apply `sl_bps_total = 2 + 5 = 7 bps` (`0.07%`).
  - Verified algebraic identity for both BUY and SELL:
    $$\text{gross\_pnl} - \text{total\_slippage} - \text{total\_fees} \equiv \sum_k \text{tranche\_qty}_k \times \text{sign} \times (\text{exit\_fill}_k - \text{entry\_fill}) - \text{total\_fees}$$
    No sign inversions or double-deductions exist.

### 1.3 Exit Accounting (`engine.py` L37–41, L221–294)
- **Scaling Profiles Verified:**
  - `t1_full`: `(1.0, 0.0, 0.0)` — exits 100% at `T1`, immediately terminating the trade on the `T1` bar.
  - `t2_full`: `(0.0, 1.0, 0.0)` — ignores `T1` for exits, closes 100% at `T2` (or `SL`/`Expired`/`Ambiguous`).
  - `scaled_33_33_34`: `(1/3, 1/3, 1 - 2/3)` — closes `1/3` at `T1`, `1/3` at `T2`, and exact residual `rem_qty` at `T3` (or `SL`/`Expired`/`Ambiguous`), leaving `rem_qty == 0.0` with no floating-point dust.
- **Expiry & End-of-Data Exits:**
  - Expired setups (`32` bars) close residual `rem_qty` at `closes[max_bar]` with base slippage + exit fee; Layer 1 still reports `EXPIRED` neutrally.
  - `OPEN_AT_END` setups (e.g., SELL `#553` under `scaled_33_33_34` and `t2_full`) return `None` so open unrealized positions are never miscounted as closed trades. *(Note: under `t1_full`, `#553` genuinely hit `T1` before `2026-12-04T05:45:00Z` and closed cleanly, explaining `318` SELL trades on `t1_full` vs. `317` on `scaled_33_33_34`.)*
- **Ambiguous Same-Candle Handling:**
  - Checked **first** on every bar (`if sl_touched and any_target:` before any target tranche runs).
  - Under default `conservative_sl`, remaining quantity exits at gap-aware `SL` + `7 bps` total slippage + exit fee — **never assumes a target filled before `SL`**.

### 1.4 Equity, Compounding & Drawdown (`engine.py` L401–446, `metrics.py` L180–207)
- **Combined Equity & Drawdown:** Strictly chronological realized compounding (`running_equity += trade.net_pnl_usd`). Peak-to-trough `max_dd_usd` and `max_dd_pct = (peak - equity) / peak * 100` match independent hand calculations (`$6,940.15` / `68.37%` combined).
- **Overlapping Positions:** Under default `allow_opposite_replacement = False`, a new setup cannot open until `min_bars_cooldown = 2` bars after the prior setup closes (`zero` simultaneous positions). Even with `allow_opposite_replacement = True`, prior setup closes at bar `k` close and replacement enters at bar `k + 1` open (`zero` overlap).
- **Verified Defect #1 (Medium — Standalone BUY/SELL vs. Combined Equity Attribution Mismatch):**
  - `run_backtest()` runs **one** combined equity loop (`running_equity`), then passes the `buy_trades` and `sell_trades` subsets (whose dollar sizes were governed by **combined** equity) into `compute_execution_metrics(..., initial_capital=10_000)`.
  - **Measured Impact on `COINBASE_BTCUSD_15m.csv` (`scaled_33_33_34`):**
    | Bucket | Engine Attribution Result (Sized on Combined Equity) | True Independent Standalone Compounded Account | Difference |
    | :--- | :---: | :---: | :---: |
    | **BUY Only** | `$7,085.26` (`-29.15%`, Max DD `29.72%`) | **`$6,150.90`** (`-38.49%`, Max DD `39.12%`) | `-$934.36` (`-9.34 pp`) |
    | **SELL Only** | `$6,195.04` (`-38.05%`, Max DD `39.65%`) | **`$5,333.05`** (`-46.67%`, Max DD `48.57%`) | `-$861.99` (`-8.62 pp`) |
    | **Combined** | `$3,280.30` (`-67.20%`, Max DD `68.37%`) | **`$3,280.30`** (`-67.20%`, Max DD `68.37%`) | **`$0.00` (Exact)** |
  - Notice: `Combined` return/DD/PF and scale-invariant `average_r_multiple` (`BUY -0.5852 R`, `SELL -0.4916 R`, `Combined -0.5314 R`) are **100% exact**, while BUY-only and SELL-only dollar equity curves currently represent *contribution slices of the combined account* rather than independent single-direction accounts.
- **Verified Defect #2 (Low — No Bankruptcy Floor Guard):** `run_backtest()` does not halt if `running_equity <= 0`, which could yield negative `qty` under extreme leveraged stress tests. (Zero impact on the baseline Coinbase run because equity stayed `>= $3,280.30`.)

### 1.5 Execution Assumptions & Spot/Derivatives Differences (`engine.py` L164–183, L244–258)
- **Next-Bar Open Execution:** Correctly enters at `opens[signal_bar_index + 1]` (zero signal-bar close lookahead) and skips trades cleanly if `opens[entry_bar]` gaps already beyond `SL` (`effective_risk <= 0`).
- **Gaps Through SL & Targets:** Default `bar_open_gap_aware` fills SL at the worse of `cur_sl` or `opens[bar]` (plus `7 bps`), while targets fill conservatively at `setup.t1/t2/t3` (no positive gap windfall).
- **Verified Defect #4 (Low/Medium — Missing Next Bar After Signal):** If an exchange outage omits the `15m` bar immediately following a signal, `entry_bar = signal_bar_index + 1` points to the first post-outage bar (potentially hours stale) and executes at its open while setting `data_gap_affected = True`, rather than cancelling stale entries. *(Zero impact on Coinbase baseline: `0` gap-affected setups.)*
- **Real-World Spot vs. Derivatives Differences:**
  - Short (`SELL`) trades on `COINBASE:BTC-USD` spot omit real-world **margin borrow interest** (spot margin) or **8-hour perpetual funding rates** and liquidation engines (perpetual futures).
  - Real order books have variable bid-ask spread and market impact during volatility spikes; flat `2 bps` / `7 bps` slippage is an approximation.
  - Real `OPEN_AT_END` residual positions carry unrealized mark-to-market P&L not included in closed-trade `final_equity`.

---

## 2. Independent Hand-Calculated Verification Scenarios (5 / 5 Exact Matches)

All 5 independent hand-calculated scenarios were verified directly against `_simulate_single_setup()` with `0.06%` fee/side, `2 bps` base slippage, and `5 bps` extra SL slippage:

| # | Scenario | Key Setup Inputs | Hand-Calculated Net P&L | Engine Net P&L | Hand Fees / Slip | Engine Fees / Slip | Verdict |
| :-: | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **1** | **BUY Wide Stop (`t1_full`)** | `$10k` eq, Entry `$50k`, SL `$49k` (`2%`), T1 `$51k` → `qty = 0.09900990` (`$4,951.49` notional, **uncapped 1% risk = `$100.00`**) | `+$91.0099` | `+$91.0099` | `$6.0000` / `$2.0000` | `$6.0000` / `$2.0000` | **EXACT MATCH** |
| **2** | **SELL Gap Through SL** | `$10k` eq, Entry `$60k`, SL `$61.2k` (`2%`), Bar 2 opens `$61.5k` (gap past SL!) → gap-aware fill `$61,500` + `7 bps` | `-$134.3208` | `-$134.3208` | `$6.0164` / `$4.5421` | `$6.0164` / `$4.5421` | **EXACT MATCH** |
| **3** | **BUY Partial `scaled_33_33_34`** | `$10k` eq, Entry `$50k`, SL `$49k` → `1/3` @ T1 (`$51k`), `1/3` @ T2 (`$52k`), final `1/3` @ SL (`$49k`) | `+$57.2249` | `+$57.2249` | `$5.9797` / `$2.8020` | `$5.9797` / `$2.8020` | **EXACT MATCH** |
| **4** | **BUY Narrow `0.30%` Stop (Capped)** | `$10k` eq, Entry `$80k`, SL `$79,760` (`$240`) → uncapped `$31,256` (`3.13x`) **capped to `$10,000` (`1.0x`)**, actual risk = `$31.99` (`0.32%`), T1 win yields `+0.4368 R` net | `+$13.9732` | `+$13.9732` | `$12.0168` / `$4.0040` | `$12.0168` / `$4.0040` | **EXACT MATCH** |
| **5** | **BUY Ambiguous SL+T1 & Expiry** | **5A:** Bar 1 touches SL `$49k` & T1 `$51k` → Conservative SL (`-$109.2758`). **5B:** 32-bar Expiry closes at `$50.4k` (`+$31.6515`) | `-$109.2758` / `+$31.6515` | `-$109.2758` / `+$31.6515` | Exact | Exact | **EXACT MATCH** |

---

## 3. Proposed Separate Correction Plan (Not Applied During This Read-Only Audit)

In a dedicated follow-up PR (after approving whether to keep attribution vs. standalone BUY/SELL curves):
1. **Fix Defect #1 (BUY/SELL Standalone Equity):** In `engine.py`, simulate independent `buy_only` and `sell_only` equity curves (starting at `initial_capital` each) alongside the `combined` equity curve—and label combined-account contribution clearly as `attribution_pnl_usd` vs. `standalone_final_equity`.
2. **Fix Defect #2 (Bankruptcy Floor):** Halt trade simulation in `run_backtest()` whenever `running_equity <= 0` and flag `account_blown = True`.
3. **Fix Defect #3 (Spot Entry-Fee Cash Reserve):** When `max_position_notional_pct <= 1.0`, compute `max_qty = (equity * max_position_notional_pct) / (entry_fill * (1.0 + fee_rate_per_side))` so spot entry notional + entry fee never exceed `100%` of equity.
4. **Fix Defect #4 (Stale Outage Entry Guard):** Add `skip_entry_on_missing_next_bar: bool = True` to `ExecutionConfig` so signals whose `t + 1` candle is missing due to an exchange outage are cancelled instead of filled hours later.
5. **Add Optional Funding / Margin Cost Model:** Add configurable `funding_rate_per_8h` for realistic perpetual `SELL` simulations in future strategy research.

---

## 4. Test Suite Verification

Added a read-only regression test (`test_hand_calculated_financial_accuracy_audit_scenarios`) in `backend/tests/test_backtesting.py` locking in all 5 hand-calculated financial checks above without altering any engine logic. Full backend suite result: **31 / 31 PASSED**.
