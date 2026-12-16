"""Historical signal repository reusing Module B6 causal signal index (Module B9.1).

Strictly guarantees:
- Reuses ``app.services.historical_signal_service`` without duplicating indicator or signal math.
- Validates symbol and timeframe strictly (never silently substitutes another exchange/symbol).
- Never invents missing signals or prices; preserves ``UNVERIFIED`` parity status and provenance.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from app.services.historical_signal_service import (
    DATA_LIMITATIONS,
    DEFAULT_COINBASE_CSV,
    InvalidHistoricalQueryError,
    MissingHistoricalDatasetError,
    _STORE as B6_SIGNAL_STORE,
    lookup_historical_signal_in_index,
    normalize_symbol,
    normalize_timeframe,
    parse_strict_utc_iso_timestamp,
)
from research.schemas import DataProvenance, ResearchSignalRecord, SignalListResponse

SIGNAL_ID_RE = re.compile(r"^(?:ST-)?(\d{1,6})$", re.IGNORECASE)


class SignalNotFoundError(LookupError):
    """Raised when a requested signal_id does not exist in the historical replay."""


def format_signal_id(setup_id: int) -> str:
    return f"ST-{int(setup_id):04d}"


def parse_signal_id(raw_signal_id: str) -> int:
    """Parse canonical signal ID ('ST-0001' or '1') into integer setup_id."""
    cleaned = (raw_signal_id or "").strip()
    m = SIGNAL_ID_RE.match(cleaned)
    if not m:
        raise InvalidHistoricalQueryError(
            f"Invalid signal_id '{raw_signal_id}'. Expected format 'ST-0001' or positive integer setup ID."
        )
    setup_id = int(m.group(1))
    if setup_id <= 0:
        raise InvalidHistoricalQueryError("signal_id must be a positive setup number.")
    return setup_id


class SignalRepository:
    """Read-only repository exposing Module B6 historical signals for Module B9.1."""

    def __init__(self, csv_path: Path = DEFAULT_COINBASE_CSV) -> None:
        self.csv_path = csv_path

    def _build_record_from_b6(
        self,
        *,
        idx: Any,
        setup_id: int,
        signal_time_utc: str,
        symbol: str,
        timeframe: str,
    ) -> ResearchSignalRecord:
        b6_resp = lookup_historical_signal_in_index(
            idx,
            symbol=symbol,
            timeframe=timeframe,
            timestamp=signal_time_utc,
        )
        src = b6_resp.source_dataset
        prov = DataProvenance(
            source_module="Module B6 (Historical Signal Inspector / SmartTrend v1.2 Python Replay)",
            source_label=src.source_label,
            symbol=b6_resp.symbol,
            timeframe=b6_resp.timeframe,
            dataset_file=src.dataset_file,
            is_exact_tradingview_crypto_btcusd=src.is_exact_tradingview_crypto_btcusd,
            verification_status="UNVERIFIED",
            notes=list(DATA_LIMITATIONS[:3]),
        )
        return ResearchSignalRecord(
            signal_id=format_signal_id(setup_id),
            setup_id=setup_id,
            bar_index=b6_resp.bar_index,
            timestamp_utc=b6_resp.signal_timestamp_utc or signal_time_utc,
            candle_close_utc=b6_resp.candle_close_utc,
            symbol=b6_resp.symbol,
            data_source=src.source_label,
            timeframe=b6_resp.timeframe,
            direction=b6_resp.direction or "NO_SIGNAL",
            entry=b6_resp.entry,
            stop_loss=b6_resp.stop_loss,
            t1=b6_resp.t1,
            t2=b6_resp.t2,
            t3=b6_resp.t3,
            risk_dist=b6_resp.risk_dist,
            rsi_14=b6_resp.indicators.rsi_14,
            macd_line=b6_resp.indicators.macd_line,
            macd_signal=b6_resp.indicators.macd_signal,
            macd_hist=b6_resp.indicators.macd_hist,
            macd_status=b6_resp.indicators.macd_status,
            atr_14=b6_resp.indicators.atr_14,
            trend_15m=b6_resp.trends.trend_15m,
            trend_1h=b6_resp.trends.trend_1h,
            trend_4h=b6_resp.trends.trend_4h,
            verification_status="UNVERIFIED",
            provenance=prov,
        )

    def list_signals(
        self,
        *,
        symbol: str = "COINBASE:BTCUSD",
        timeframe: str = "15m",
        direction: Optional[str] = None,
        start_utc: Optional[str] = None,
        end_utc: Optional[str] = None,
        search: Optional[str] = None,
        order: str = "desc",
        limit: int = 25,
        offset: int = 0,
    ) -> SignalListResponse:
        norm_symbol = normalize_symbol(symbol)
        norm_tf = normalize_timeframe(timeframe)

        dir_filter: Optional[str] = None
        if direction:
            d = direction.strip().upper()
            if d not in ("BUY", "SELL"):
                raise InvalidHistoricalQueryError("direction filter must be 'BUY' or 'SELL'.")
            dir_filter = d

        start_sec = parse_strict_utc_iso_timestamp(start_utc)[0] if start_utc else None
        end_sec = parse_strict_utc_iso_timestamp(end_utc)[0] if end_utc else None
        if start_sec is not None and end_sec is not None and start_sec > end_sec:
            raise InvalidHistoricalQueryError("start_utc must be earlier than or equal to end_utc.")

        ord_norm = (order or "desc").strip().lower()
        if ord_norm not in ("asc", "desc"):
            raise InvalidHistoricalQueryError("order must be 'asc' or 'desc'.")

        idx = B6_SIGNAL_STORE.get_index(self.csv_path)
        setups = list(idx.setup_by_bar.values())
        setups.sort(key=lambda s: s.setup_id, reverse=(ord_norm == "desc"))

        search_q = (search or "").strip().lower()
        filtered = []
        for s in setups:
            if dir_filter and s.direction != dir_filter:
                continue
            s_sec = int(idx.ts_sec[s.signal_bar_index])
            if start_sec is not None and s_sec < start_sec:
                continue
            if end_sec is not None and s_sec > end_sec:
                continue
            if search_q:
                sig_code = format_signal_id(s.setup_id).lower()
                if (
                    search_q not in sig_code
                    and search_q not in str(s.setup_id)
                    and search_q not in s.signal_time_utc.lower()
                    and search_q not in s.direction.lower()
                ):
                    continue
            filtered.append(s)

        total = len(filtered)
        page_setups = filtered[offset : offset + limit]
        items = [
            self._build_record_from_b6(
                idx=idx,
                setup_id=s.setup_id,
                signal_time_utc=s.signal_time_utc,
                symbol=norm_symbol,
                timeframe=norm_tf,
            )
            for s in page_setups
        ]

        src = idx.source_info
        prov = DataProvenance(
            source_module="Module B6 (Historical Signal Inspector / SmartTrend v1.2 Python Replay)",
            source_label=src.source_label,
            symbol=norm_symbol,
            timeframe=norm_tf,
            dataset_file=src.dataset_file,
            is_exact_tradingview_crypto_btcusd=src.is_exact_tradingview_crypto_btcusd,
            verification_status="UNVERIFIED",
            notes=list(DATA_LIMITATIONS[:3]),
        )
        return SignalListResponse(
            total=total,
            limit=limit,
            offset=offset,
            symbol=norm_symbol,
            timeframe=norm_tf,
            direction_filter=dir_filter,
            items=items,
            provenance=prov,
        )

    def get_signal_by_id(
        self,
        signal_id: str,
        *,
        symbol: str = "COINBASE:BTCUSD",
        timeframe: str = "15m",
    ) -> ResearchSignalRecord:
        norm_symbol = normalize_symbol(symbol)
        norm_tf = normalize_timeframe(timeframe)
        target_setup_id = parse_signal_id(signal_id)

        idx = B6_SIGNAL_STORE.get_index(self.csv_path)
        for setup in idx.setup_by_bar.values():
            if setup.setup_id == target_setup_id:
                return self._build_record_from_b6(
                    idx=idx,
                    setup_id=setup.setup_id,
                    signal_time_utc=setup.signal_time_utc,
                    symbol=norm_symbol,
                    timeframe=norm_tf,
                )

        raise SignalNotFoundError(
            f"Historical signal '{format_signal_id(target_setup_id)}' was not found in {norm_symbol} ({norm_tf})."
        )

    def get_signal_summary(self) -> Dict[str, Any]:
        """Lightweight counts & date coverage for Research Overview."""
        if not self.csv_path.exists():
            return {
                "available": False,
                "total_signals": 0,
                "buy_signals": 0,
                "sell_signals": 0,
                "first_signal_utc": None,
                "last_signal_utc": None,
                "verification_status": "UNVERIFIED",
            }
        idx = B6_SIGNAL_STORE.get_index(self.csv_path)
        setups = sorted(idx.setup_by_bar.values(), key=lambda s: s.setup_id)
        buys = sum(1 for s in setups if s.direction == "BUY")
        sells = sum(1 for s in setups if s.direction == "SELL")
        return {
            "available": True,
            "total_signals": len(setups),
            "buy_signals": buys,
            "sell_signals": sells,
            "first_signal_utc": setups[0].signal_time_utc if setups else None,
            "last_signal_utc": setups[-1].signal_time_utc if setups else None,
            "first_bar_utc": idx.source_info.first_bar_utc,
            "last_bar_utc": idx.source_info.last_bar_utc,
            "total_bars": idx.source_info.total_bars,
            "verification_status": "UNVERIFIED",
        }
