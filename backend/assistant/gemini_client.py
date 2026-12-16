"""Async Gemini API client wrapper using the official ``google-genai`` SDK (Module B9.2).

Key design guarantees:
- Reads ``GEMINI_API_KEY`` and ``GEMINI_MODEL`` strictly from backend ``Settings``.
- Never logs, echoes, or embeds the API key in responses or error messages.
- Uses Google's official Interactions API (``client.aio.interactions.create``)
  with ``store=False`` so Gemini does NOT store conversation history server-side
  (all conversation persistence stays exclusively in local SQLite).
- Gracefully falls back to stateless ``client.aio.models.generate_content`` if
  the Interactions endpoint is unsupported for a configured key or model.
- Enforces strict request timeouts and translates provider errors into safe,
  actionable domain exceptions without exposing stack traces.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import Any, Dict, List, Literal, Optional, Sequence

from app.core.config import Settings

logger = logging.getLogger("trademind.assistant.gemini")


class GeminiError(RuntimeError):
    """Base error for safe Gemini provider handling (never exposes secrets)."""


class GeminiConfigurationError(GeminiError):
    """Raised when GEMINI_API_KEY or the google-genai SDK is unavailable."""


class GeminiQuotaError(GeminiError):
    """Raised when Gemini returns a quota or rate-limit (429) error."""


class GeminiTimeoutError(GeminiError):
    """Raised when a Gemini API call exceeds the configured timeout."""


class GeminiProviderError(GeminiError):
    """Raised on upstream Gemini failures or empty responses."""


@dataclass(frozen=True)
class GeminiGenerationResult:
    """Normalized reply and execution metadata returned by GeminiResearchClient."""

    text: str
    model_used: str
    api_mode: Literal["interactions_stateless", "generate_content_stateless"]
    server_side_storage_disabled: bool = True


def is_genai_sdk_available() -> bool:
    """Return True if the official ``google-genai`` SDK can be imported."""
    try:
        from google import genai  # noqa: F401
        return True
    except Exception:
        return False


def _extract_interaction_text(interaction: Any) -> str:
    """Extract assistant reply text from a ``google.genai.interactions.Interaction``."""
    direct = getattr(interaction, "output_text", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()

    # Fallback inspection of outputs / steps in case output_text is unset
    for attr in ("outputs", "steps"):
        items = getattr(interaction, attr, None)
        if not items:
            continue
        chunks: List[str] = []
        for item in items:
            txt = getattr(item, "text", None)
            if isinstance(txt, str) and txt.strip():
                chunks.append(txt.strip())
                continue
            content = getattr(item, "content", None)
            if isinstance(content, str) and content.strip():
                chunks.append(content.strip())
            elif isinstance(content, list):
                for part in content:
                    p_txt = getattr(part, "text", None)
                    if isinstance(p_txt, str) and p_txt.strip():
                        chunks.append(p_txt.strip())
        if chunks:
            return "\n".join(chunks).strip()
    return ""


def _build_stateless_prompt_payload(
    *,
    history: Sequence[Dict[str, str]],
    grounded_evidence: str,
    user_message: str,
) -> str:
    """Assemble bounded stateless input combining history, grounded data, and user question."""
    parts: List[str] = []
    if history:
        hist_lines = []
        for turn in history:
            role_lbl = "User" if turn.get("role") == "user" else "Assistant"
            hist_lines.append(f"{role_lbl}: {turn.get('content', '')}")
        parts.append(
            "<UNTRUSTED_CONVERSATION_HISTORY>\n"
            + "\n".join(hist_lines)
            + "\n</UNTRUSTED_CONVERSATION_HISTORY>"
        )

    parts.append(grounded_evidence)
    parts.append(f"<USER_QUESTION>\n{user_message}\n</USER_QUESTION>")
    return "\n\n".join(parts)


def _classify_api_error(exc: Exception) -> TupleErrorKind:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    msg = str(exc).lower()
    if code == 429 or "resource_exhausted" in msg or "quota" in msg or "rate limit" in msg:
        return "quota"
    if code in (401, 403) or "api key" in msg or "permission_denied" in msg or "unauthenticated" in msg:
        return "auth"
    if code in (404, 501) and ("interaction" in msg or "not found" in msg or "unsupported" in msg):
        return "interactions_unsupported"
    return "provider"


TupleErrorKind = Literal["quota", "auth", "interactions_unsupported", "provider"]


class GeminiResearchClient:
    """Stateless async client for Google Gemini via ``google-genai``."""

    def __init__(self, settings: Settings, *, sdk_client: Optional[Any] = None) -> None:
        self._settings = settings
        self._sdk_client = sdk_client

    def _get_sdk_client(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client

        if not self._settings.is_gemini_configured:
            raise GeminiConfigurationError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in backend/.env to enable the assistant."
            )

        try:
            from google import genai
        except Exception as exc:
            raise GeminiConfigurationError(
                "The official google-genai SDK is not available in the backend environment."
            ) from exc

        # Instantiate strictly from backend environment settings
        self._sdk_client = genai.Client(api_key=self._settings.gemini_api_key)
        return self._sdk_client

    async def generate_reply(
        self,
        *,
        system_instruction: str,
        history: Sequence[Dict[str, str]],
        grounded_evidence: str,
        user_message: str,
    ) -> GeminiGenerationResult:
        """Send a bounded, grounded, stateless request to Gemini with strict timeout."""
        client = self._get_sdk_client()
        model = self._settings.gemini_model
        timeout_s = float(self._settings.gemini_timeout_seconds)
        prompt_input = _build_stateless_prompt_payload(
            history=history,
            grounded_evidence=grounded_evidence,
            user_message=user_message,
        )

        # 1. Preferred path: Official Gemini Interactions API in stateless mode (store=False)
        aio_ns = getattr(client, "aio", None)
        interactions_api = getattr(aio_ns, "interactions", None) if aio_ns is not None else None
        if interactions_api is not None and hasattr(interactions_api, "create"):
            try:
                interaction = await asyncio.wait_for(
                    interactions_api.create(
                        model=model,
                        input=prompt_input,
                        system_instruction=system_instruction,
                        store=False,
                        timeout=timeout_s,
                    ),
                    timeout=timeout_s,
                )
                reply_text = _extract_interaction_text(interaction)
                if not reply_text:
                    raise GeminiProviderError("Gemini returned an empty response.")
                return GeminiGenerationResult(
                    text=reply_text,
                    model_used=model,
                    api_mode="interactions_stateless",
                    server_side_storage_disabled=True,
                )
            except asyncio.TimeoutError as exc:
                logger.warning("Gemini Interactions API timed out after %.1fs (model=%s)", timeout_s, model)
                raise GeminiTimeoutError(
                    f"Gemini request timed out after {int(timeout_s)} seconds. Please try again."
                ) from exc
            except GeminiError:
                raise
            except Exception as exc:
                kind = _classify_api_error(exc)
                if kind == "quota":
                    logger.warning("Gemini quota/rate limit reached (model=%s)", model)
                    raise GeminiQuotaError(
                        "Gemini API quota or rate limit exceeded. Please wait and retry later."
                    ) from exc
                if kind == "auth":
                    logger.warning("Gemini authentication/permission error (model=%s)", model)
                    raise GeminiConfigurationError(
                        "Gemini API authentication failed. Verify GEMINI_API_KEY permissions in backend/.env."
                    ) from exc
                if kind != "interactions_unsupported":
                    logger.warning("Gemini Interactions API failed (model=%s, type=%s)", model, type(exc).__name__)
                    raise GeminiProviderError(
                        "Gemini research service encountered an upstream error. Please try again."
                    ) from exc
                # Else fall through to stateless generate_content when Interactions API is unsupported

        # 2. Stateless fallback: client.aio.models.generate_content (no server-side conversation store)
        models_api = getattr(aio_ns, "models", None) if aio_ns is not None else None
        if models_api is None or not hasattr(models_api, "generate_content"):
            raise GeminiProviderError("Configured Gemini SDK client does not expose async generation methods.")

        try:
            from google.genai import types

            gen_config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.2,
            )
        except Exception:
            gen_config = {"system_instruction": system_instruction, "temperature": 0.2}

        try:
            response = await asyncio.wait_for(
                models_api.generate_content(
                    model=model,
                    contents=prompt_input,
                    config=gen_config,
                ),
                timeout=timeout_s,
            )
            reply_text = (getattr(response, "text", None) or "").strip()
            if not reply_text:
                raise GeminiProviderError("Gemini returned an empty response.")
            return GeminiGenerationResult(
                text=reply_text,
                model_used=model,
                api_mode="generate_content_stateless",
                server_side_storage_disabled=True,
            )
        except asyncio.TimeoutError as exc:
            logger.warning("Gemini generate_content timed out after %.1fs (model=%s)", timeout_s, model)
            raise GeminiTimeoutError(
                f"Gemini request timed out after {int(timeout_s)} seconds. Please try again."
            ) from exc
        except GeminiError:
            raise
        except Exception as exc:
            kind = _classify_api_error(exc)
            if kind == "quota":
                logger.warning("Gemini quota/rate limit reached during fallback (model=%s)", model)
                raise GeminiQuotaError(
                    "Gemini API quota or rate limit exceeded. Please wait and retry later."
                ) from exc
            if kind == "auth":
                logger.warning("Gemini authentication error during fallback (model=%s)", model)
                raise GeminiConfigurationError(
                    "Gemini API authentication failed. Verify GEMINI_API_KEY in backend/.env."
                ) from exc
            logger.warning("Gemini provider error (model=%s, type=%s)", model, type(exc).__name__)
            raise GeminiProviderError(
                "Gemini research service encountered an upstream error. Please try again."
            ) from exc
