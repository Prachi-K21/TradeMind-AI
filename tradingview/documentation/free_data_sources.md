# TradeMind AI — Free Historical 15-Minute Bitcoin USD OHLCV Data Sources

**Purpose:** Identify legitimate, zero-cost alternatives to TradingView's paid *Export chart data* feature for obtaining historical **15-minute (`15m`) Bitcoin USD OHLCV** data for TradeMind SmartTrend v1.2 research.  
**Target Local Files (Module B1):** `data/raw/COINBASE_BTCUSD_15m.csv` + `data/raw/COINBASE_BTCUSD_15m.meta.json` (gitignored, explicitly labeled `COINBASE:BTC-USD` — never substituted as exact TradingView `CRYPTO:BTCUSD`)  
**Scope Status:** Module B1 Downloader & Validator implemented and executed — **no Pine Script trading rules were modified, no trading backtest has been executed, and no performance figures are invented.**

---

## 1. Critical Provenance Rule: Never Silently Substitute Feeds

TradingView's **`CRYPTO:BTCUSD`** is TradingView's proprietary composite crypto index feed—not a single public exchange API. Because no free public API exports TradingView's exact `CRYPTO:BTCUSD` composite series:

1. **Never silently treat another exchange feed as identical to `CRYPTO:BTCUSD`.** Every downloaded CSV must carry explicit provenance (`source` column + `data/raw/CRYPTO_BTCUSD_15m.meta.json` sidecar recording the true exchange, symbol, quote currency, and `"is_exact_tv_crypto_btcusd": false`).
2. **Distinguish `BTCUSD` (Fiat USD) from `BTCUSDT` (Tether Stablecoin):**
   - **Fiat `BTCUSD` Spot** (`COINBASE:BTC-USD`, `BITSTAMP:btcusd`, `KRAKEN:XBTUSD`) quotes Bitcoin directly against US Dollars.
   - **Tether `BTCUSDT` Spot / Perpetuals** (`BINANCE:BTCUSDT`, `BINANCE:BTCUSDT.P`) quotes Bitcoin against `USDT`, which can trade at a temporary premium/discount to USD, carries higher liquidation wick extremes on perpetual futures, and has separate fee/funding structures.
3. **Free TradingView Parity Tip:** Because `TradeMind_SmartTrend_v1.pine` is already **100% symbol-independent** (`syminfo.tickerid`), when you download free Coinbase `BTC-USD` data, you can switch your free TradingView chart to **`COINBASE:BTCUSD`** (`15m`) to perform exact 1-to-1 candle and signal parity checks against your local CSV without paying for TradingView Premium.

---

## 2. Comparison of Legitimate Free Historical `15m` Data Sources

| Source | Pair & Quote | `15m` Historical Depth | Max Candles / Request | Public Rate Limits | Auth Required | Suitability for SmartTrend v1.2 |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **Coinbase Advanced Trade Public Market API** | `BTC-USD` (Fiat USD Spot) | **Multi-year** (back to 2015) | **300–350** (`granularity=FIFTEEN_MINUTE`) | ~600 GET req / 10s (rolling; use polite 0.2s delay + 429 backoff) | **No** (`/market/` endpoint) | **Primary Recommended** — pure USD spot, deep history, TradingView parity via `COINBASE:BTCUSD` |
| **Bitstamp Public API v2** | `btcusd` (Fiat USD Spot) | **Multi-year** (one of oldest USD venues) | **1,000** (`step=900`) | 400 req/s, 10,000 req / 10 min | **No** | **Strong Backup / Cross-Check** — pure USD spot, fastest REST pagination (~36 calls/year) |
| **Kraken Downloadable OHLCVT CSVs** | `XBTUSD` (Fiat USD Spot) | **Full history** (inception to present) | Bulk ZIP CSV (`XBTUSD_15.csv`) | No API rate limit (manual/bulk download) | **No** | **Strong Offline Archive** — omits zero-trade bars (requires explicit gap handling); note REST `/0/public/OHLC` is capped at **720 bars (7.5 days)** |
| **Binance Public Data (`data.binance.vision`)** | `BTCUSDT` (Tether Spot & Perp) | **Multi-year** (2017+ Spot; 2019+ Perp) | Bulk monthly/daily ZIP CSVs (`1,000` on REST) | No limit on Vision archive (6,000 weight/min on REST) | **No** | **Secondary Comparison Only** — best free bulk archive, but **Tether (`BTCUSDT`)**, not fiat `BTCUSD` |
| **Binance.US (`api.binance.us`)** | `BTCUSD` / `BTCUSDT` | Multi-year (subject to US pair/fiat history changes) | `1,000` (`/api/v3/klines`) | 6,000 weight/min | **No** | **Not Preferred** — lower liquidity and historical fiat-rail disruptions compared to Coinbase/Bitstamp |
| **Yahoo Finance (`yfinance`)** | `BTC-USD` (Composite) | **Last 60 days MAX** for `15m` | Single `yf.download(..., period="60d", interval="15m")` | Unofficial rate throttling | **No** | **Insufficient for Full Validation** — `4H EMA 200` warm-up uses 33.3 days, leaving only ~26 days of usable sample |

---

## 3. Recommended Approach for Initial Research Backtest

### Primary Recommendation: **Coinbase Advanced Trade Public Market API (`BTC-USD`)**
Why it is the best free starting source for TradeMind AI:
1. **True Fiat `BTC-USD` Spot Feed:** Matches the requested `BTCUSD` quote denomination directly without Tether (`USDT`) de-peg distortion.
2. **Deep Multi-Regime History:** Easily downloads **6–12+ months** (`~17,500–35,000+` `15m` candles) plus the `33.3`-day (`3,200`-bar) `4H EMA 200` warm-up buffer—unlike Yahoo Finance's 60-day cap or Kraken REST's 7.5-day cap.
3. **Zero Cost & Zero API Key:** Uses the official public read endpoint:
   `GET https://api.coinbase.com/api/v3/brokerage/market/products/BTC-USD/candles`
   *(Note: Use `/api/v3/brokerage/market/...`, not the deprecated legacy `api.exchange.coinbase.com` host.)*
4. **Free TradingView Parity Verification:** You can open `COINBASE:BTCUSD` (`15m`) on a free TradingView account and cross-check sampled historical BUY/SELL timestamps and `Entry/SL/T1/T2/T3` values bar-for-bar.
5. **Fast Pagination:** At `300` candles per request (`3.125` days per call), **400 days** (`~38,400` `15m` bars = 33.3 days warm-up + ~12 months evaluation) takes only **~128 GET requests** (~25–40 seconds with polite `0.2s` throttling).

### Secondary Cross-Check Options
- **Pure-USD Venue Cross-Check:** Download **Bitstamp `btcusd`** (`GET https://www.bitstamp.net/api/v2/ohlc/btcusd/?step=900&limit=1000`) to measure how sensitive signals are across two independent USD spot venues.
- **Perpetual / `BTCUSDT` Comparison (Clearly Labeled Separate Dataset):** Later, download **Binance Vision** (`https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/15m/`) into a **separate** file (e.g., `data/raw/BINANCE_BTCUSDT_PERP_15m.csv`) if researching perpetual futures short execution. Never merge `BTCUSDT` into a `BTCUSD` dataset.

---

## 4. How to Download & Save to `data/raw/CRYPTO_BTCUSD_15m.csv`

### Standardized Output Schema (UTC + Provenance)
Save the cleaned dataset to `data/raw/CRYPTO_BTCUSD_15m.csv` (already excluded from Git by `.gitignore`) with these exact columns:

| Column | Type / Format | Description |
| :--- | :--- | :--- |
| `time` | UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`) | Candle open time in UTC, strictly ascending on `900s` (`15m`) boundaries |
| `open` | `float` | Opening price (`USD`) |
| `high` | `float` | Highest price (`USD`) |
| `low` | `float` | Lowest price (`USD`) |
| `close` | `float` | Closing price (`USD`) |
| `volume` | `float` | Base asset (`BTC`) traded volume in the `15m` interval |
| `source` | `string` | Explicit feed tag (`COINBASE:BTC-USD`) so provenance is preserved in every row |

Alongside the CSV, always write **`data/raw/CRYPTO_BTCUSD_15m.meta.json`** recording:
- `source_exchange`: `"COINBASE"`
- `source_symbol`: `"BTC-USD"`
- `quote_currency`: `"USD"`
- `tradingview_reference_target`: `"CRYPTO:BTCUSD"`
- `is_exact_tv_crypto_btcusd`: `false`
- `interval_seconds`: `900`
- `downloaded_utc`, `start_utc`, `end_utc`, `row_count`, and full data-quality validation summary.

### Reference Download & Validation Workflow (Python)
When ready to fetch data (uses standard `requests` / `pandas` available in `backend/venv` — **not executed yet**):

```python
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
import pandas as pd
import requests

ENDPOINT = "https://api.coinbase.com/api/v3/brokerage/market/products/BTC-USD/candles"
OUT_CSV = Path("data/raw/CRYPTO_BTCUSD_15m.csv")
OUT_META = Path("data/raw/CRYPTO_BTCUSD_15m.meta.json")
STEP_SECONDS = 900          # 15 minutes
CANDLES_PER_CALL = 300      # Safe under Coinbase's 300-350 per-request limit
TOTAL_DAYS = 400            # ~33.3 days 4H EMA-200 warm-up + ~12 months evaluation


def fetch_coinbase_btcusd_15m(total_days: int = TOTAL_DAYS) -> pd.DataFrame:
    end_dt = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    end_ts = int(end_dt.timestamp()) - (int(end_dt.timestamp()) % STEP_SECONDS)
    start_ts = end_ts - (total_days * 86400)

    rows = []
    cursor = start_ts
    chunk_span = CANDLES_PER_CALL * STEP_SECONDS

    while cursor < end_ts:
        chunk_end = min(cursor + chunk_span, end_ts)
        params = {
            "start": str(cursor),
            "end": str(chunk_end),
            "granularity": "FIFTEEN_MINUTE",
        }
        for attempt in range(5):
            resp = requests.get(ENDPOINT, params=params, timeout=20)
            if resp.status_code == 429:
                time.sleep(2 ** attempt)
                continue
            resp.raise_for_status()
            payload = resp.json()
            for c in payload.get("candles", []):
                rows.append({
                    "ts": int(c["start"]),
                    "open": float(c["open"]),
                    "high": float(c["high"]),
                    "low": float(c["low"]),
                    "close": float(c["close"]),
                    "volume": float(c["volume"]),
                })
            break
        cursor = chunk_end
        time.sleep(0.2)  # Polite throttling well under public rate limit

    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df["source"] = "COINBASE:BTC-USD"
    return df[["ts", "time", "open", "high", "low", "close", "volume", "source"]]
```

---

## 5. Mandatory Data Quality Validation Checks

Before any downloaded CSV is accepted into Module B (Backtesting Engine), run these **5 validation gates** and save the summary inside `CRYPTO_BTCUSD_15m.meta.json`:

| # | Validation Check | Exact Rule | Action on Failure |
| :-: | :--- | :--- | :--- |
| **1** | **UTC Alignment & Ordering** | Every timestamp parses as UTC, satisfies `ts % 900 == 0`, and is strictly ascending after sorting. | Reject malformed/unaligned rows and log exact timestamps. |
| **2** | **Duplicate Candles** | Check `df["ts"].duplicated().sum()`. | Log duplicate count; drop exact duplicates (keep last) and fail if conflicting OHLC values exist for the same timestamp. |
| **3** | **Missing Candles & Gaps** | Compute `diffs = df["ts"].diff()`. Any `diff > 900` is a missing-candle gap (`missing_bars = (diff // 900) - 1`). | Report total missing bars, gap count, largest gap (minutes), and exact gap timestamps. **Never silently forward-fill large outages**; flag affected setups or exclude corrupted windows. |
| **4** | **OHLC & Volume Integrity** | Verify zero `NaN`/`inf`, `open > 0`, `high > 0`, `low > 0`, `close > 0`, `volume >= 0`, `high >= max(open, close)`, `low <= min(open, close)`, `high >= low`. Also flag extreme single-bar moves (`abs(close - open) / open > 0.15` or `(high - low) / low > 0.20`) for manual sanity review. | Hard-fail on any `NaN`, non-positive price, or OHLC inversion; log extreme spike timestamps for manual inspection. |
| **5** | **Warm-Up & Sample Sufficiency** | Verify total span `>= 3,200` `15m` candles (`33.3` days for `4H EMA 200` warm-up) plus sufficient post-warmup coverage (recommend `>= 17,500` bars / 6+ months). | Warn if post-warmup sample is too short to include both bullish and bearish `4H` regimes. |

### Reference Validation Snippet (Python)

```python
def validate_15m_ohlcv(df: pd.DataFrame) -> dict:
    df = df.sort_values("ts").reset_index(drop=True)
    dup_count = int(df["ts"].duplicated().sum())
    if dup_count > 0:
        # Fail if duplicate timestamps have conflicting OHLC prices
        conflicting = df[df["ts"].duplicated(keep=False)].groupby("ts")[["open", "high", "low", "close"]].nunique()
        if (conflicting > 1).any().any():
            raise ValueError("Conflicting OHLC values found for duplicate timestamps")
        df = df.drop_duplicates(subset=["ts"], keep="last").reset_index(drop=True)

    unaligned = int((df["ts"] % 900 != 0).sum())
    nulls = int(df[["open", "high", "low", "close", "volume"]].isna().sum().sum())
    non_pos = int((df[["open", "high", "low", "close"]] <= 0).any(axis=1).sum())
    neg_vol = int((df["volume"] < 0).sum())
    bad_high = int((df["high"] < df[["open", "close"]].max(axis=1)).sum())
    bad_low = int((df["low"] > df[["open", "close"]].min(axis=1)).sum())
    bad_hl = int((df["high"] < df["low"]).sum())

    diffs = df["ts"].diff().dropna()
    gap_rows = df.loc[diffs[diffs > 900].index, ["time", "ts"]].copy()
    gap_rows["missing_candles"] = (diffs[diffs > 900].values // 900 - 1).astype(int)
    total_missing = int(gap_rows["missing_candles"].sum()) if len(gap_rows) else 0
    max_gap_bars = int(gap_rows["missing_candles"].max()) if len(gap_rows) else 0

    spikes = df[(df["high"] - df["low"]) / df["low"] > 0.20][["time", "open", "high", "low", "close"]]

    summary = {
        "row_count": int(len(df)),
        "start_utc": str(df["time"].iloc[0]),
        "end_utc": str(df["time"].iloc[-1]),
        "duplicates_removed": dup_count,
        "unaligned_timestamps": unaligned,
        "null_values": nulls,
        "non_positive_prices": non_pos,
        "negative_volume": neg_vol,
        "ohlc_violations": bad_high + bad_low + bad_hl,
        "gap_events": int(len(gap_rows)),
        "total_missing_candles": total_missing,
        "max_consecutive_missing_candles": max_gap_bars,
        "extreme_range_bars_gt_20pct": int(len(spikes)),
        "meets_4h_ema200_warmup": bool(len(df) > 3200),
        "passed_hard_checks": (unaligned == 0 and nulls == 0 and non_pos == 0 and neg_vol == 0 and (bad_high + bad_low + bad_hl) == 0),
    }
    return summary, df
```

---

## 6. Module B1 Implementation & Terminal Usage Guide

Module B1 has been implemented in the Python backend without modifying any Pine Script rules or running any trading backtest:

- **Downloader:** `backend/data/downloader.py` — paginated unauthenticated Coinbase Advanced Trade Public Market API (`BTC-USD`, `FIFTEEN_MINUTE`), automatic retry with exponential backoff on HTTP `429` / `5xx` / network errors, excludes currently forming candle, deduplicates chunk boundaries, labels every row `COINBASE:BTC-USD`, and writes `data/raw/COINBASE_BTCUSD_15m.csv` + `data/raw/COINBASE_BTCUSD_15m.meta.json`.
- **Validator:** `backend/data/validator.py` — enforces UTC 900-second alignment, monotonicity, duplicates/conflicting duplicates, missing-candle gap detection, OHLCV numeric/finite checks, non-positive price & negative volume checks, high/low consistency, large open gaps (`> 5%`), suspicious intrabar spikes (`> 20%`) / close jumps (`> 15%`), `COINBASE:BTC-USD` provenance verification, and `4H EMA 200` warm-up coverage (`> 3,200` candles).
- **Unit Tests:** `backend/tests/test_data_validator.py` (11 unit tests covering all validator rules and mocked downloader pagination, retries, incomplete-candle exclusion, provenance, and network-failure handling).

### Terminal Commands (Windows PowerShell, from `d:\trademind-ai`)

**1. Download & automatically validate 730 days (2 years) of closed 15m Coinbase `BTC-USD` candles:**
```powershell
cd d:\trademind-ai\backend
.\venv\Scripts\python.exe -m data.downloader --days 730 --delay 0.08
```
*(Optional flags: `--days 365`, `--delay 0.12`, `--max-retries 5`, `--output-csv <path>`, `--output-meta <path>`.)*

**2. Run standalone OHLCV validation on the saved CSV (and refresh metadata):**
```powershell
cd d:\trademind-ai\backend
.\venv\Scripts\python.exe -m data.validator --csv ..\data\raw\COINBASE_BTCUSD_15m.csv --update-meta ..\data\raw\COINBASE_BTCUSD_15m.meta.json
```

**3. Run all backend unit tests (Module B1 + FastAPI health checks):**
```powershell
cd d:\trademind-ai\backend
.\venv\Scripts\python.exe -m pytest tests -v
```

### Verified Baseline Download Summary (`2026-12-04T06:15:48Z`)

| Field | Measured Value |
| :--- | :--- |
| **Source Provenance** | `COINBASE:BTC-USD` (`is_exact_tradingview_crypto_btcusd: false`; TradingView parity symbol: `COINBASE:BTCUSD`) |
| **Saved Files** | `data/raw/COINBASE_BTCUSD_15m.csv` & `data/raw/COINBASE_BTCUSD_15m.meta.json` |
| **Downloaded Closed Candles** | **`70,045`** (across `234` API requests, `0` retries, `0` empty chunks) |
| **UTC Date Range** | `2024-12-04T05:45:00Z` → `2026-12-04T05:45:00Z` (`730.0` days) |
| **4H EMA 200 Warm-Up Coverage** | **PASS** (`66,845` post-warmup candles / `696.3` usable days) |
| **Hard Validation Checks** | **PASS** (`0` unaligned, `0` duplicates, `0` out-of-order, `0` missing/NaN OHLCV, `0` non-positive prices, `0` negative volumes, `0` high/low violations) |
| **Price Gaps / Suspicious Spikes** | `0` open gaps `> 5%`, `0` intrabar spikes `> 20%`, `0` close jumps `> 15%` |
| **Missing-Candle Gap Warnings** | `3` gap events totaling `36` missing 15m candles (99.95% completeness): `2025-10-25T15:00Z→21:00Z` (`23` bars / 345m), `2026-05-08T04:00Z→06:15Z` (`8` bars / 120m), `2026-05-08T06:15Z→07:45Z` (`5` bars / 75m) |

### Remaining Limitations
1. **Exchange Maintenance Gaps:** The `3` missing-candle windows (`36` bars total) are genuine exchange/feed gaps returned by Coinbase; downstream backtesting (Module B2) must never silently fabricate synthetic prices across these windows and should explicitly mark setups spanning a gap.
2. **Venue Specificity:** `COINBASE:BTC-USD` reflects Coinbase USD spot pricing only—not TradingView's composite `CRYPTO:BTCUSD` index and not perpetual futures (which have funding rates and distinct liquidation wicks).
3. **No Backtest Run Yet:** Module B1 strictly acquires and validates raw market data; strategy signal replay and cost-adjusted backtesting belong to Module B2.
