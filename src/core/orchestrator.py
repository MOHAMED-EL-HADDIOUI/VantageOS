"""Multimodal Orchestrator: central input dispatcher.

Looks up the processor by ``input_data.modality``, runs it, executes any
legacy ``result.actions`` through registered handlers, and emits lifecycle
events. The full intelligence pipeline (fusion/intent/plan/tools) lives in
``MultimodalOS``; this class stays a thin, testable dispatcher.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class MultimodalInput:
    """Represents input from any modality."""

    modality: str  # 'voice', 'vision', 'gesture', 'sensor'
    content: Any
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    confidence: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)
    session_id: str = ""


@dataclass
class ContextState:
    """Current context state for the session."""

    session_id: str
    active_objects: list[dict[str, Any]] = field(default_factory=list)
    conversation_history: list[dict[str, Any]] = field(default_factory=list)
    environment_context: dict[str, Any] = field(default_factory=dict)
    user_intent: str | None = None
    current_task: str | None = None


class MultimodalOrchestrator:
    """Dispatcher between processors, context, and action handlers."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.context_state: ContextState | None = None
        self.processors: dict[str, Any] = {}
        self.action_handlers: dict[str, Any] = {}
        self._running = False
        self._bus = None
        logger.info("MultimodalOrchestrator initialized")

    def attach(self, bus: Any = None) -> None:
        self._bus = bus

    async def initialize(self):
        """Initialize all components and establish connections."""
        self._running = True
        logger.info("Orchestrator started")

    async def shutdown(self):
        """Gracefully shutdown all components."""
        self._running = False
        logger.info("Orchestrator shutdown complete")

    def register_processor(self, modality: str, processor: Any):
        self.processors[modality] = processor
        logger.info("Registered processor for modality: %s", modality)

    def register_action_handler(self, action_type: str, handler: Any):
        self.action_handlers[action_type] = handler
        logger.info("Registered action handler for: %s", action_type)

    async def process_input(self, input_data: MultimodalInput) -> Any | None:
        """Process incoming multimodal input through its processor."""
        if not self._running:
            raise RuntimeError("Orchestrator is not running")
        logger.debug("Processing %s input", input_data.modality)
        await self._emit(
            "input.received",
            getattr(input_data, "session_id", ""),
            {"modality": input_data.modality},
        )
        await self._update_context(input_data)
        processor = self.processors.get(input_data.modality)
        if not processor:
            logger.warning("No processor registered for modality: %s", input_data.modality)
            return None
        await self._emit(
            "processor.started",
            getattr(input_data, "session_id", ""),
            {"modality": input_data.modality},
        )
        result = await processor.process(input_data, self.context_state)
        await self._emit(
            "processor.completed",
            getattr(input_data, "session_id", ""),
            {"modality": input_data.modality},
        )
        if result and hasattr(result, "actions"):
            await self._execute_actions(result.actions)
        return result

    async def _update_context(self, input_data: MultimodalInput):
        if not self.context_state:
            self.context_state = ContextState(session_id=self._generate_session_id())
        self.context_state.conversation_history.append(
            {
                "timestamp": input_data.timestamp,
                "modality": input_data.modality,
                "content": input_data.content,
                "confidence": input_data.confidence,
            }
        )
        if input_data.metadata.get("environment"):
            self.context_state.environment_context.update(input_data.metadata["environment"])

    async def _execute_actions(self, actions: list[dict[str, Any]]):
        for action in actions:
            action_type = str(action.get("type"))
            handler = self.action_handlers.get(action_type)
            if handler:
                try:
                    await handler.execute(action)
                except Exception as exc:  # noqa: BLE001 - logged, dispatch continues
                    logger.error("Action execution failed: %s", exc)
            else:
                logger.warning("No handler for action type: %s", action_type)

    def _generate_session_id(self) -> str:
        import uuid

        return str(uuid.uuid4())

    async def start_session(self, user_id: str, vertical: str) -> ContextState:
        self.context_state = ContextState(session_id=self._generate_session_id())
        self.context_state.environment_context["user_id"] = user_id
        self.context_state.environment_context["vertical"] = vertical
        logger.info(
            "Started session %s for %s in %s",
            self.context_state.session_id,
            user_id,
            vertical,
        )
        return self.context_state

    def get_context(self) -> ContextState | None:
        return self.context_state

    async def _emit(self, type: str, session_id: str, payload: dict[str, Any]) -> None:  # noqa: A002
        if self._bus is not None:
            try:
                await self._bus.emit(type, session_id=session_id, payload=payload)
            except Exception as exc:
                logger.error("Event emission failed: %s", exc)
