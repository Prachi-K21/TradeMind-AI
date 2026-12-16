"""Parameterized SQLite repository for Research Journal entries and Conversations (Module B9.1)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from research.database import ResearchDatabase, utc_now_iso
from research.schemas import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationMessageCreate,
    ConversationMessageResponse,
    ConversationSummaryResponse,
    JournalEntryCreate,
    JournalEntryResponse,
    JournalEntryUpdate,
    JournalListResponse,
)


class ResearchRecordNotFoundError(LookupError):
    """Raised when a journal entry or conversation ID does not exist."""


def _row_to_journal(row: sqlite3.Row) -> JournalEntryResponse:
    raw_tags = row["tags"] or "[]"
    try:
        parsed_tags = json.loads(raw_tags)
        tags = [str(t) for t in parsed_tags] if isinstance(parsed_tags, list) else []
    except json.JSONDecodeError:
        tags = []

    return JournalEntryResponse(
        id=int(row["id"]),
        title=str(row["title"]),
        content=str(row["content"]),
        signal_id=str(row["signal_id"]) if row["signal_id"] is not None else None,
        symbol=str(row["symbol"]),
        direction=str(row["direction"]),
        tags=tags,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _row_to_message(row: sqlite3.Row) -> ConversationMessageResponse:
    raw_meta = row["evidence_metadata"]
    parsed_meta: Optional[Dict[str, Any]] = None
    if raw_meta is not None:
        try:
            loaded = json.loads(raw_meta)
            parsed_meta = loaded if isinstance(loaded, dict) else {"value": loaded}
        except json.JSONDecodeError:
            parsed_meta = None

    return ConversationMessageResponse(
        id=int(row["id"]),
        conversation_id=int(row["conversation_id"]),
        role=str(row["role"]),
        content=str(row["content"]),
        created_at=str(row["created_at"]),
        evidence_metadata=parsed_meta,
    )


class JournalRepository:
    """CRUD persistence for research journal entries and future-assistant conversation logs."""

    def __init__(self, db: ResearchDatabase) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Journal Entries CRUD
    # ------------------------------------------------------------------

    def create_journal_entry(self, payload: JournalEntryCreate) -> JournalEntryResponse:
        now = utc_now_iso()
        tags_json = json.dumps(payload.tags, ensure_ascii=False)
        with self.db.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO journal_entries (
                    title, content, signal_id, symbol, direction, tags, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.title,
                    payload.content,
                    payload.signal_id,
                    payload.symbol,
                    payload.direction,
                    tags_json,
                    now,
                    now,
                ),
            )
            entry_id = int(cur.lastrowid)
            row = conn.execute("SELECT * FROM journal_entries WHERE id = ?", (entry_id,)).fetchone()
        assert row is not None
        return _row_to_journal(row)

    def get_journal_entry(self, entry_id: int) -> JournalEntryResponse:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM journal_entries WHERE id = ?", (entry_id,)).fetchone()
        if row is None:
            raise ResearchRecordNotFoundError(f"Journal entry {entry_id} was not found.")
        return _row_to_journal(row)

    def list_journal_entries(
        self,
        *,
        signal_id: Optional[str] = None,
        symbol: Optional[str] = None,
        direction: Optional[str] = None,
        tag: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> JournalListResponse:
        where_clauses: List[str] = []
        params: List[Any] = []

        if signal_id:
            where_clauses.append("signal_id = ?")
            params.append(signal_id.strip())
        if symbol:
            where_clauses.append("UPPER(symbol) = UPPER(?)")
            params.append(symbol.strip())
        if direction:
            where_clauses.append("UPPER(direction) = UPPER(?)")
            params.append(direction.strip())
        if tag:
            # Match JSON-serialized tag case-insensitively
            where_clauses.append("LOWER(tags) LIKE ?")
            params.append(f'%"{tag.strip().lower()}"%')
        if search:
            q = f"%{search.strip().lower()}%"
            where_clauses.append("(LOWER(title) LIKE ? OR LOWER(content) LIKE ? OR LOWER(COALESCE(signal_id, '')) LIKE ?)")
            params.extend([q, q, q])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        with self.db.connection() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM journal_entries {where_sql}",
                tuple(params),
            ).fetchone()
            total = int(total_row["cnt"]) if total_row is not None else 0

            rows = conn.execute(
                f"""
                SELECT * FROM journal_entries
                {where_sql}
                ORDER BY updated_at DESC, id DESC
                LIMIT ? OFFSET ?
                """,
                tuple([*params, limit, offset]),
            ).fetchall()

        return JournalListResponse(
            total=total,
            limit=limit,
            offset=offset,
            items=[_row_to_journal(r) for r in rows],
        )

    def update_journal_entry(self, entry_id: int, payload: JournalEntryUpdate) -> JournalEntryResponse:
        existing = self.get_journal_entry(entry_id)
        data = payload.model_dump(exclude_unset=True)

        new_title = data["title"] if "title" in data and data["title"] is not None else existing.title
        new_content = data["content"] if "content" in data and data["content"] is not None else existing.content
        new_signal_id = data["signal_id"] if "signal_id" in data else existing.signal_id
        new_symbol = data["symbol"] if "symbol" in data and data["symbol"] is not None else existing.symbol
        new_direction = data["direction"] if "direction" in data and data["direction"] is not None else existing.direction
        new_tags = data["tags"] if "tags" in data and data["tags"] is not None else existing.tags
        now = utc_now_iso()

        with self.db.connection() as conn:
            conn.execute(
                """
                UPDATE journal_entries
                SET title = ?, content = ?, signal_id = ?, symbol = ?, direction = ?, tags = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    new_title,
                    new_content,
                    new_signal_id,
                    new_symbol,
                    new_direction,
                    json.dumps(new_tags, ensure_ascii=False),
                    now,
                    entry_id,
                ),
            )
            row = conn.execute("SELECT * FROM journal_entries WHERE id = ?", (entry_id,)).fetchone()
        assert row is not None
        return _row_to_journal(row)

    def delete_journal_entry(self, entry_id: int) -> bool:
        with self.db.connection() as conn:
            cur = conn.execute("DELETE FROM journal_entries WHERE id = ?", (entry_id,))
            deleted = cur.rowcount > 0
        if not deleted:
            raise ResearchRecordNotFoundError(f"Journal entry {entry_id} was not found.")
        return True

    def get_journal_stats(self) -> Dict[str, Any]:
        with self.db.connection() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0])
            linked = int(
                conn.execute("SELECT COUNT(*) FROM journal_entries WHERE signal_id IS NOT NULL").fetchone()[0]
            )
            latest_row = conn.execute(
                "SELECT updated_at FROM journal_entries ORDER BY updated_at DESC, id DESC LIMIT 1"
            ).fetchone()
        return {
            "total_entries": total,
            "signal_linked_entries": linked,
            "latest_updated_at": str(latest_row["updated_at"]) if latest_row else None,
        }

    # ------------------------------------------------------------------
    # Conversations & Messages
    # ------------------------------------------------------------------

    def create_conversation(self, payload: ConversationCreate) -> ConversationDetailResponse:
        now = utc_now_iso()
        with self.db.connection() as conn:
            cur = conn.execute(
                "INSERT INTO conversations (title, created_at, updated_at) VALUES (?, ?, ?)",
                (payload.title, now, now),
            )
            conv_id = int(cur.lastrowid)
            messages: List[ConversationMessageResponse] = []
            if payload.initial_message is not None:
                msg = payload.initial_message
                meta_json = (
                    json.dumps(msg.evidence_metadata, ensure_ascii=False)
                    if msg.evidence_metadata is not None
                    else None
                )
                m_cur = conn.execute(
                    """
                    INSERT INTO conversation_messages (
                        conversation_id, role, content, created_at, evidence_metadata
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (conv_id, msg.role, msg.content, now, meta_json),
                )
                m_row = conn.execute(
                    "SELECT * FROM conversation_messages WHERE id = ?",
                    (int(m_cur.lastrowid),),
                ).fetchone()
                if m_row is not None:
                    messages.append(_row_to_message(m_row))
            c_row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        assert c_row is not None
        return ConversationDetailResponse(
            id=int(c_row["id"]),
            title=str(c_row["title"]),
            created_at=str(c_row["created_at"]),
            updated_at=str(c_row["updated_at"]),
            messages=messages,
        )

    def add_conversation_message(
        self,
        conversation_id: int,
        payload: ConversationMessageCreate,
    ) -> ConversationMessageResponse:
        now = utc_now_iso()
        meta_json = (
            json.dumps(payload.evidence_metadata, ensure_ascii=False)
            if payload.evidence_metadata is not None
            else None
        )
        with self.db.connection() as conn:
            exists = conn.execute(
                "SELECT id FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if exists is None:
                raise ResearchRecordNotFoundError(f"Conversation {conversation_id} was not found.")
            cur = conn.execute(
                """
                INSERT INTO conversation_messages (
                    conversation_id, role, content, created_at, evidence_metadata
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (conversation_id, payload.role, payload.content, now, meta_json),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            m_row = conn.execute(
                "SELECT * FROM conversation_messages WHERE id = ?",
                (int(cur.lastrowid),),
            ).fetchone()
        assert m_row is not None
        return _row_to_message(m_row)

    def list_conversations(self, *, limit: int = 25, offset: int = 0) -> ConversationListResponse:
        with self.db.connection() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0])
            rows = conn.execute(
                """
                SELECT
                    c.id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    COUNT(m.id) AS message_count
                FROM conversations c
                LEFT JOIN conversation_messages m ON m.conversation_id = c.id
                GROUP BY c.id
                ORDER BY c.updated_at DESC, c.id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()

        return ConversationListResponse(
            total=total,
            limit=limit,
            offset=offset,
            items=[
                ConversationSummaryResponse(
                    id=int(r["id"]),
                    title=str(r["title"]),
                    message_count=int(r["message_count"]),
                    created_at=str(r["created_at"]),
                    updated_at=str(r["updated_at"]),
                )
                for r in rows
            ],
        )

    def get_conversation(self, conversation_id: int) -> ConversationDetailResponse:
        with self.db.connection() as conn:
            c_row = conn.execute(
                "SELECT * FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
            if c_row is None:
                raise ResearchRecordNotFoundError(f"Conversation {conversation_id} was not found.")
            m_rows = conn.execute(
                """
                SELECT * FROM conversation_messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC, id ASC
                """,
                (conversation_id,),
            ).fetchall()

        return ConversationDetailResponse(
            id=int(c_row["id"]),
            title=str(c_row["title"]),
            created_at=str(c_row["created_at"]),
            updated_at=str(c_row["updated_at"]),
            messages=[_row_to_message(r) for r in m_rows],
        )

    def get_conversation_stats(self) -> Dict[str, Any]:
        with self.db.connection() as conn:
            conv_count = int(conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0])
            msg_count = int(conn.execute("SELECT COUNT(*) FROM conversation_messages").fetchone()[0])
        return {
            "total_conversations": conv_count,
            "total_messages": msg_count,
        }
