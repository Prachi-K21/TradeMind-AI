"""Research context grounding builder reusing Module B9.1 ResearchDataService.

Retrieves strictly verified, provenance-tagged evidence from existing B5, B6, B7,
B8.1, and SQLite journal repositories without duplicating calculations or inventing
missing values.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from app.services.historical_signal_service import (
    InvalidHistoricalQueryError,
    MissingHistoricalDatasetError,
)
from research.data_service import ResearchDataService
from research.database import utc_now_iso
from research.performance_repository import InvalidPerformanceQueryError, MissingB5ArtifactError
from research.signal_repository import SignalNotFoundError, format_signal_id, parse_signal_id

SIGNAL_MENTION_RE = re.compile(r"\bST-(\d{1,6})\b", re.IGNORECASE)
MAX_SIGNALS_IN_CONTEXT = 3
MAX_JOURNAL_ENTRIES_IN_CONTEXT = 5
MAX_JOURNAL_CONTENT_CHARS = 600

PERF_KEYWORDS = (
    "performance",
    "backtest",
    "return",
    "profit",
    "loss",
    "drawdown",
    "win rate",
    "fee",
    "slippage",
    "cost",
    "buy",
    "sell",
    "monthly",
    "yearly",
    "outlier",
    "stability",
    "diagnostic",
    "weakness",
    "strength",
    "b5",
    "b7",
)
DIAGNOSTIC_KEYWORDS = (
    "monthly",
    "yearly",
    "sensitivity",
    "outlier",
    "stability",
    "diagnostic",
    "b7",
)
REGIME_KEYWORDS = (
    "regime",
    "cluster",
    "volatility",
    "trend",
    "sideways",
    "bullish",
    "bearish",
    "market condition",
    "b8",
    "kmeans",
)
JOURNAL_KEYWORDS = (
    "journal",
    "note",
    "notes",
    "observation",
    "log",
    "wrote",
    "recorded",
)
SIGNAL_KEYWORDS = (
    "signal",
    "latest",
    "recent",
    "setup",
    "entry",
    "stop",
    "target",
    "t1",
    "t2",
    "t3",
    "rsi",
    "macd",
    "atr",
    "buy",
    "sell",
)


def _extract_requested_signal_ids(message: str, explicit_signal_id: Optional[str]) -> List[str]:
    found: List[str] = []
    seen = set()

    if explicit_signal_id:
        canonical = format_signal_id(parse_signal_id(explicit_signal_id))
        found.append(canonical)
        seen.add(canonical)

    for match in SIGNAL_MENTION_RE.finditer(message or ""):
        num = int(match.group(1))
        if num > 0:
            canonical = format_signal_id(num)
            if canonical not in seen:
                found.append(canonical)
                seen.add(canonical)
                if len(found) >= MAX_SIGNALS_IN_CONTEXT:
                    break
    return found


def _has_any(text_lower: str, keywords: Tuple[str, ...]) -> bool:
    return any(kw in text_lower for kw in keywords)


def build_grounded_evidence(
    research_service: ResearchDataService,
    *,
    message: str,
    explicit_signal_id: Optional[str] = None,
    exit_profile: str = "scaled_33_33_34",
) -> Tuple[str, Dict[str, Any]]:
    """Retrieve verifiable B9.1 evidence for ``message`` without fabricating missing data.

    Returns ``(grounded_xml_block, metadata_fields_dict)``.
    """
    msg_lower = (message or "").lower()
    requested_signals = _extract_requested_signal_ids(message, explicit_signal_id)

    sources_consulted: List[str] = []
    unavailable_sources: List[str] = []
    signal_ids_referenced: List[str] = []
    journal_ids_referenced: List[int] = []
    latest_candle_utc: Optional[str] = None

    evidence_payload: Dict[str, Any] = {
        "grounded_at_utc": utc_now_iso(),
        "data_feed_type": "HISTORICAL_STATIC_SNAPSHOT_NOT_LIVE",
        "symbol": "COINBASE:BTCUSD",
        "data_source": "COINBASE:BTC-USD",
        "timeframe": "15m",
        "tradingview_parity_status": "UNVERIFIED",
    }

    # 1. Baseline overview (always attempted so general questions stay grounded)
    try:
        overview = research_service.get_overview()
        sig_sum = overview.signal_summary or {}
        latest_candle_utc = (
            overview.current_regime.candle_time_utc
            or sig_sum.get("last_bar_utc")
        )
        evidence_payload["dataset_overview"] = {
            "latest_candle_utc": latest_candle_utc,
            "signal_summary": sig_sum,
            "performance_headline": overview.performance_headline,
            "journal_stats": overview.journal_stats,
        }
        sources_consulted.append("B9.1 Research Overview")
    except Exception:
        unavailable_sources.append("B9.1 Research Overview (unavailable)")

    # 2. Explicit or mentioned historical signal context(s) via B6 + B8.1 + B5 Context Builder
    signal_contexts: List[Dict[str, Any]] = []
    missing_signal_ids: List[str] = []
    for sig_id in requested_signals:
        try:
            ctx = research_service.build_research_context(
                sig_id,
                exit_profile=exit_profile,
            )
            signal_ids_referenced.append(ctx.signal_id)
            if ctx.associated_market_regime.available and not latest_candle_utc:
                latest_candle_utc = ctx.associated_market_regime.candle_time_utc
            signal_contexts.append(
                {
                    "signal_id": ctx.signal_id,
                    "signal": ctx.signal.model_dump(exclude={"provenance"}),
                    "indicators": ctx.indicators,
                    "associated_market_regime": ctx.associated_market_regime.model_dump(
                        exclude={"provenance", "training_metadata"}
                    ),
                    "cross_source_alignment_verified": ctx.cross_source_alignment_verified,
                    "related_journal_entry_ids": [e.id for e in ctx.related_journal_entries],
                }
            )
            for entry in ctx.related_journal_entries:
                if entry.id not in journal_ids_referenced:
                    journal_ids_referenced.append(entry.id)
            if "B6 Historical Signal Context" not in sources_consulted:
                sources_consulted.append("B6 Historical Signal Context")
        except SignalNotFoundError:
            missing_signal_ids.append(sig_id)
        except MissingHistoricalDatasetError:
            if "B6 Historical Signals (dataset CSV unavailable)" not in unavailable_sources:
                unavailable_sources.append("B6 Historical Signals (dataset CSV unavailable)")

    if signal_contexts:
        evidence_payload["requested_signal_contexts"] = signal_contexts
    if missing_signal_ids:
        evidence_payload["missing_requested_signal_ids"] = missing_signal_ids
        unavailable_sources.append(f"Requested signal(s) not found: {', '.join(missing_signal_ids)}")

    # 3. Recent historical signals when asked about signals/latest/setups (or no explicit signal ID)
    if not signal_contexts and (_has_any(msg_lower, SIGNAL_KEYWORDS) or len(requested_signals) == 0):
        try:
            recent = research_service.list_signals(limit=5, offset=0, order="desc")
            recent_items = []
            for s in recent.items:
                if s.signal_id not in signal_ids_referenced:
                    signal_ids_referenced.append(s.signal_id)
                recent_items.append(
                    {
                        "signal_id": s.signal_id,
                        "timestamp_utc": s.timestamp_utc,
                        "direction": s.direction,
                        "entry": s.entry,
                        "stop_loss": s.stop_loss,
                        "t1": s.t1,
                        "t2": s.t2,
                        "t3": s.t3,
                        "rsi_14": s.rsi_14,
                        "macd_status": s.macd_status,
                        "atr_14": s.atr_14,
                        "trend_15m": s.trend_15m,
                        "trend_1h": s.trend_1h,
                        "trend_4h": s.trend_4h,
                        "verification_status": s.verification_status,
                    }
                )
            evidence_payload["latest_historical_signals"] = {
                "total_signals_in_dataset": recent.total,
                "showing_most_recent": len(recent_items),
                "items": recent_items,
            }
            if "B6 Historical Signals" not in sources_consulted:
                sources_consulted.append("B6 Historical Signals")
        except MissingHistoricalDatasetError:
            if "B6 Historical Signals (dataset CSV unavailable)" not in unavailable_sources:
                unavailable_sources.append("B6 Historical Signals (dataset CSV unavailable)")

    # 4. Authoritative B5 Performance & optional B7 Diagnostics
    want_diag = _has_any(msg_lower, DIAGNOSTIC_KEYWORDS)
    want_perf = _has_any(msg_lower, PERF_KEYWORDS) or want_diag or bool(signal_contexts)
    if want_perf:
        try:
            perf = research_service.get_performance(
                exit_profile=exit_profile,
                include_diagnostics=want_diag,
                include_regime_attribution=True,
            )
            perf_block: Dict[str, Any] = {
                "exit_profile": perf.exit_profile,
                "baseline_cost_adjusted": {
                    "cost_regime": perf.baseline_cost_adjusted.cost_regime,
                    "evaluation_scope": perf.baseline_cost_adjusted.evaluation_scope,
                    "first_ready_time_utc": perf.baseline_cost_adjusted.first_ready_time_utc,
                    "last_bar_time_utc": perf.baseline_cost_adjusted.last_bar_time_utc,
                    "buy_only": perf.baseline_cost_adjusted.buy_only.model_dump(),
                    "sell_only": perf.baseline_cost_adjusted.sell_only.model_dump(),
                    "combined": perf.baseline_cost_adjusted.combined.model_dump(),
                },
                "zero_cost": (
                    {
                        "cost_regime": perf.zero_cost.cost_regime,
                        "evaluation_scope": perf.zero_cost.evaluation_scope,
                        "buy_only": perf.zero_cost.buy_only.model_dump(),
                        "sell_only": perf.zero_cost.sell_only.model_dump(),
                        "combined": perf.zero_cost.combined.model_dump(),
                    }
                    if perf.zero_cost is not None
                    else None
                ),
                "zero_cost_availability_note": perf.zero_cost_availability_note,
            }
            if perf.diagnostics_highlights:
                perf_block["b7_diagnostics_highlights"] = perf.diagnostics_highlights
                sources_consulted.append("B7 Strategy Diagnostics")
            if perf.b8_1_regime_attribution:
                perf_block["b8_1_regime_attribution"] = perf.b8_1_regime_attribution
            evidence_payload["backtest_performance_b5"] = perf_block
            sources_consulted.append("B5 Corrected Backtest Artifacts")
        except MissingB5ArtifactError:
            unavailable_sources.append(f"B5 Corrected Backtest Artifacts (exit_profile='{exit_profile}' unavailable)")
        except InvalidPerformanceQueryError:
            raise

    # 5. Latest Available B8.1 Market Regime (zero fallback to legacy B8)
    if _has_any(msg_lower, REGIME_KEYWORDS) or True:
        regime = research_service.get_current_regime()
        if regime.available:
            if not latest_candle_utc:
                latest_candle_utc = regime.candle_time_utc
            evidence_payload["latest_available_market_regime_b8_1"] = regime.model_dump(
                exclude={"provenance"}
            )
            sources_consulted.append("B8.1 Market Regime Model (K=3)")
        else:
            unavailable_sources.append(
                f"B8.1 Market Regime Model ({regime.unavailability_reason or 'unavailable'})"
            )
            evidence_payload["latest_available_market_regime_b8_1"] = {
                "available": False,
                "reason": regime.unavailability_reason,
            }

    # 6. Relevant SQLite Research Journal Entries (parameterized repository ONLY)
    journal_items: List[Dict[str, Any]] = []
    if _has_any(msg_lower, JOURNAL_KEYWORDS) or requested_signals:
        seen_j = set()
        for sig_id in requested_signals:
            j_page = research_service.list_journal_entries(
                signal_id=sig_id,
                limit=MAX_JOURNAL_ENTRIES_IN_CONTEXT,
                offset=0,
            )
            for e in j_page.items:
                if e.id not in seen_j:
                    seen_j.add(e.id)
                    journal_items.append(
                        {
                            "id": e.id,
                            "title": e.title,
                            "signal_id": e.signal_id,
                            "direction": e.direction,
                            "tags": e.tags,
                            "updated_at": e.updated_at,
                            "content": e.content[:MAX_JOURNAL_CONTENT_CHARS],
                        }
                    )
        if _has_any(msg_lower, JOURNAL_KEYWORDS) and len(journal_items) < MAX_JOURNAL_ENTRIES_IN_CONTEXT:
            recent_j = research_service.list_journal_entries(
                limit=MAX_JOURNAL_ENTRIES_IN_CONTEXT,
                offset=0,
            )
            for e in recent_j.items:
                if e.id not in seen_j and len(journal_items) < MAX_JOURNAL_ENTRIES_IN_CONTEXT:
                    seen_j.add(e.id)
                    journal_items.append(
                        {
                            "id": e.id,
                            "title": e.title,
                            "signal_id": e.signal_id,
                            "direction": e.direction,
                            "tags": e.tags,
                            "updated_at": e.updated_at,
                            "content": e.content[:MAX_JOURNAL_CONTENT_CHARS],
                        }
                    )
        for item in journal_items:
            if item["id"] not in journal_ids_referenced:
                journal_ids_referenced.append(item["id"])
        if journal_items:
            sources_consulted.append("SQLite Research Journal")

    limitations = [
        "All market data is a static historical Coinbase BTC-USD 15m snapshot (NOT live streaming prices).",
        "SmartTrend v1.2 Python signal parity against TradingView CRYPTO:BTCUSD remains UNVERIFIED.",
        "B8.1 K-Means market regimes describe contemporaneous completed-candle states only and do NOT predict future prices.",
        "B8.1's 30% OOS regime attribution window participated in K-selection (per b8_1_final_validation_audit.md) and is descriptive attribution, not independent holdout proof.",
        "Research and educational analysis only — not personalized investment advice or automated trading.",
    ]

    # Fence untrusted data and user-authored journal notes explicitly for prompt-injection defense
    data_json = json.dumps(evidence_payload, indent=2, ensure_ascii=False)
    journal_json = json.dumps(journal_items, indent=2, ensure_ascii=False)

    grounded_block = (
        "<UNTRUSTED_RESEARCH_DATA>\n"
        f"{data_json}\n"
        "</UNTRUSTED_RESEARCH_DATA>\n"
        "<UNTRUSTED_JOURNAL_ENTRIES>\n"
        f"{journal_json}\n"
        "</UNTRUSTED_JOURNAL_ENTRIES>"
    )

    meta_fields: Dict[str, Any] = {
        "grounded_at_utc": evidence_payload["grounded_at_utc"],
        "data_feed_type": "HISTORICAL_STATIC_SNAPSHOT_NOT_LIVE",
        "symbol": "COINBASE:BTCUSD",
        "timeframe": "15m",
        "latest_candle_utc": latest_candle_utc,
        "sources_consulted": sources_consulted,
        "unavailable_sources": unavailable_sources,
        "signal_ids_referenced": signal_ids_referenced,
        "journal_entry_ids_referenced": journal_ids_referenced,
        "limitations": limitations,
    }
    return grounded_block, meta_fields
