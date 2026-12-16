"""Orchestration service for Module B9.2 Gemini Research Assistant.

Connects:
- Existing B9.1 ``ResearchDataService`` (signals, B5/B7 performance, B8.1 regimes, SQLite journal & conversations)
- Grounding builder (``assistant.grounding``)
- Stateless async ``GeminiResearchClient`` (official ``google-genai`` SDK with ``store=False``)
"""

from __future__ import annotations

import asyncio
from typing import Callable, Dict, List, Optional

from app.core.config import Settings, get_settings
from assistant.gemini_client import (
    GeminiConfigurationError,
    GeminiResearchClient,
    is_genai_sdk_available,
)
from assistant.grounding import build_grounded_evidence
from assistant.prompts import RESEARCH_ANALYST_SYSTEM_INSTRUCTION
from assistant.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantHealthResponse,
    EvidenceMetadata,
)
from research.data_service import ResearchDataService
from research.schemas import ConversationMessageCreate

AUTH_SCOPE_NOTE = (
    "Single-user local development mode: user authentication and multi-tenant conversation "
    "ownership checks are not enabled. Do not expose this API directly to untrusted networks."
)
MAX_HISTORY_MSG_CHARS = 1500


class AssistantService:
    """Grounded research assistant service reusing B9.1 persistence and repositories."""

    def __init__(
        self,
        *,
        research_service: ResearchDataService,
        settings: Optional[Settings] = None,
        gemini_client: Optional[GeminiResearchClient] = None,
    ) -> None:
        self.research = research_service
        self.settings = settings or get_settings()
        self.gemini = gemini_client or GeminiResearchClient(self.settings)

    def get_health(self) -> AssistantHealthResponse:
        sdk_ok = is_genai_sdk_available()
        key_ok = self.settings.is_gemini_configured

        db_ok = False
        try:
            self.research.journal.get_conversation_stats()
            db_ok = True
        except Exception:
            db_ok = False

        data_ok = False
        try:
            ov = self.research.get_overview()
            data_ok = any(src.available for src in ov.data_sources if src.module != "B9.1 SQLite")
        except Exception:
            data_ok = False

        if not sdk_ok or not key_ok:
            status_val = "misconfigured"
            detail = (
                "GEMINI_API_KEY is not configured in backend environment variables."
                if not key_ok
                else "google-genai SDK is unavailable in the backend Python environment."
            )
        elif not db_ok or not data_ok:
            status_val = "degraded"
            detail = "Gemini credentials are configured, but one or more local research data sources are unavailable."
        else:
            status_val = "ready"
            detail = "Gemini Research Assistant backend is configured and grounded in B9.1 research data."

        return AssistantHealthResponse(
            status=status_val,  # type: ignore[arg-type]
            gemini_configured=key_ok,
            gemini_model=self.settings.gemini_model,
            preferred_api="interactions (store=False)",
            sdk_available=sdk_ok,
            research_data_ready=data_ok,
            database_ready=db_ok,
            timeout_seconds=self.settings.gemini_timeout_seconds,
            max_history_messages=self.settings.assistant_max_history_messages,
            auth_scope_note=AUTH_SCOPE_NOTE,
            detail=detail,
        )

    async def chat(
        self,
        request: AssistantChatRequest,
        *,
        before_gemini: Optional[Callable[[], None]] = None,
    ) -> AssistantChatResponse:
        # 1. Fail fast if message exceeds runtime configured char limit
        if len(request.message) > self.settings.assistant_max_message_chars:
            raise ValueError(
                f"Message exceeds maximum allowed length of {self.settings.assistant_max_message_chars} characters."
            )

        # 2. Validate existing conversation in B9.1 SQLite (raises ResearchRecordNotFoundError -> 404)
        conversation = await asyncio.to_thread(
            self.research.get_conversation,
            request.conversation_id,
        )

        # 3. Fail fast before expensive grounding if Gemini client has no SDK mock and key is missing
        if self.gemini._sdk_client is None and not self.settings.is_gemini_configured:
            raise GeminiConfigurationError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in backend/.env to enable the assistant."
            )

        # 4. Enforce per-client rate limit after fast validation checks and before grounding / Gemini call
        if before_gemini is not None:
            before_gemini()

        # 4. Bounded conversation history window (prevents unbounded token growth)
        max_hist = self.settings.assistant_max_history_messages
        recent_messages = conversation.messages[-max_hist:] if max_hist > 0 else []
        bounded_history: List[Dict[str, str]] = [
            {
                "role": m.role,
                "content": m.content[:MAX_HISTORY_MSG_CHARS],
            }
            for m in recent_messages
            if m.role in ("user", "assistant")
        ]

        # 5. Retrieve strictly verified B9.1 research evidence (no fabricated data)
        grounded_block, raw_meta = await asyncio.to_thread(
            build_grounded_evidence,
            self.research,
            message=request.message,
            explicit_signal_id=request.signal_id,
            exit_profile=request.exit_profile,
        )

        # 6. Call Gemini asynchronously in stateless mode (store=False) with timeout
        gen_result = await self.gemini.generate_reply(
            system_instruction=RESEARCH_ANALYST_SYSTEM_INSTRUCTION,
            history=bounded_history,
            grounded_evidence=grounded_block,
            user_message=request.message,
        )

        evidence_meta = EvidenceMetadata(
            **raw_meta,
            model_used=gen_result.model_used,
            api_mode=gen_result.api_mode,
            server_side_storage_disabled=gen_result.server_side_storage_disabled,
            history_messages_sent=len(bounded_history),
        )

        # 7. Persist both user & assistant messages into existing B9.1 SQLite conversation_messages table
        def _persist_turn():
            user_msg = self.research.add_conversation_message(
                request.conversation_id,
                ConversationMessageCreate(
                    role="user",
                    content=request.message,
                    evidence_metadata=None,
                ),
            )
            assistant_msg = self.research.add_conversation_message(
                request.conversation_id,
                ConversationMessageCreate(
                    role="assistant",
                    content=gen_result.text,
                    evidence_metadata=evidence_meta.model_dump(),
                ),
            )
            return user_msg, assistant_msg

        user_msg, assistant_msg = await asyncio.to_thread(_persist_turn)

        return AssistantChatResponse(
            conversation_id=request.conversation_id,
            user_message_id=user_msg.id,
            assistant_message_id=assistant_msg.id,
            reply=assistant_msg.content,
            created_at=assistant_msg.created_at,
            evidence_metadata=evidence_meta,
        )
