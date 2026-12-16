"""Comprehensive unit & API tests for Module B9.1 Research Data Layer (/api/research/*).

Covers:
1. Historical signal retrieval, BUY/SELL parsing, pagination, and missing/invalid IDs
2. Strict symbol and timeframe validation (never silently substitutes another exchange)
3. Authoritative B5 metric retrieval (BUY/SELL/Combined, baseline cost-adjusted vs zero-cost)
4. B8.1 model availability, strict version check, and ZERO silent fallback to legacy B8
5. Unified Research Context Builder provenance, cross-source alignment, and journal linking
6. SQLite Research Journal CRUD, filters, pagination, and idempotent migrations
7. SQLite Conversation & message persistence with evidence_metadata
8. Invalid request validation (422/400/404/503) and real workspace artifact integration
"""

from __future__ import annotations

import shutil
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import joblib

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
import app.routes.research as research_route
from app.services.regime_service import clear_regime_cache
from ml.regime.persistence import DEFAULT_MODELS_DIR, LATEST_MODEL_FILENAME, LEGACY_B8_MODELS_DIR
from research.database import ResearchDatabase
from research.performance_repository import DEFAULT_B5_DIR

client = TestClient(app)
COINBASE_CSV = REPO_ROOT / "data" / "raw" / "COINBASE_BTCUSD_15m.csv"


def _isolate_db(tmp_path: Path, monkeypatch) -> Path:
    db_file = tmp_path / "test_research.db"
    monkeypatch.setattr(research_route, "get_research_db_path", lambda: db_file)
    return db_file


def test_sqlite_migrations_idempotent_and_foreign_keys_enabled(tmp_path: Path) -> None:
    db_file = tmp_path / "migrations_test.db"
    db = ResearchDatabase(db_path=db_file)
    migs_first = db.get_applied_migrations()
    assert len(migs_first) == 1
    assert migs_first[0]["version"] == 1

    # Re-running migrations must be idempotent and non-destructive
    applied_again = db.ensure_migrated()
    assert applied_again == []

    with db.connection() as conn:
        fk_status = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_status == 1
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {"journal_entries", "conversations", "conversation_messages", "schema_migrations"}.issubset(tables)


def test_journal_crud_filters_pagination_and_validation(tmp_path: Path, monkeypatch) -> None:
    _isolate_db(tmp_path, monkeypatch)

    # Empty state initially (no fabricated records)
    r_empty = client.get("/api/research/journal")
    assert r_empty.status_code == 200
    assert r_empty.json()["total"] == 0
    assert r_empty.json()["items"] == []

    # Invalid payloads -> 422
    assert client.post("/api/research/journal", json={"title": "   ", "content": "x"}).status_code == 422
    assert client.post("/api/research/journal", json={"title": "Valid", "content": "Body", "direction": "LONG"}).status_code == 422

    # Create 3 journal entries
    entries = []
    for idx, (title, sig, direction, tags) in enumerate(
        [
            ("Sell breakdown review", "ST-0010", "SELL", ["regime", "costs"]),
            ("Buy impulse study", "ST-0001", "BUY", ["bullish", "costs"]),
            ("General volatility note", None, "OBSERVATION", ["volatility"]),
        ],
        start=1,
    ):
        resp = client.post(
            "/api/research/journal",
            json={
                "title": title,
                "content": f"Detailed research note #{idx}",
                "signal_id": sig,
                "symbol": "COINBASE:BTCUSD",
                "direction": direction,
                "tags": tags,
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["title"] == title
        assert body["signal_id"] == sig
        assert body["created_at"].endswith("Z")
        entries.append(body)

    # Pagination
    p1 = client.get("/api/research/journal", params={"limit": 2, "offset": 0})
    p2 = client.get("/api/research/journal", params={"limit": 2, "offset": 2})
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["total"] == 3
    assert len(p1.json()["items"]) == 2
    assert len(p2.json()["items"]) == 1

    # Filtering by signal_id, direction, tag, search
    assert client.get("/api/research/journal", params={"signal_id": "ST-0001"}).json()["total"] == 1
    assert client.get("/api/research/journal", params={"direction": "SELL"}).json()["total"] == 1
    assert client.get("/api/research/journal", params={"tag": "costs"}).json()["total"] == 2
    assert client.get("/api/research/journal", params={"search": "volatility"}).json()["total"] == 1

    # GET by ID + PUT update
    target_id = entries[0]["id"]
    r_get = client.get(f"/api/research/journal/{target_id}")
    assert r_get.status_code == 200
    assert r_get.json()["title"] == "Sell breakdown review"

    r_put = client.put(
        f"/api/research/journal/{target_id}",
        json={"title": "Updated sell review", "tags": ["regime", "updated"]},
    )
    assert r_put.status_code == 200
    assert r_put.json()["title"] == "Updated sell review"
    assert r_put.json()["tags"] == ["regime", "updated"]
    assert r_put.json()["content"] == "Detailed research note #1"  # Preserved

    # DELETE + 404 verification
    r_del = client.delete(f"/api/research/journal/{target_id}")
    assert r_del.status_code == 200
    assert r_del.json() == {"deleted": True, "id": target_id}
    assert client.get(f"/api/research/journal/{target_id}").status_code == 404
    assert client.delete(f"/api/research/journal/{target_id}").status_code == 404


def test_conversations_and_messages_persistence_and_pagination(tmp_path: Path, monkeypatch) -> None:
    _isolate_db(tmp_path, monkeypatch)

    # Validation check -> 422
    assert client.post("/api/research/conversations", json={"title": "   "}).status_code == 422

    # Create conversation with initial message + evidence_metadata
    r_c1 = client.post(
        "/api/research/conversations",
        json={
            "title": "Signal ST-0001 Audit Thread",
            "initial_message": {
                "role": "user",
                "content": "Review historical context for ST-0001.",
                "evidence_metadata": {"signal_id": "ST-0001", "model_version": "B8.1"},
            },
        },
    )
    assert r_c1.status_code == 201
    c1 = r_c1.json()
    assert c1["title"] == "Signal ST-0001 Audit Thread"
    assert len(c1["messages"]) == 1
    assert c1["messages"][0]["evidence_metadata"]["signal_id"] == "ST-0001"

    # Append second message
    r_m2 = client.post(
        f"/api/research/conversations/{c1['id']}/messages",
        json={
            "role": "assistant",
            "content": "Context archived for B9.2 grounding.",
            "evidence_metadata": {"source": "B9.1"},
        },
    )
    assert r_m2.status_code == 201

    # Create second conversation and verify pagination
    r_c2 = client.post("/api/research/conversations", json={"title": "B5 Cost Drag Review"})
    assert r_c2.status_code == 201

    r_list = client.get("/api/research/conversations", params={"limit": 1, "offset": 0})
    assert r_list.status_code == 200
    assert r_list.json()["total"] == 2
    assert len(r_list.json()["items"]) == 1

    # Detail retrieval returns ordered messages
    r_detail = client.get(f"/api/research/conversations/{c1['id']}")
    assert r_detail.status_code == 200
    detail = r_detail.json()
    assert len(detail["messages"]) == 2
    assert detail["messages"][0]["role"] == "user"
    assert detail["messages"][1]["role"] == "assistant"

    # Missing conversation -> 404
    assert client.get("/api/research/conversations/99999").status_code == 404


def test_b8_1_strict_version_enforcement_no_silent_fallback_to_b8(tmp_path: Path, monkeypatch) -> None:
    _isolate_db(tmp_path, monkeypatch)
    clear_regime_cache()

    # Case 1: Missing v8_1 models dir -> available=False (NEVER falls back to legacy B8!)
    empty_models = tmp_path / "missing_v8_1"
    monkeypatch.setattr(research_route, "get_research_models_dir", lambda: empty_models)
    r_missing = client.get("/api/research/regimes/current")
    assert r_missing.status_code == 200
    body_m = r_missing.json()
    assert body_m["available"] is False
    assert "fallback" in (body_m["unavailability_reason"] or "").lower()

    # Case 2: Even if a legacy B8 model (without model_version=='B8.1') is placed at the v8_1 filename, reject it!
    legacy_file = LEGACY_B8_MODELS_DIR / "latest_regime_model.joblib"
    if legacy_file.exists() and COINBASE_CSV.exists():
        spoof_dir = tmp_path / "legacy_b8_placed_here"
        spoof_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy_file, spoof_dir / LATEST_MODEL_FILENAME)
        clear_regime_cache()
        monkeypatch.setattr(research_route, "get_research_models_dir", lambda: spoof_dir)

        r_legacy = client.get("/api/research/regimes/current")
        assert r_legacy.status_code == 200
        body_l = r_legacy.json()
        assert body_l["available"] is False
        assert "B8.1" in (body_l["unavailability_reason"] or "")


def test_signal_validation_and_missing_b5_artifact_handling(tmp_path: Path, monkeypatch) -> None:
    _isolate_db(tmp_path, monkeypatch)

    # Unsupported exchange symbol & timeframe -> 400 (never silently substituted)
    assert client.get("/api/research/signals", params={"symbol": "CRYPTO:BTCUSD"}).status_code == 400
    assert client.get("/api/research/signals", params={"symbol": "BINANCE:BTCUSDT"}).status_code == 400
    assert client.get("/api/research/signals", params={"timeframe": "1h"}).status_code == 400
    assert client.get("/api/research/signals", params={"direction": "LONG"}).status_code == 400
    assert client.get("/api/research/signals", params={"order": "random"}).status_code == 400
    assert client.get("/api/research/signals/not-a-signal-id").status_code == 400
    assert client.get("/api/research/performance", params={"exit_profile": "invalid"}).status_code == 400

    # Missing B5 artifacts -> 503 (never recalculates or fabricates)
    monkeypatch.setattr(research_route, "get_research_b5_dir", lambda: tmp_path / "no_b5")
    assert client.get("/api/research/performance").status_code == 503

    # Missing CSV dataset -> 503
    monkeypatch.setattr(research_route, "get_research_csv_path", lambda: tmp_path / "no_csv.csv")
    assert client.get("/api/research/signals").status_code == 503


def test_real_coinbase_signals_b5_performance_b8_1_regime_and_context_builder(
    tmp_path: Path, monkeypatch
) -> None:
    assert COINBASE_CSV.exists(), f"Expected Coinbase dataset at {COINBASE_CSV}"
    assert (DEFAULT_B5_DIR / "smarttrend_backtest_scaled_33_33_34.json").exists(), (
        f"Expected persisted B5 artifact under {DEFAULT_B5_DIR}"
    )

    _isolate_db(tmp_path, monkeypatch)
    clear_regime_cache()

    # 1. Overview
    r_ov = client.get("/api/research/overview")
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["module_version"] == "B9.1"
    assert ov["signal_summary"]["total_signals"] == 553
    assert ov["signal_summary"]["buy_signals"] == 235
    assert ov["signal_summary"]["sell_signals"] == 318
    assert ov["performance_headline"]["combined_trades"] == 552

    # 2. Signals list (BUY & SELL parsing + pagination)
    r_buy = client.get("/api/research/signals", params={"direction": "BUY", "limit": 5, "offset": 0, "order": "asc"})
    r_sell = client.get("/api/research/signals", params={"direction": "SELL", "limit": 5, "offset": 0, "order": "asc"})
    assert r_buy.status_code == 200 and r_sell.status_code == 200
    buy_data = r_buy.json()
    sell_data = r_sell.json()
    assert buy_data["total"] == 235 and len(buy_data["items"]) == 5
    assert sell_data["total"] == 318 and len(sell_data["items"]) == 5

    first_buy = buy_data["items"][0]
    first_sell = sell_data["items"][0]
    assert first_buy["direction"] == "BUY"
    assert first_buy["entry"] > first_buy["stop_loss"]
    assert first_buy["t1"] > first_buy["entry"]
    assert first_buy["verification_status"] == "UNVERIFIED"
    assert first_buy["rsi_14"] is not None and first_buy["atr_14"] is not None

    assert first_sell["direction"] == "SELL"
    assert first_sell["entry"] < first_sell["stop_loss"]
    assert first_sell["t1"] < first_sell["entry"]

    # Single signal retrieval by ST-xxxx and integer alias + missing signal -> 404
    r_s1 = client.get(f"/api/research/signals/{first_buy['signal_id']}")
    r_s1_num = client.get(f"/api/research/signals/{first_buy['setup_id']}")
    assert r_s1.status_code == 200 and r_s1_num.status_code == 200
    assert r_s1.json()["signal_id"] == r_s1_num.json()["signal_id"]
    assert client.get("/api/research/signals/ST-99999").status_code == 404

    # 3. B5 Performance retrieval (baseline cost-adjusted vs zero-cost)
    r_perf = client.get(
        "/api/research/performance",
        params={"exit_profile": "scaled_33_33_34", "include_diagnostics": False, "include_regime_attribution": True},
    )
    assert r_perf.status_code == 200
    perf = r_perf.json()
    assert perf["baseline_cost_adjusted"]["cost_regime"] == "baseline_cost_adjusted"
    assert perf["baseline_cost_adjusted"]["evaluation_scope"] == "full_history"
    assert perf["baseline_cost_adjusted"]["buy_only"]["trades_executed"] == 235
    assert perf["baseline_cost_adjusted"]["sell_only"]["trades_executed"] == 317
    assert perf["baseline_cost_adjusted"]["combined"]["trades_executed"] == 552
    assert perf["baseline_cost_adjusted"]["combined"]["net_return_pct"] == -67.18
    assert perf["zero_cost"] is not None
    assert perf["zero_cost"]["cost_regime"] == "zero_cost"
    assert perf["zero_cost"]["combined"]["total_fees_usd"] == 0.0

    # Profile without persisted zero-cost artifact -> zero_cost is None with explicit note
    r_t1 = client.get(
        "/api/research/performance",
        params={"exit_profile": "t1_full", "include_diagnostics": False, "include_regime_attribution": False},
    )
    assert r_t1.status_code == 200
    assert r_t1.json()["zero_cost"] is None
    assert r_t1.json()["zero_cost_availability_note"] is not None

    # 4. B8.1 Current Regime
    if (DEFAULT_MODELS_DIR / LATEST_MODEL_FILENAME).exists():
        r_reg = client.get("/api/research/regimes/current")
        assert r_reg.status_code == 200
        reg = r_reg.json()
        assert reg["available"] is True
        assert reg["model_version"] == "B8.1"
        assert reg["n_clusters"] == 3
        assert reg["trend_classification"] is not None
        assert reg["volatility_classification"] is not None

    # 5. Context Builder with linked journal entry & provenance verification
    client.post(
        "/api/research/journal",
        json={
            "title": "Linked signal review",
            "content": "Checking alignment and regime state.",
            "signal_id": first_buy["signal_id"],
            "direction": "BUY",
            "tags": ["context-test"],
        },
    )
    r_ctx = client.get(f"/api/research/context/{first_buy['signal_id']}")
    assert r_ctx.status_code == 200
    ctx = r_ctx.json()
    assert ctx["signal_id"] == first_buy["signal_id"]
    assert ctx["cross_source_alignment_verified"] is True
    assert ctx["gemini_context_ready"] is True
    assert ctx["signal"]["timestamp_utc"] == first_buy["timestamp_utc"]
    assert ctx["associated_market_regime"]["candle_time_utc"] == first_buy["timestamp_utc"]
    assert ctx["associated_market_regime"]["model_version"] == "B8.1"
    assert ctx["backtest_evidence"]["available"] is True
    assert len(ctx["related_journal_entries"]) == 1
    assert len(ctx["provenance"]) >= 3
