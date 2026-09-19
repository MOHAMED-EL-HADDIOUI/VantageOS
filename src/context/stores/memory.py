"""Thread-safe in-memory memory backend (default, zero dependencies)."""

from __future__ import annotations

import threading

from src.context.stores.base import MemoryBackend
from src.core.contracts import MemoryRecord, utcnow


class InMemoryBackend(MemoryBackend):
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, MemoryRecord] = {}

    def save(self, record: MemoryRecord) -> str:
        with self._lock:
            self._records[record.id] = record
            return record.id

    def get(self, record_id: str) -> MemoryRecord | None:
        with self._lock:
            return self._records.get(record_id)

    def list_session(self, session_id: str, limit: int = 100) -> list[MemoryRecord]:
        with self._lock:
            matches = [r for r in self._records.values() if r.session_id == session_id]
        matches.sort(key=lambda r: r.created_at, reverse=True)
        return matches[:limit]

    def search(
        self,
        user_id: str | None = None,
        type: str | None = None,  # noqa: A002
        limit: int = 50,
    ) -> list[MemoryRecord]:
        with self._lock:
            matches = list(self._records.values())
        if user_id is not None:
            matches = [r for r in matches if r.user_id == user_id]
        if type is not None:
            matches = [r for r in matches if r.type == type]
        matches.sort(key=lambda r: (r.confidence, r.created_at), reverse=True)
        return matches[:limit]

    def delete(self, record_id: str) -> bool:
        with self._lock:
            return self._records.pop(record_id, None) is not None

    def purge_expired(self) -> int:
        now = utcnow()
        with self._lock:
            expired = [
                rid
                for rid, rec in self._records.items()
                if rec.expires_at is not None and rec.expires_at <= now
            ]
            for rid in expired:
                del self._records[rid]
        return len(expired)

    def count(self) -> int:
        with self._lock:
            return len(self._records)
