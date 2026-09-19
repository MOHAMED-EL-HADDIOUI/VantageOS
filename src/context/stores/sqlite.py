"""SQLite-backed memory store (stdlib ``sqlite3``, WAL mode).

Same :class:`MemoryBackend` contract as the in-memory store, so the two
are interchangeable via ``VANTAGE_STORAGE``. One row per record; dict
payloads are serialized as JSON.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from src.context.stores.base import MemoryBackend
from src.core.contracts import MemoryRecord
from src.core.errors import PersistenceError

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    type TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata TEXT NOT NULL,
    provenance TEXT NOT NULL,
    confidence REAL NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_memories_session ON memories(session_id);
CREATE INDEX IF NOT EXISTS idx_memories_user_type ON memories(user_id, type);
"""


def _parse_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _row_to_record(row: sqlite3.Row) -> MemoryRecord:
    return MemoryRecord(
        id=row["id"],
        session_id=row["session_id"],
        user_id=row["user_id"],
        type=row["type"],
        content=json.loads(row["content"]),
        metadata=json.loads(row["metadata"]),
        provenance=row["provenance"],
        confidence=row["confidence"],
        created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
        expires_at=_parse_dt(row["expires_at"]),
    )


class SQLiteBackend(MemoryBackend):
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        try:
            path = Path(db_path)
            if str(path.parent) not in ("", "."):
                path.parent.mkdir(parents=True, exist_ok=True)
            conn = self._connect()
            try:
                conn.executescript(_SCHEMA)
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise PersistenceError(f"Cannot initialize SQLite store: {exc}") from exc

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def save(self, record: MemoryRecord) -> str:
        try:
            with self._lock:
                conn = self._connect()
                try:
                    conn.execute(
                        "INSERT OR REPLACE INTO memories VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (
                            record.id,
                            record.session_id,
                            record.user_id,
                            record.type,
                            json.dumps(record.content),
                            json.dumps(record.metadata),
                            record.provenance,
                            record.confidence,
                            record.created_at.isoformat(),
                            record.expires_at.isoformat() if record.expires_at else None,
                        ),
                    )
                    conn.commit()
                finally:
                    conn.close()
            return record.id
        except sqlite3.Error as exc:
            raise PersistenceError(f"SQLite save failed: {exc}") from exc

    def get(self, record_id: str) -> MemoryRecord | None:
        try:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM memories WHERE id = ?", (record_id,)).fetchone()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise PersistenceError(f"SQLite read failed: {exc}") from exc
        return _row_to_record(row) if row else None

    def list_session(self, session_id: str, limit: int = 100) -> list[MemoryRecord]:
        try:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM memories WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise PersistenceError(f"SQLite read failed: {exc}") from exc
        return [_row_to_record(r) for r in rows]

    def search(
        self,
        user_id: str | None = None,
        type: str | None = None,  # noqa: A002
        limit: int = 50,
    ) -> list[MemoryRecord]:
        query = "SELECT * FROM memories WHERE 1=1"
        params: list[object] = []
        if user_id is not None:
            query += " AND user_id = ?"
            params.append(user_id)
        if type is not None:
            query += " AND type = ?"
            params.append(type)
        query += " ORDER BY confidence DESC, created_at DESC LIMIT ?"
        params.append(limit)
        try:
            conn = self._connect()
            try:
                rows = conn.execute(query, params).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise PersistenceError(f"SQLite search failed: {exc}") from exc
        return [_row_to_record(r) for r in rows]

    def delete(self, record_id: str) -> bool:
        try:
            with self._lock:
                conn = self._connect()
                try:
                    cursor = conn.execute("DELETE FROM memories WHERE id = ?", (record_id,))
                    conn.commit()
                    return cursor.rowcount > 0
                finally:
                    conn.close()
        except sqlite3.Error as exc:
            raise PersistenceError(f"SQLite delete failed: {exc}") from exc

    def purge_expired(self) -> int:
        from src.core.contracts import utcnow

        try:
            with self._lock:
                conn = self._connect()
                try:
                    cursor = conn.execute(
                        "DELETE FROM memories WHERE expires_at IS NOT NULL AND expires_at <= ?",
                        (utcnow().isoformat(),),
                    )
                    conn.commit()
                    return cursor.rowcount
                finally:
                    conn.close()
        except sqlite3.Error as exc:
            raise PersistenceError(f"SQLite purge failed: {exc}") from exc

    def count(self) -> int:
        try:
            conn = self._connect()
            try:
                row = conn.execute("SELECT COUNT(*) AS n FROM memories").fetchone()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise PersistenceError(f"SQLite count failed: {exc}") from exc
        return int(row["n"])
