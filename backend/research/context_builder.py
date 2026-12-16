"""Unified Research Context Builder for future Gemini AI grounding (Module B9.1).

Combines strictly traceable, non-fabricated context for a given ``signal_id``:
- Historical signal & causal indicators (Module B6)
- Contemporaneous completed-candle B8.1 market regime (strictly zero future data)
- Authoritative B5 backtest evidence (baseline cost-adjusted + zero-cost where persisted)
- Linked user research journal entries (SQLite)
- Explicit cross-source alignment verification, provenance, and limitations
"""

from __future__ import annotations

from typing import Any, Dict, List

from research.database import utc_now_iso
from research.journal_repository import JournalRepository
from research.performance_repository import MissingB5ArtifactError, PerformanceRepository
from research.regime_repository import RegimeRepository
from research.schemas import DataProvenance, ResearchContextResponse
from research.signal_repository import SignalRepository


class ResearchContextBuilder:
    """Assembles structured, provenance-tagged research context for a historical signal."""

    def __init__(
        self,
        *,
        signal_repo: SignalRepository,
        performance_repo: PerformanceRepository,
        regime_repo: RegimeRepository,
        journal_repo: JournalRepository,
    ) -> None:
        self.signal_repo = signal_repo
        self.performance_repo = performance_repo
        self.regime_repo = regime_repo
        self.journal_repo = journal_repo

    def build_research_context(
        self,
        signal_id: str,
        *,
        symbol: str = "COINBASE:BTCUSD",
        timeframe: str = "15m",
        exit_profile: str = "scaled_33_33_34",
    ) -> ResearchContextResponse:
        # 1. Historical signal + causal indicators (Module B6)
        signal = self.signal_repo.get_signal_by_id(signal_id, symbol=symbol, timeframe=timeframe)

        indicators: Dict[str, Any] = {
            "timestamp_utc": signal.timestamp_utc,
            "bar_index": signal.bar_index,
            "rsi_14": signal.rsi_14,
            "macd_line": signal.macd_line,
            "macd_signal": signal.macd_signal,
            "macd_hist": signal.macd_hist,
            "macd_status": signal.macd_status,
            "atr_14": signal.atr_14,
            "trend_15m": signal.trend_15m,
            "trend_1h": signal.trend_1h,
            "trend_4h": signal.trend_4h,
            "causality_guarantee": "Computed strictly from completed candles up to signal timestamp (zero future data).",
        }

        # 2. Strictly contemporaneous completed-candle B8.1 regime at signal.bar_index
        if signal.bar_index is not None:
            regime = self.regime_repo.get_regime_at_bar(
                signal.bar_index,
                symbol=signal.symbol,
                timeframe=signal.timeframe,
            )
        else:
            regime = self.regime_repo.get_current_regime(symbol=signal.symbol, timeframe=signal.timeframe)

        # 3. Authoritative B5 backtest evidence (never recalculated or overwritten)
        provenance_list: List[DataProvenance] = [signal.provenance]
        if regime.provenance is not None:
            provenance_list.append(regime.provenance)

        alignment_notes: List[str] = []
        alignment_ok = True

        if regime.available:
            if regime.symbol != signal.symbol or regime.timeframe != signal.timeframe:
                alignment_ok = False
                alignment_notes.append(
                    f"Regime feed ({regime.symbol} {regime.timeframe}) differs from signal feed ({signal.symbol} {signal.timeframe})."
                )
            elif regime.candle_time_utc != signal.timestamp_utc:
                alignment_ok = False
                alignment_notes.append(
                    f"Regime timestamp ({regime.candle_time_utc}) does not match signal timestamp ({signal.timestamp_utc})."
                )
            else:
                alignment_notes.append(
                    f"Signal and B8.1 regime align identically on {signal.symbol} ({signal.timeframe}) at {signal.timestamp_utc}."
                )
        else:
            alignment_notes.append(
                f"B8.1 market regime unavailable for this signal: {regime.unavailability_reason}"
            )

        backtest_evidence: Dict[str, Any]
        try:
            perf = self.performance_repo.get_performance(
                exit_profile=exit_profile,
                include_diagnostics=False,
                include_regime_attribution=True,
            )
            provenance_list.append(perf.provenance)
            if perf.symbol != signal.symbol or perf.timeframe != signal.timeframe:
                alignment_ok = False
                alignment_notes.append(
                    f"Backtest evidence feed ({perf.symbol} {perf.timeframe}) differs from signal feed ({signal.symbol} {signal.timeframe})."
                )
            else:
                alignment_notes.append(
                    f"B5 backtest evidence matches {perf.symbol} ({perf.timeframe}) full-history aggregate scope."
                )

            direction_key = "buy_only" if signal.direction == "BUY" else "sell_only"
            backtest_evidence = {
                "available": True,
                "exit_profile": perf.exit_profile,
                "scope_disclosure": (
                    "Full-history aggregate Module B5 strategy metrics across the Coinbase 2025–2026 dataset "
                    "(contextual strategy evidence, NOT single-signal realized trade P&L)."
                ),
                "matching_direction_baseline_cost_adjusted": getattr(
                    perf.baseline_cost_adjusted, direction_key
                ).model_dump(),
                "combined_baseline_cost_adjusted": perf.baseline_cost_adjusted.combined.model_dump(),
                "matching_direction_zero_cost": (
                    getattr(perf.zero_cost, direction_key).model_dump() if perf.zero_cost else None
                ),
                "combined_zero_cost": perf.zero_cost.combined.model_dump() if perf.zero_cost else None,
                "b8_1_regime_attribution": perf.b8_1_regime_attribution,
            }
        except MissingB5ArtifactError as exc:
            backtest_evidence = {
                "available": False,
                "unavailability_reason": str(exc),
            }
            alignment_notes.append(f"B5 backtest evidence unavailable: {exc}")

        # 4. Linked user research journal entries (exact canonical signal_id match)
        journal_page = self.journal_repo.list_journal_entries(
            signal_id=signal.signal_id,
            limit=20,
            offset=0,
        )

        limitations = [
            "Historical candles are Coinbase spot BTC-USD (COINBASE:BTC-USD), not TradingView composite CRYPTO:BTCUSD.",
            "SmartTrend v1.2 Python signal parity against TradingView remains UNVERIFIED.",
            "B8.1 K-Means regime classification is descriptive contemporaneous clustering only — NOT a predictive trading signal.",
            "Aggregate B5 backtest metrics reflect negative cost-adjusted full-history performance and do not imply future profitability.",
            "This structured research context is prepared for educational/research analysis (B9.2 Gemini grounding), not automated trading.",
        ]

        return ResearchContextResponse(
            built_at_utc=utc_now_iso(),
            signal_id=signal.signal_id,
            symbol=signal.symbol,
            data_source=signal.data_source,
            timeframe=signal.timeframe,
            cross_source_alignment_verified=alignment_ok,
            cross_source_alignment_notes=alignment_notes,
            signal=signal,
            indicators=indicators,
            associated_market_regime=regime,
            backtest_evidence=backtest_evidence,
            related_journal_entries=journal_page.items,
            provenance=provenance_list,
            limitations=limitations,
            gemini_context_ready=True,
        )
