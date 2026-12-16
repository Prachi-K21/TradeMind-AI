"""FastAPI router for Module B9.1 Research Data Layer (/api/research/*)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.services.historical_signal_service import (
    DEFAULT_COINBASE_CSV,
    InvalidHistoricalQueryError,
    MissingHistoricalDatasetError,
)
from ml.regime.persistence import DEFAULT_MODELS_DIR
from research.data_service import ResearchDataService, get_research_service
from research.journal_repository import ResearchRecordNotFoundError
from research.performance_repository import (
    DEFAULT_B5_DIR,
    InvalidPerformanceQueryError,
    MissingB5ArtifactError,
)
from research.schemas import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationMessageCreate,
    ConversationMessageResponse,
    JournalDeleteResponse,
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
from research.signal_repository import SignalNotFoundError

router = APIRouter(prefix="/api/research", tags=["Research Data Layer (B9.1)"])


def get_research_csv_path() -> Path:
    """Indirection hook enabling clean monkeypatching in tests."""
    return DEFAULT_COINBASE_CSV


def get_research_b5_dir() -> Path:
    """Indirection hook enabling isolated B5 artifacts in tests."""
    return DEFAULT_B5_DIR


def get_research_models_dir() -> Path:
    """Indirection hook enabling isolated B8.1 model directories in tests."""
    return DEFAULT_MODELS_DIR


def get_research_db_path() -> Optional[Path]:
    """Indirection hook enabling isolated SQLite databases in tests (None -> DATABASE_URL)."""
    return None


def _build_service() -> ResearchDataService:
    return get_research_service(
        csv_path=get_research_csv_path(),
        b5_dir=get_research_b5_dir(),
        models_dir=get_research_models_dir(),
        db_path=get_research_db_path(),
    )


def _handle_errors(fn):
    try:
        return fn()
    except (InvalidHistoricalQueryError, InvalidPerformanceQueryError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (SignalNotFoundError, ResearchRecordNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (MissingHistoricalDatasetError, MissingB5ArtifactError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Research Overview, Signals, Performance, Regimes, Context
# ---------------------------------------------------------------------------


@router.get(
    "/overview",
    response_model=ResearchOverviewResponse,
    summary="Unified Module B9.1 Research Data Layer overview and source health",
)
def read_research_overview() -> ResearchOverviewResponse:
    return _handle_errors(lambda: _build_service().get_overview())


@router.get(
    "/signals",
    response_model=SignalListResponse,
    summary="Paginated historical SmartTrend v1.2 signals (Module B6 reuse)",
)
def read_research_signals(
    symbol: str = Query(default="COINBASE:BTCUSD"),
    timeframe: str = Query(default="15m"),
    direction: Optional[str] = Query(default=None, description="Filter by BUY or SELL."),
    start_utc: Optional[str] = Query(default=None, description="Inclusive UTC ISO-8601 start."),
    end_utc: Optional[str] = Query(default=None, description="Inclusive UTC ISO-8601 end."),
    search: Optional[str] = Query(default=None, description="Substring filter on signal_id or timestamp."),
    order: str = Query(default="desc", description="Sort order: desc or asc."),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> SignalListResponse:
    return _handle_errors(
        lambda: _build_service().list_signals(
            symbol=symbol,
            timeframe=timeframe,
            direction=direction,
            start_utc=start_utc,
            end_utc=end_utc,
            search=search,
            order=order,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/signals/{signal_id}",
    response_model=ResearchSignalRecord,
    summary="Retrieve a single historical signal by canonical ID (e.g. ST-0001)",
)
def read_research_signal_by_id(
    signal_id: str,
    symbol: str = Query(default="COINBASE:BTCUSD"),
    timeframe: str = Query(default="15m"),
) -> ResearchSignalRecord:
    return _handle_errors(
        lambda: _build_service().get_signal(signal_id, symbol=symbol, timeframe=timeframe)
    )


@router.get(
    "/performance",
    response_model=ResearchPerformanceResponse,
    summary="Authoritative persisted B5 performance, B7 diagnostics, and B8.1 regime attribution",
)
def read_research_performance(
    exit_profile: str = Query(default="scaled_33_33_34"),
    include_diagnostics: bool = Query(default=True),
    include_regime_attribution: bool = Query(default=True),
) -> ResearchPerformanceResponse:
    return _handle_errors(
        lambda: _build_service().get_performance(
            exit_profile=exit_profile,
            include_diagnostics=include_diagnostics,
            include_regime_attribution=include_regime_attribution,
        )
    )


@router.get(
    "/regimes/current",
    response_model=ResearchRegimeSnapshot,
    summary="Current completed-candle B8.1 market regime (zero fallback to legacy B8)",
)
def read_research_current_regime(
    symbol: str = Query(default="COINBASE:BTCUSD"),
    timeframe: str = Query(default="15m"),
) -> ResearchRegimeSnapshot:
    return _handle_errors(
        lambda: _build_service().get_current_regime(symbol=symbol, timeframe=timeframe)
    )


@router.get(
    "/context/{signal_id}",
    response_model=ResearchContextResponse,
    summary="Build unified provenance-tagged research context for a historical signal",
)
def read_research_signal_context(
    signal_id: str,
    symbol: str = Query(default="COINBASE:BTCUSD"),
    timeframe: str = Query(default="15m"),
    exit_profile: str = Query(default="scaled_33_33_34"),
) -> ResearchContextResponse:
    return _handle_errors(
        lambda: _build_service().build_research_context(
            signal_id,
            symbol=symbol,
            timeframe=timeframe,
            exit_profile=exit_profile,
        )
    )


# ---------------------------------------------------------------------------
# SQLite Research Journal CRUD
# ---------------------------------------------------------------------------


@router.post(
    "/journal",
    response_model=JournalEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new SQLite research journal entry",
)
def create_research_journal_entry(payload: JournalEntryCreate) -> JournalEntryResponse:
    return _handle_errors(lambda: _build_service().create_journal_entry(payload))


@router.get(
    "/journal",
    response_model=JournalListResponse,
    summary="List and filter persisted research journal entries",
)
def list_research_journal_entries(
    signal_id: Optional[str] = Query(default=None),
    symbol: Optional[str] = Query(default=None),
    direction: Optional[str] = Query(default=None),
    tag: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> JournalListResponse:
    return _handle_errors(
        lambda: _build_service().list_journal_entries(
            signal_id=signal_id,
            symbol=symbol,
            direction=direction,
            tag=tag,
            search=search,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/journal/{entry_id}",
    response_model=JournalEntryResponse,
    summary="Retrieve a single research journal entry by ID",
)
def get_research_journal_entry(entry_id: int) -> JournalEntryResponse:
    return _handle_errors(lambda: _build_service().get_journal_entry(entry_id))


@router.put(
    "/journal/{entry_id}",
    response_model=JournalEntryResponse,
    summary="Update an existing research journal entry",
)
def update_research_journal_entry(
    entry_id: int,
    payload: JournalEntryUpdate,
) -> JournalEntryResponse:
    return _handle_errors(lambda: _build_service().update_journal_entry(entry_id, payload))


@router.delete(
    "/journal/{entry_id}",
    response_model=JournalDeleteResponse,
    summary="Delete a research journal entry by ID",
)
def delete_research_journal_entry(entry_id: int) -> JournalDeleteResponse:
    def _delete() -> JournalDeleteResponse:
        _build_service().delete_journal_entry(entry_id)
        return JournalDeleteResponse(deleted=True, id=entry_id)

    return _handle_errors(_delete)


# ---------------------------------------------------------------------------
# SQLite Conversations & Messages (Foundation for B9.2)
# ---------------------------------------------------------------------------


@router.post(
    "/conversations",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new persisted research conversation thread",
)
def create_research_conversation(payload: ConversationCreate) -> ConversationDetailResponse:
    return _handle_errors(lambda: _build_service().create_conversation(payload))


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="List persisted research conversations with pagination",
)
def list_research_conversations(
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ConversationListResponse:
    return _handle_errors(lambda: _build_service().list_conversations(limit=limit, offset=offset))


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Retrieve a research conversation and all ordered messages",
)
def get_research_conversation(conversation_id: int) -> ConversationDetailResponse:
    return _handle_errors(lambda: _build_service().get_conversation(conversation_id))


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Append a persisted message with optional evidence_metadata to a conversation",
)
def append_research_conversation_message(
    conversation_id: int,
    payload: ConversationMessageCreate,
) -> ConversationMessageResponse:
    return _handle_errors(
        lambda: _build_service().add_conversation_message(conversation_id, payload)
    )
