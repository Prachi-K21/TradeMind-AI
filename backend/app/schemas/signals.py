"""Pydantic schemas for Module B6 Historical Signal Inspector API."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class HistoricalTrends(BaseModel):
    """Multi-timeframe trend classifications at the inspected candle."""

    trend_15m: Optional[str] = Field(default=None, description="15M EMA 9/21 trend")
    trend_1h: Optional[str] = Field(default=None, description="Confirmed closed 1H EMA 21/50 trend")
    trend_4h: Optional[str] = Field(default=None, description="Confirmed closed 4H EMA 50/200 trend")


class HistoricalIndicators(BaseModel):
    """Indicator values computed strictly up to the inspected closed candle."""

    rsi_14: Optional[float] = None
    macd_line: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None
    macd_status: Optional[str] = None
    atr_14: Optional[float] = None


class SourceDatasetInfo(BaseModel):
    """Dataset provenance and coverage metadata."""

    source_label: str
    symbol: str
    timeframe: str
    dataset_file: str
    is_exact_tradingview_crypto_btcusd: bool = False
    total_bars: int
    first_bar_utc: Optional[str] = None
    last_bar_utc: Optional[str] = None
    first_ready_utc: Optional[str] = None
    gap_events_in_dataset: int = 0
    missing_candles_in_dataset: int = 0


class HistoricalSignalResponse(BaseModel):
    """Read-only exact-timestamp historical signal inspection response."""

    mode: Literal["HISTORICAL_INSPECTION"] = "HISTORICAL_INSPECTION"
    is_live_status: bool = False
    status: Literal["SIGNAL_FOUND", "NO_SIGNAL"]
    reason: str
    symbol: str
    timeframe: str
    requested_timestamp_utc: str
    candle_found: bool
    signal_timestamp_utc: Optional[str] = None
    candle_close_utc: Optional[str] = None
    bar_index: Optional[int] = None
    setup_id: Optional[int] = None
    direction: Optional[Literal["BUY", "SELL"]] = None
    entry: Optional[float] = None
    stop_loss: Optional[float] = None
    t1: Optional[float] = None
    t2: Optional[float] = None
    t3: Optional[float] = None
    risk_dist: Optional[float] = None
    data_ready: bool = False
    trends: HistoricalTrends
    indicators: HistoricalIndicators
    source_dataset: SourceDatasetInfo
    data_limitations: List[str]
    verification_status: Literal["UNVERIFIED"] = "UNVERIFIED"


class ParitySampleSummary(BaseModel):
    """Quick-reference historical sample item for manual TradingView verification."""

    setup_id: int
    direction: Literal["BUY", "SELL"]
    signal_time_utc: str
    period_ym: str
    entry_ref_close: float
    in_tv_free_52d_window: bool
    parity_status: Literal["UNVERIFIED"] = "UNVERIFIED"


class ParitySamplesResponse(BaseModel):
    """Dataset summary plus stratified unverified parity sample timestamps."""

    source_dataset: SourceDatasetInfo
    samples: List[ParitySampleSummary]
