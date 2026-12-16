"""Pydantic v2 request and response schemas for Module B9.2 Assistant API."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class AssistantChatRequest(BaseModel):
    """Validated user prompt bound to an existing SQLite research conversation."""

    conversation_id: int = Field(..., ge=1, description="Existing B9.1 SQLite conversation ID.")
    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="User research question (1..4000 characters).",
    )
    signal_id: Optional[str] = Field(
        default=None,
        max_length=64,
        description="Optional explicit historical signal ID to ground (e.g. 'ST-0001').",
    )
    exit_profile: str = Field(
        default="scaled_33_33_34",
        max_length=40,
        description="Persisted Module B5 exit profile for performance evidence.",
    )

    @field_validator("message")
    @classmethod
    def _validate_message_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or whitespace only.")
        return cleaned

    @field_validator("signal_id")
    @classmethod
    def _clean_optional_signal_id(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class EvidenceMetadata(BaseModel):
    """Structured provenance record persisted alongside every assistant reply in SQLite."""

    grounded_at_utc: str
    model_used: str
    api_mode: Literal["interactions_stateless", "generate_content_stateless"]
    server_side_storage_disabled: bool = True
    data_feed_type: str = "HISTORICAL_STATIC_SNAPSHOT_NOT_LIVE"
    symbol: str = "COINBASE:BTCUSD"
    timeframe: str = "15m"
    latest_candle_utc: Optional[str] = None
    sources_consulted: List[str] = Field(default_factory=list)
    unavailable_sources: List[str] = Field(default_factory=list)
    signal_ids_referenced: List[str] = Field(default_factory=list)
    journal_entry_ids_referenced: List[int] = Field(default_factory=list)
    history_messages_sent: int = 0
    limitations: List[str] = Field(default_factory=list)


class AssistantChatResponse(BaseModel):
    """Grounded assistant response returned by POST /api/assistant/chat."""

    conversation_id: int
    user_message_id: int
    assistant_message_id: int
    reply: str
    created_at: str
    evidence_metadata: EvidenceMetadata


class AssistantHealthResponse(BaseModel):
    """Secret-free readiness report returned by GET /api/assistant/health."""

    status: Literal["ready", "degraded", "misconfigured"]
    gemini_configured: bool
    gemini_model: str
    preferred_api: str = "interactions (store=False)"
    sdk_available: bool
    research_data_ready: bool
    database_ready: bool
    timeout_seconds: float
    max_history_messages: int
    auth_scope_note: str
    detail: str
