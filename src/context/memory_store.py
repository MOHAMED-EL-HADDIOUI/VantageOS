"""Memory Store.

Manages short-term and long-term memory for the multimodal OS.

Two layers are preserved for backward compatibility:

* Legacy :class:`MemoryEntry` dict API (``add_short_term`` / ``search_memories``
  / ``save_session_summary`` …) — unchanged behavior.
* Record API (:class:`MemoryRecord` + pluggable :class:`MemoryBackend`) with
  session isolation, TTL expiry, provenance, and optional SQLite persistence
  (``storage: 'memory' | 'sqlite'``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from src.context.retrieval import MemoryRetriever
from src.context.stores.base import MemoryBackend
from src.context.stores.memory import InMemoryBackend
from src.context.stores.sqlite import SQLiteBackend
from src.core.contracts import MemoryRecord, utcnow
from src.core.errors import PersistenceError

logger = logging.getLogger(__name__)


def _utcnow_naive() -> datetime:
    # Legacy entries historically used naive datetimes; keep the shape.
    return datetime.now()


@dataclass
class MemoryEntry:
    """Represents a memory entry (legacy API)."""

    id: str
    entry_type: str  # 'session', 'interaction', 'learned_pattern', 'object'
    content: dict[str, Any]
    created_at: datetime = field(default_factory=_utcnow_naive)
    accessed_at: datetime = field(default_factory=_utcnow_naive)
    importance_score: float = 0.5
    tags: list[str] = field(default_factory=list)
    session_id: str = ""
    user_id: str = ""
    provenance: str = "runtime"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "entry_type": self.entry_type,
            "content": self.content,
            "created_at": self.created_at.isoformat(),
            "accessed_at": self.accessed_at.isoformat(),
            "importance_score": self.importance_score,
            "tags": self.tags,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "provenance": self.provenance,
        }


# Legacy entry type -> record type mapping.
_ENTRY_TO_RECORD = {
    "session": "episodic",
    "interaction": "episodic",
    "learned_pattern": "semantic",
    "object": "semantic",
}


class MemoryStore:
    """Short-term + long-term memory with optional persistent backend."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.short_term_memory: dict[str, MemoryEntry] = {}
        self.long_term_memory: dict[str, MemoryEntry] = {}
        self.max_short_term_size = self.config.get("max_short_term", 1000)
        self.persistence_backend = self.config.get("persistence_backend")
        self.memory_ttl_seconds = float(self.config.get("memory_ttl", 86400))

        storage = self.config.get("storage", "memory")
        if storage == "sqlite":
            db_path = self.config.get("db_path", "./data/vantageos.db")
            self._backend: MemoryBackend = SQLiteBackend(db_path)
        elif storage == "memory":
            self._backend = InMemoryBackend()
        else:
            raise PersistenceError(f"Unknown storage backend: {storage!r}")
        self.retriever = MemoryRetriever(self._backend)
        logger.info("MemoryStore initialized (storage=%s)", storage)

    async def initialize(self):
        """Initialize memory store and load from persistence if available."""
        if self.persistence_backend:
            await self._load_from_persistence()
        self.purge_expired()
        logger.info("MemoryStore initialized with persistence")

    async def _load_from_persistence(self):
        """Load memories from persistent storage (legacy hook)."""
        # The SQLite backend reads straight from disk — nothing to preload.
        logger.debug("Persistence backend ready (no preload required)")

    async def save_to_persistence(self):
        """Flush important memories (legacy hook — backend writes eagerly)."""
        self.purge_expired()

    # ------------------------------------------------------------------
    # Record API (new)
    # ------------------------------------------------------------------
    def save_record(self, record: MemoryRecord) -> str:
        if record.expires_at is None and self.memory_ttl_seconds > 0:
            record.expires_at = utcnow() + timedelta(seconds=self.memory_ttl_seconds)
        return self._backend.save(record)

    def get_record(self, record_id: str) -> MemoryRecord | None:
        return self._backend.get(record_id)

    def list_session_memories(self, session_id: str, limit: int = 100) -> list[MemoryRecord]:
        return self._backend.list_session(session_id, limit=limit)

    def purge_expired(self) -> int:
        removed = self._backend.purge_expired()
        if removed:
            logger.info("Purged %d expired memory records", removed)
        return removed

    def backend_count(self) -> int:
        return self._backend.count()

    # ------------------------------------------------------------------
    # Legacy dict API (preserved)
    # ------------------------------------------------------------------
    def add_short_term(self, entry: MemoryEntry) -> str:
        self.short_term_memory[entry.id] = entry
        if len(self.short_term_memory) > self.max_short_term_size:
            self._evict_low_importance_short_term()
        return entry.id

    def add_long_term(self, entry: MemoryEntry) -> str:
        self.long_term_memory[entry.id] = entry
        return entry.id

    def _evict_low_importance_short_term(self):
        sorted_entries = sorted(self.short_term_memory.items(), key=lambda x: x[1].importance_score)
        num_to_remove = max(1, len(sorted_entries) // 10)
        for i in range(num_to_remove):
            entry_id = sorted_entries[i][0]
            del self.short_term_memory[entry_id]

    def get_memory(self, memory_id: str, from_long_term: bool = False) -> MemoryEntry | None:
        store = self.long_term_memory if from_long_term else self.short_term_memory
        entry = store.get(memory_id)
        if entry:
            entry.accessed_at = datetime.now()
        return entry

    def search_memories(
        self,
        query: dict[str, Any],
        from_long_term: bool = False,
        limit: int = 10,
    ) -> list[MemoryEntry]:
        store = self.long_term_memory if from_long_term else self.short_term_memory
        results = []
        for entry in store.values():
            match = True
            if "entry_type" in query and entry.entry_type != query["entry_type"]:
                match = False
            if "tags" in query and not any(tag in entry.tags for tag in query["tags"]):
                match = False
            if "after_date" in query and entry.created_at < query["after_date"]:
                match = False
            if "user_id" in query and entry.user_id != query["user_id"]:
                match = False
            if "session_id" in query and entry.session_id != query["session_id"]:
                match = False
            if match:
                results.append(entry)
        results.sort(key=lambda x: (x.importance_score, x.accessed_at), reverse=True)
        return results[:limit]

    def _mirror(self, entry: MemoryEntry, record_type: str = "episodic") -> None:
        try:
            self.save_record(
                MemoryRecord(
                    id=entry.id,
                    session_id=entry.session_id,
                    user_id=entry.user_id,
                    type=record_type,
                    content=dict(entry.content),
                    metadata={"entry_type": entry.entry_type, "tags": entry.tags},
                    provenance=entry.provenance,
                    confidence=entry.importance_score,
                )
            )
        except PersistenceError as exc:
            logger.error("Failed to mirror memory %s: %s", entry.id, exc)

    def save_session_summary(self, session_context: Any) -> str:
        import uuid

        summary_content = {
            "user_id": session_context.user_id,
            "vertical": session_context.vertical,
            "duration": (
                session_context.last_activity - session_context.created_at
            ).total_seconds(),
            "tasks_completed": session_context.current_task,
            "objects_interacted": session_context.active_objects[:5],
            "conversation_turns": len(session_context.conversation_history),
        }
        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type="session",
            content=summary_content,
            importance_score=0.7,
            tags=[session_context.vertical, "session"],
            session_id=session_context.session_id,
            user_id=session_context.user_id,
            provenance="session_summary",
        )
        self.add_long_term(entry)
        self._mirror(entry, "episodic")
        logger.debug("Saved session summary: %s", entry.id)
        return entry.id

    def save_interaction(self, user_id: str, modality: str, input_data: Any, result: Any) -> str:
        import uuid

        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type="interaction",
            content={
                "user_id": user_id,
                "modality": modality,
                "input": str(input_data)[:500],
                "result": str(result)[:500],
            },
            importance_score=0.3,
            tags=[modality, "interaction"],
            user_id=user_id,
            provenance=f"processor:{modality}",
        )
        self.add_short_term(entry)
        self._mirror(entry, "episodic")
        return entry.id

    def save_learned_pattern(
        self,
        pattern_type: str,
        pattern_data: dict[str, Any],
        vertical: str | None = None,
    ) -> str:
        import uuid

        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type="learned_pattern",
            content=pattern_data,
            importance_score=0.8,
            tags=[pattern_type, "learned"] + ([vertical] if vertical else []),
            provenance="learning",
        )
        self.add_long_term(entry)
        self._mirror(entry, "semantic")
        logger.info("Saved learned pattern: %s", pattern_type)
        return entry.id

    def save_object_memory(
        self,
        object_id: str,
        object_data: dict[str, Any],
        user_id: str | None = None,
    ) -> str:
        import uuid

        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type="object",
            content={"object_id": object_id, "user_id": user_id, **object_data},
            importance_score=0.6,
            tags=["object", object_id],
            user_id=user_id or "",
            provenance="vision",
        )
        self.add_long_term(entry)
        self._mirror(entry, "semantic")
        return entry.id

    def update_importance(
        self, memory_id: str, new_score: float, from_long_term: bool = False
    ) -> bool:
        entry = self.get_memory(memory_id, from_long_term)
        if not entry:
            return False
        entry.importance_score = min(1.0, max(0.0, new_score))
        return True

    def get_user_preferences(self, user_id: str) -> dict[str, Any]:
        preferences: dict[str, Any] = {}
        patterns = self.search_memories(
            {"entry_type": "learned_pattern", "tags": ["user_preference"]},
            from_long_term=True,
            limit=50,
        )
        for pattern in patterns:
            if pattern.content.get("user_id") == user_id:
                pref_type = pattern.content.get("preference_type")
                if pref_type:
                    preferences[pref_type] = pattern.content.get("value")
        return preferences

    def clear_short_term(self):
        self.short_term_memory.clear()
        logger.info("Short-term memory cleared")

    def get_stats(self) -> dict[str, Any]:
        return {
            "short_term_count": len(self.short_term_memory),
            "long_term_count": len(self.long_term_memory),
            "short_term_types": self._count_by_type(self.short_term_memory),
            "long_term_types": self._count_by_type(self.long_term_memory),
            "backend_count": self.backend_count(),
        }

    def _count_by_type(self, store: dict[str, MemoryEntry]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for entry in store.values():
            counts[entry.entry_type] = counts.get(entry.entry_type, 0) + 1
        return counts

    @staticmethod
    def entry_record_type(entry_type: str) -> str:
        return _ENTRY_TO_RECORD.get(entry_type, "episodic")
