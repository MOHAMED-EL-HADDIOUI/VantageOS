"""Human approval workflow for risky actions.

Flow: ``request()`` -> PENDING -> ``approve()`` / ``reject()``. Requests
expire after ``ttl_seconds``. Decision callbacks let the runtime resume the
gated action exactly once.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from typing import Any

from src.core.contracts import ApprovalRequest, ApprovalState, utcnow
from src.core.errors import ApprovalDeniedError

logger = logging.getLogger(__name__)


class ApprovalManager:
    def __init__(self, ttl_seconds: float = 3600.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._requests: dict[str, ApprovalRequest] = {}
        self._callbacks: dict[str, list[Callable[[ApprovalRequest], Any]]] = {}
        self._lock = threading.Lock()

    def request(
        self,
        action_id: str,
        session_id: str,
        summary: str,
        expires_in_seconds: float | None = None,
    ) -> ApprovalRequest:
        request = ApprovalRequest(
            action_id=action_id,
            session_id=session_id,
            summary=summary,
            expires_in_seconds=expires_in_seconds or self.ttl_seconds,
        )
        with self._lock:
            self._requests[request.id] = request
        logger.info("Approval requested: %s (%s)", request.id, summary)
        return request

    def get(self, approval_id: str) -> ApprovalRequest | None:
        with self._lock:
            request = self._requests.get(approval_id)
        if request is None:
            return None
        if request.state == ApprovalState.PENDING and self._expired(request):
            request.state = ApprovalState.EXPIRED
        return request

    def pending_for_session(self, session_id: str) -> list[ApprovalRequest]:
        self.expire_overdue()
        with self._lock:
            return [
                r
                for r in self._requests.values()
                if r.session_id == session_id and r.state == ApprovalState.PENDING
            ]

    def on_decision(self, approval_id: str, callback: Callable[[ApprovalRequest], Any]) -> None:
        with self._lock:
            self._callbacks.setdefault(approval_id, []).append(callback)

    async def approve(self, approval_id: str, decided_by: str = "user") -> ApprovalRequest:
        request = self._resolve(approval_id)
        request.state = ApprovalState.APPROVED
        request.decided_at = utcnow()
        request.decided_by = decided_by
        logger.info("Approval granted: %s", approval_id)
        await self._notify(request)
        return request

    async def reject(self, approval_id: str, decided_by: str = "user") -> ApprovalRequest:
        request = self._resolve(approval_id)
        request.state = ApprovalState.REJECTED
        request.decided_at = utcnow()
        request.decided_by = decided_by
        logger.info("Approval rejected: %s", approval_id)
        await self._notify(request)
        return request

    def require_approved(self, approval_id: str) -> ApprovalRequest:
        """Return the request if approved, else raise a typed error."""
        request = self.get(approval_id)
        if request is None:
            raise ApprovalDeniedError(f"Unknown approval: {approval_id}", approval_id)
        if request.state == ApprovalState.REJECTED:
            raise ApprovalDeniedError(f"Approval rejected: {approval_id}", approval_id)
        if request.state == ApprovalState.EXPIRED:
            raise ApprovalDeniedError(f"Approval expired: {approval_id}", approval_id)
        if request.state != ApprovalState.APPROVED:
            from src.core.errors import ApprovalRequiredError

            raise ApprovalRequiredError(f"Approval still pending: {approval_id}", approval_id)
        return request

    def expire_overdue(self) -> int:
        count = 0
        with self._lock:
            for request in self._requests.values():
                if request.state == ApprovalState.PENDING and self._expired(request):
                    request.state = ApprovalState.EXPIRED
                    count += 1
        return count

    # -- internals -----------------------------------------------------
    def _expired(self, request: ApprovalRequest) -> bool:
        age = (utcnow() - request.requested_at).total_seconds()
        return age > request.expires_in_seconds

    def _resolve(self, approval_id: str) -> ApprovalRequest:
        from src.core.errors import ApprovalDeniedError as Denied

        request = self.get(approval_id)
        if request is None:
            raise Denied(f"Unknown approval: {approval_id}", approval_id)
        if request.state != ApprovalState.PENDING:
            raise Denied(f"Approval {approval_id} already {request.state.value}", approval_id)
        return request

    async def _notify(self, request: ApprovalRequest) -> None:
        with self._lock:
            callbacks = list(self._callbacks.pop(request.id, []))
        for callback in callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(request)
                else:
                    callback(request)
            except Exception as exc:  # callbacks must not break decisions
                logger.error("Approval callback failed: %s", exc)
