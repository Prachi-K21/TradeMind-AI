"""Unified Research Data Layer facade orchestrating repositories and overview (Module B9.1)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.historical_signal_service import DEFAULT_COINBASE_CSV
from ml.regime.persistence import DEFAULT_MODELS_DIR, LATEST_MODEL_FILENAME
from research.context_builder import ResearchContextBuilder
from research.database import ResearchDatabase, utc_now_iso
from research.journal_repository import JournalRepository
from research.performance_repository import (
    DEFAULT_B5_DIR,
    MissingB5ArtifactError,
    PerformanceRepository,
)
from research.regime_repository import RegimeRepository
from research.schemas import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationMessageCreate,
    ConversationMessageResponse,
    DataSourceStatus,
    JournalEntryCreate,
    JournalEntryResponse,
    JournalEntryUpdate,
    JournalListResponse,
    ResearchContextResponse,
    ResearchOverviewResponse,
    ResearchPerformanceResponse,
    ResearchRegimeSnapshot,
    ResearchSignalRecord,
    SignalListResponse,
)
from research.signal_repository import SignalRepository


class ResearchDataService:
    """Facade providing validated, traceable research data across B5, B6, B7, B8.1, and SQLite."""

    def __init__(
        self,
        *,
        csv_path: Path = DEFAULT_COINBASE_CSV,
        b5_dir: Path = DEFAULT_B5_DIR,
        models_dir: Path = DEFAULT_MODELS_DIR,
        db_path: Optional[Path] = None,
    ) -> None:
        self.csv_path = csv_path
        self.b5_dir = b5_dir
        self.models_dir = models_dir
        self.db = ResearchDatabase(db_path=db_path)

        self.signals = SignalRepository(csv_path=csv_path)
        self.performance = PerformanceRepository(
            b5_dir=b5_dir,
            csv_path=csv_path,
            models_dir=models_dir,
        )
        self.regimes = RegimeRepository(csv_path=csv_path, models_dir=models_dir)
        self.journal = JournalRepository(db=self.db)
        self.context_builder = ResearchContextBuilder(
            signal_repo=self.signals,
            performance_repo=self.performance,
            regime_repo=self.regimes,
            journal_repo=self.journal,
        )

    # ------------------------------------------------------------------
    # Overview
    # ------------------------------------------------------------------

    def get_overview(self) -> ResearchOverviewResponse:
        sig_summary = self.signals.get_signal_summary()
        current_regime = self.regimes.get_current_regime()
        journal_stats = self.journal.get_journal_stats()
        conv_stats = self.journal.get_conversation_stats()

        perf_headline: Optional[Dict[str, Any]] = None
        b5_available = False
        b5_path = self.b5_dir / "smarttrend_backtest_scaled_33_33_34.json"
        try:
            perf = self.performance.get_performance(
                exit_profile="scaled_33_33_34",
                include_diagnostics=False,
                include_regime_attribution=False,
            )
            b5_available = True
            perf_headline = {
                "exit_profile": perf.exit_profile,
                "cost_regime": "baseline_cost_adjusted",
                "evaluation_scope": "full_history",
                "combined_net_return_pct": perf.baseline_cost_adjusted.combined.net_return_pct,
                "combined_profit_factor": perf.baseline_cost_adjusted.combined.profit_factor,
                "combined_max_drawdown_pct": perf.baseline_cost_adjusted.combined.max_drawdown_pct,
                "combined_trades": perf.baseline_cost_adjusted.combined.trades_executed,
                "buy_only_net_return_pct": perf.baseline_cost_adjusted.buy_only.net_return_pct,
                "sell_only_net_return_pct": perf.baseline_cost_adjusted.sell_only.net_return_pct,
                "zero_cost_combined_net_return_pct": (
                    perf.zero_cost.combined.net_return_pct if perf.zero_cost else None
                ),
            }
        except MissingB5ArtifactError:
            b5_available = False

        sources: List[DataSourceStatus] = [
            DataSourceStatus(
                module="B1 / B6",
                name="Coinbase BTC-USD 15m Historical Candles & SmartTrend Signals",
                available=self.csv_path.exists(),
                source_path=self.csv_path.name,
                detail=(
                    f"{sig_summary['total_signals']} replayed signals ({sig_summary['buy_signals']} BUY / {sig_summary['sell_signals']} SELL), UNVERIFIED parity."
                    if sig_summary["available"]
                    else "Historical CSV dataset missing."
                ),
            ),
            DataSourceStatus(
                module="B5 / B7",
                name="Authoritative Corrected Backtest Artifacts & Diagnostics",
                available=b5_available,
                source_path=b5_path.name if b5_available else None,
                detail=(
                    "Persisted B5 independent BUY/SELL/Combined JSON artifacts loaded read-only."
                    if b5_available
                    else "Persisted B5 JSON artifacts unavailable."
                ),
            ),
            DataSourceStatus(
                module="B8.1",
                name="ML Market Regime Detection Model (v8_1)",
                available=current_regime.available,
                source_path=LATEST_MODEL_FILENAME if current_regime.available else None,
                detail=(
                    f"B8.1 K={current_regime.n_clusters} active ({current_regime.label}). Legacy B8 fallback disabled."
                    if current_regime.available
                    else (current_regime.unavailability_reason or "B8.1 artifact unavailable.")
                ),
            ),
            DataSourceStatus(
                module="B9.1 SQLite",
                name="Research Journal & Conversation Persistence",
                available=self.db.db_path.exists(),
                source_path=self.db.db_path.name,
                detail=(
                    f"{journal_stats['total_entries']} journal entries, "
                    f"{conv_stats['total_conversations']} conversations, "
                    f"{conv_stats['total_messages']} messages."
                ),
            ),
        ]

        limitations = [
            "Coinbase spot BTC-USD (COINBASE:BTC-USD) 15m feed is used; TradingView CRYPTO:BTCUSD parity remains UNVERIFIED.",
            "B8.1 unsupervised market regimes describe completed-candle states only and are NOT predictive trading signals.",
            "Historical B5 backtests show negative cost-adjusted returns; this workspace is strictly a research and educational tool.",
            "Interactive Gemini AI chat (Module B9.2) runs in the AI Research Assistant (/ai-assistant) grounded in this historical research data layer.",
        ]

        return ResearchOverviewResponse(
            generated_at_utc=utc_now_iso(),
            symbol="COINBASE:BTCUSD",
            data_source="COINBASE:BTC-USD",
            timeframe="15m",
            data_sources=sources,
            signal_summary=sig_summary,
            performance_headline=perf_headline,
            current_regime=current_regime,
            journal_stats=journal_stats,
            conversation_stats=conv_stats,
            limitations=limitations,
        )

    # ------------------------------------------------------------------
    # Delegated Repository Methods
    # ------------------------------------------------------------------

    def list_signals(self, **kwargs: Any) -> SignalListResponse:
        return self.signals.list_signals(**kwargs)

    def get_signal(self, signal_id: str, *, symbol: str = "COINBASE:BTCUSD", timeframe: str = "15m") -> ResearchSignalRecord:
        return self.signals.get_signal_by_id(signal_id, symbol=symbol, timeframe=timeframe)

    def get_performance(
        self,
        *,
        exit_profile: str = "scaled_33_33_34",
        include_diagnostics: bool = True,
        include_regime_attribution: bool = True,
    ) -> ResearchPerformanceResponse:
        return self.performance.get_performance(
            exit_profile=exit_profile,
            include_diagnostics=include_diagnostics,
            include_regime_attribution=include_regime_attribution,
        )

    def get_current_regime(
        self,
        *,
        symbol: str = "COINBASE:BTCUSD",
        timeframe: str = "15m",
    ) -> ResearchRegimeSnapshot:
        return self.regimes.get_current_regime(symbol=symbol, timeframe=timeframe)

    def build_research_context(
        self,
        signal_id: str,
        *,
        symbol: str = "COINBASE:BTCUSD",
        timeframe: str = "15m",
        exit_profile: str = "scaled_33_33_34",
    ) -> ResearchContextResponse:
        return self.context_builder.build_research_context(
            signal_id,
            symbol=symbol,
            timeframe=timeframe,
            exit_profile=exit_profile,
        )

    # Journal & Conversation CRUD
    def create_journal_entry(self, payload: JournalEntryCreate) -> JournalEntryResponse:
        return self.journal.create_journal_entry(payload)

    def list_journal_entries(self, **kwargs: Any) -> JournalListResponse:
        return self.journal.list_journal_entries(**kwargs)

    def get_journal_entry(self, entry_id: int) -> JournalEntryResponse:
        return self.journal.get_journal_entry(entry_id)

    def update_journal_entry(self, entry_id: int, payload: JournalEntryUpdate) -> JournalEntryResponse:
        return self.journal.update_journal_entry(entry_id, payload)

    def delete_journal_entry(self, entry_id: int) -> bool:
        return self.journal.delete_journal_entry(entry_id)

    def create_conversation(self, payload: ConversationCreate) -> ConversationDetailResponse:
        return self.journal.create_conversation(payload)

    def add_conversation_message(
        self, conversation_id: int, payload: ConversationMessageCreate
    ) -> ConversationMessageResponse:
        return self.journal.add_conversation_message(conversation_id, payload)

    def list_conversations(self, *, limit: int = 25, offset: int = 0) -> ConversationListResponse:
        return self.journal.list_conversations(limit=limit, offset=offset)

    def get_conversation(self, conversation_id: int) -> ConversationDetailResponse:
        return self.journal.get_conversation(conversation_id)


def get_research_service(
    *,
    csv_path: Path = DEFAULT_COINBASE_CSV,
    b5_dir: Path = DEFAULT_B5_DIR,
    models_dir: Path = DEFAULT_MODELS_DIR,
    db_path: Optional[Path] = None,
) -> ResearchDataService:
    """Construct a ``ResearchDataService`` bound to explicit or default paths."""
    return ResearchDataService(
        csv_path=csv_path,
        b5_dir=b5_dir,
        models_dir=models_dir,
        db_path=db_path,
    )
