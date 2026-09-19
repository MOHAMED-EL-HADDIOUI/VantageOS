"""Memory backend interface shared by all stores."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.core.contracts import MemoryRecord


class MemoryBackend(ABC):
    @abstractmethod
    def save(self, record: MemoryRecord) -> str:
        """Persist a record, returning its ID."""

    @abstractmethod
    def get(self, record_id: str) -> MemoryRecord | None: ...

    @abstractmethod
    def list_session(self, session_id: str, limit: int = 100) -> list[MemoryRecord]:
        """Records for one session, newest first."""

    @abstractmethod
    def search(
        self,
        user_id: str | None = None,
        type: str | None = None,  # noqa: A002 - filter name
        limit: int = 50,
    ) -> list[MemoryRecord]: ...

    @abstractmethod
    def delete(self, record_id: str) -> bool: ...

    @abstractmethod
    def purge_expired(self) -> int:
        """Remove expired records; returns count removed."""

    @abstractmethod
    def count(self) -> int: ...
