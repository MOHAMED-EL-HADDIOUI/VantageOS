"""Internal async event bus.

Producers publish :class:`RuntimeEvent` objects; consumers subscribe by
exact event type (``"tool.called"``) or with the ``"*"`` wildcard. Handlers
may be sync or async. A handler exception never breaks the bus — it is
re-published as an ``"error"`` event.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from src.core.contracts import RuntimeEvent, utcnow

logger = logging.getLogger(__name__)

Handler = Callable[[RuntimeEvent], Any]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Handler) -> None:
        """Subscribe to one event type, or ``"*"`` for all events."""
        self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: Handler) -> bool:
        handlers = self._handlers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)
            return True
        return False

    async def publish(self, event: RuntimeEvent) -> None:
        handlers = list(self._handlers.get(event.type, []))
        handlers += list(self._handlers.get("*", []))
        for handler in handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(event)
                else:
                    handler(event)
            except Exception as exc:  # never let a consumer break the bus
                logger.error("Event handler failed for %s: %s", event.type, exc)
                if event.type != "error":
                    await self.publish(
                        RuntimeEvent(
                            type="error",
                            session_id=event.session_id,
                            payload={
                                "event": event.type,
                                "error": str(exc),
                            },
                            timestamp=utcnow(),
                            trace_id=event.trace_id,
                        )
                    )

    async def emit(
        self,
        type: str,  # noqa: A002 - matches event vocabulary
        session_id: str = "",
        payload: dict[str, Any] | None = None,
        trace_id: str = "",
    ) -> RuntimeEvent:
        from src.core.contracts import new_id

        event = RuntimeEvent(
            type=type,
            session_id=session_id,
            payload=payload or {},
            timestamp=utcnow(),
            trace_id=trace_id or new_id(),
        )
        await self.publish(event)
        return event
