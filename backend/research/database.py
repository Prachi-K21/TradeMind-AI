"""SQLite connection management and idempotent schema migrations for Module B9.1.

Reuses the existing ``DATABASE_URL`` configuration from ``app.core.config``
(default ``sqlite:///./trademind.db`` resolved under ``backend/``).
Guarantees:
- Foreign keys enabled (``PRAGMA foreign_keys = ON``) on every connection.
- Parameterized queries only.
- Non-destructive versioned migrations tracked in ``schema_migrations``.
- Never stores API keys or credentials.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from threading import Lock
from typing import Iterator, List, Optional, Tuple

from app.core.config import BACKEND_ROOT, get_settings

_MIGRATION_LOCK = Lock()


def utc_now_iso() -> str:
    """Return current UTC timestamp in strict ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_sqlite_db_path(database_url: Optional[str] = None) -> Path:
    """Resolve a SQLite ``DATABASE_URL`` to an absolute filesystem path."""
    url = (database_url or get_settings().database_url or "sqlite:///./trademind.db").strip()
    if not url.startswith("sqlite:///"):
        raise ValueError(
            f"Unsupported database_url '{url}' for SQLite Research Data Layer. Expected 'sqlite:///...'."
        )
    raw_path = url[len("sqlite:///") :]
    if raw_path == ":memory:":
        raise ValueError("Persistent file-backed SQLite path is required for research storage.")
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = (BACKEND_ROOT / candidate).resolve()
    return candidate


MIGRATIONS: List[Tuple[int, str, str]] = [
    (
        1,
        "b9_1_create_journal_and_conversations",
        """
        CREATE TABLE IF NOT EXISTS journal_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            signal_id TEXT NULL,
            symbol TEXT NOT NULL DEFAULT 'COINBASE:BTCUSD',
            direction TEXT NOT NULL DEFAULT 'OBSERVATION',
            tags TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_journal_entries_signal_id
            ON journal_entries(signal_id);
        CREATE INDEX IF NOT EXISTS idx_journal_entries_symbol_created
            ON journal_entries(symbol, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_journal_entries_direction
            ON journal_entries(direction);

        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_conversations_updated_at
            ON conversations(updated_at DESC);

        CREATE TABLE IF NOT EXISTS conversation_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            evidence_metadata TEXT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_conversation_messages_conv_created
            ON conversation_messages(conversation_id, created_at ASC, id ASC);
        """,
    ),
]


class ResearchDatabase:
    """Thread-safe SQLite wrapper with non-destructive versioned migrations."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path: Path = db_path if db_path is not None else resolve_sqlite_db_path()
        self.ensure_migrated()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def ensure_migrated(self) -> List[int]:
        """Apply pending schema migrations idempotently without dropping existing data."""
        applied_now: List[int] = []
        with _MIGRATION_LOCK:
            with self.connection() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        applied_at TEXT NOT NULL
                    );
                    """
                )
                existing = {
                    int(row["version"])
                    for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
                }
                for version, name, ddl in MIGRATIONS:
                    if version in existing:
                        continue
                    conn.executescript(ddl)
                    conn.execute("PRAGMA foreign_keys = ON;")
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                        (version, name, utc_now_iso()),
                    )
                    applied_now.append(version)
        return applied_now

    def get_applied_migrations(self) -> List[dict]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT version, name, applied_at FROM schema_migrations ORDER BY version ASC"
            ).fetchall()
            return [dict(r) for r in rows]
