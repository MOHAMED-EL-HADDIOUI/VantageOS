"""Memory retrieval abstraction.

Combines exact filtering, metadata filtering, and dependency-light
keyword retrieval over any :class:`MemoryBackend`. The interface is shaped
so a vector store (FAISS/Qdrant) can be attached later as another backend
without changing callers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.context.stores.base import MemoryBackend
from src.core.contracts import MemoryRecord

_WORD = re.compile(r"[a-z0-9]+")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


@dataclass
class ScoredMemory:
    record: MemoryRecord
    score: float


class MemoryRetriever:
    """Retrieve memories by filter and/or keyword relevance."""

    def __init__(self, backend: MemoryBackend) -> None:
        self._backend = backend

    def retrieve(
        self,
        query: str = "",
        *,
        user_id: str | None = None,
        session_id: str | None = None,
        type: str | None = None,  # noqa: A002
        metadata: dict[str, Any] | None = None,
        limit: int = 10,
    ) -> list[ScoredMemory]:
        if session_id:
            candidates = self._backend.list_session(session_id, limit=500)
        else:
            candidates = self._backend.search(user_id=user_id, type=type, limit=500)
        if user_id is not None and session_id:
            candidates = [r for r in candidates if r.user_id == user_id]
        if type is not None and session_id:
            candidates = [r for r in candidates if r.type == type]
        if metadata:
            candidates = [
                r for r in candidates if all(r.metadata.get(k) == v for k, v in metadata.items())
            ]
        if not query.strip():
            ordered = sorted(candidates, key=lambda r: (r.confidence, r.created_at), reverse=True)
            return [ScoredMemory(record=r, score=r.confidence) for r in ordered[:limit]]

        query_words = set(_words(query))
        scored: list[ScoredMemory] = []
        for record in candidates:
            haystack = _words(str(record.content) + " " + str(record.metadata))
            if not haystack:
                continue
            overlap = len(query_words & set(haystack))
            if overlap == 0:
                continue
            score = (overlap / len(query_words)) * 0.7 + record.confidence * 0.3
            scored.append(ScoredMemory(record=record, score=score))
        scored.sort(key=lambda s: s.score, reverse=True)
        return scored[:limit]
