"""Multimodal OS — voice-first operating layer for verticals.

v1 runtime: session management, multimodal fusion, intent/planning pipeline,
policy-gated actions with human approval, pluggable memory (memory/SQLite),
schema-validated tools, provider abstraction, events, metrics, and tracing.

Backward-compatible usage::

    os = MultimodalOS()
    await os.initialize()
    session = await os.start_session(user_id="tech_001", vertical="field_technician")
    await os.process_voice("Show me the repair guide", session_id=session.session_id)
    await os.shutdown()
"""

from __future__ import annotations

import time
from contextlib import suppress
from typing import Any

from src.actions.action_executor import (
    ActionExecutor,
    navigate_to,
    query_data,
    send_notification,
    show_information,
)
from src.actions.tool_router import ToolRouter
from src.context.context_manager import ContextManager
from src.context.memory_store import MemoryStore
from src.core.config import Settings
from src.core.contracts import ActionRequest, Intent, MemoryRecord, new_id
from src.core.errors import ApprovalRequiredError, InitializationError, VantageError
from src.core.events import EventBus
from src.intelligence import enrich, llm_provider_from_settings, plan
from src.intelligence import intent as intent_engine
from src.multimodal.fusion import MultimodalFusionEngine
from src.observability import Metrics, configure_logging, get_logger
from src.observability.tracing import tracer
from src.processors.gesture_processor import GestureProcessor
from src.processors.sensor_processor import SensorProcessor
from src.processors.vision_processor import VisionProcessor
from src.processors.voice_processor import VoiceProcessor
from src.tools.catalog import build_catalog, default_permissions

__version__ = "1.0.0"
__author__ = "Multimodal OS Team"

logger = get_logger(__name__)

CONTROL_INTENTS = {
    "confirm",
    "cancel",
    "greet",
    "help",
    "action_stop",
    "action_pause",
    "action_resume",
}


class MultimodalOS:
    """Main entry point: unified sessions, multimodal input, safe actions."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.settings: Settings | None = None
        self.bus = EventBus()
        self.metrics = Metrics()
        self.fusion = MultimodalFusionEngine()
        self.orchestrator: Any = None
        self.context_manager: Any = None
        self.memory_store: Any = None
        self.action_executor: Any = None
        self.tool_router: Any = None
        self.processors: dict[str, Any] = {}
        self.integrations: dict[str, Any] = {}
        self.llm: Any = None
        self._pending_plans: dict[str, dict[str, Any]] = {}
        self._initialized = False

    # -- lifecycle ------------------------------------------------------
    async def initialize(self):
        """Initialize all OS components (must run before anything else)."""
        self.settings = Settings.load(self.config)
        configure_logging(self.settings.log_level)

        self.memory_store = MemoryStore(
            {
                **self.settings.section("memory"),
                "storage": self.settings.storage,
                "db_path": self.settings.db_path,
                "memory_ttl": self.settings.memory_ttl,
            }
        )
        await self.memory_store.initialize()

        self.context_manager = ContextManager(
            {
                **self.settings.section("context"),
                "context_ttl": self.settings.session_ttl,
            }
        )
        await self.context_manager.initialize(self.memory_store)

        from src.core.orchestrator import MultimodalOrchestrator

        self.orchestrator = MultimodalOrchestrator(self.settings.section("orchestrator"))
        self.orchestrator.attach(self.bus)
        await self.orchestrator.initialize()

        self.action_executor = ActionExecutor(self.settings.section("actions"))
        self.tool_router = ToolRouter(self.settings.section("tools"))
        self.action_executor.attach(self.bus, self.metrics)
        self.tool_router.attach(self.bus, self.metrics)

        self._register_default_actions()
        self.integrations = build_catalog(self.tool_router)

        await self._initialize_processors()
        for modality, processor in self.processors.items():
            self.orchestrator.register_processor(modality, processor)

        self.llm = llm_provider_from_settings(self.settings)
        self.bus.subscribe("*", self._trail_event)
        self._initialized = True
        logger.info("MultimodalOS initialized successfully")

    def _register_default_actions(self):
        """Register default action handlers."""
        self.action_executor.register_action(
            name="show_information",
            description="Display information to user",
            handler=show_information,
        )
        self.action_executor.register_action(
            name="navigate_to", description="Navigate to a location", handler=navigate_to
        )
        self.action_executor.register_action(
            name="query_data", description="Query a data source", handler=query_data
        )
        self.action_executor.register_action(
            name="send_notification", description="Send a notification", handler=send_notification
        )

    async def _initialize_processors(self):
        """Initialize input processors with configured providers."""
        assert self.settings is not None
        voice_config = {"provider": self.settings.speech_provider, **self.settings.section("voice")}
        self.processors["voice"] = VoiceProcessor(voice_config)
        await self.processors["voice"].initialize()

        vision_config = {
            "provider": self.settings.vision_provider,
            **self.settings.section("vision"),
        }
        self.processors["vision"] = VisionProcessor(vision_config)
        await self.processors["vision"].initialize()

        gesture_config = {
            "provider": self.settings.gesture_provider,
            **self.settings.section("gesture"),
        }
        self.processors["gesture"] = GestureProcessor(gesture_config)
        await self.processors["gesture"].initialize()

        self.processors["sensor"] = SensorProcessor(self.settings.section("sensor"))
        await self.processors["sensor"].initialize()

    def _require_init(self) -> None:
        if not self._initialized:
            raise InitializationError("OS not initialized. Call initialize() first.")

    # -- sessions ---------------------------------------------------------
    async def start_session(
        self, user_id: str, vertical: str, initial_context: dict[str, Any] | None = None
    ):
        self._require_init()
        return self.context_manager.create_session(
            user_id=user_id, vertical=vertical, initial_context=initial_context
        )

    async def end_session(self, session_id: str) -> bool:
        self._require_init()
        self.fusion.clear(session_id)
        return self.context_manager.end_session(session_id)

    # -- input pipeline ----------------------------------------------------
    async def process_voice(self, audio_or_text: Any, session_id: str | None = None) -> Any:
        return await self._process("voice", audio_or_text, session_id)

    async def process_vision(self, image_data: Any, session_id: str | None = None) -> Any:
        return await self._process("vision", image_data, session_id)

    async def process_gesture(self, gesture_data: Any, session_id: str | None = None) -> Any:
        return await self._process("gesture", gesture_data, session_id)

    async def process_sensor(self, sensor_data: Any, session_id: str | None = None) -> Any:
        return await self._process("sensor", sensor_data, session_id)

    async def _process(self, modality: str, content: Any, session_id: str | None) -> Any:
        from src.core.orchestrator import MultimodalInput

        self._require_init()
        session = self.context_manager.require_session(session_id) if session_id else None
        sid = session.session_id if session else ""
        with tracer.span(f"process.{modality}"):
            start = time.monotonic()
            self.orchestrator.context_state = self._bridge(session)
            result = await self.orchestrator.process_input(
                MultimodalInput(modality=modality, content=content, session_id=sid)
            )
            if result is None or session is None:
                return result
            pipeline = await self._run_pipeline(modality, result, session)
            with suppress(AttributeError):
                result.pipeline = pipeline  # type: ignore[attr-defined]
            latency_ms = (time.monotonic() - start) * 1000.0
            self.metrics.inc("inputs_processed")
            self.metrics.observe(f"{modality}_latency_ms", latency_ms)
            return result

    async def _run_pipeline(self, modality: str, result: Any, session: Any) -> dict[str, Any]:
        start = time.monotonic()
        processor = self.processors[modality]
        observation = processor.observation(result, session.session_id)
        fused = self.fusion.observe(session.session_id, observation)
        if getattr(result, "intent_detail", None) is not None:
            intent = result.intent_detail
            text = self._result_text(modality, result)
        else:
            text = self._result_text(modality, result)
            intent = intent_engine.parse(text, vertical=session.vertical)
            if modality != "voice":
                # Processor gesture/vision mappings beat generic text parsing.
                proc_intent = getattr(result, "intent", "") or ""
                if proc_intent and intent.name in ("unknown", "general_query", "query"):
                    intent = Intent(
                        name=proc_intent,
                        entities=intent.entities,
                        confidence=getattr(result, "confidence", 0.5),
                        source="processor",
                    )
        enriched = enrich(
            intent,
            user_id=session.user_id,
            session_id=session.session_id,
            vertical=session.vertical,
            current_task=session.current_task or "",
            text=text,
            fused=fused,
            preferences=self.memory_store.get_user_preferences(session.user_id),
        )
        await self.bus.emit(
            "intent.detected",
            session_id=session.session_id,
            payload={"intent": enriched.name, "confidence": intent.confidence},
        )
        action_plan = plan(enriched)
        await self.bus.emit(
            "plan.created",
            session_id=session.session_id,
            payload={"intent": action_plan.intent, "steps": len(action_plan.steps)},
        )
        self.metrics.observe("planning_latency_ms", (time.monotonic() - start) * 1000.0)

        session.add_to_history(
            {
                "modality": modality,
                "intent": enriched.name,
                "content": self._result_text(modality, result),
            }
        )
        self.context_manager.update_modality_context(
            session.session_id, modality, {"intent": enriched.name}
        )
        if enriched.name not in CONTROL_INTENTS:
            self.context_manager.set_current_task(session.session_id, enriched.name)
        self.fusion.set_task(session.session_id, enriched.name)

        context = self._execution_context(session)
        summary = await self._run_plan(action_plan.steps, enriched, session, context)
        self.memory_store.save_record(
            MemoryRecord(
                session_id=session.session_id,
                user_id=session.user_id,
                type="episodic",
                content={
                    "modality": modality,
                    "intent": enriched.name,
                    "confidence": intent.confidence,
                    "summary": summary,
                },
                provenance=f"pipeline:{modality}",
                confidence=intent.confidence,
            )
        )
        await self.bus.emit(
            "memory.written", session_id=session.session_id, payload={"intent": enriched.name}
        )
        summary["intent"] = enriched.name
        summary["plan_steps"] = len(action_plan.steps)
        return summary

    async def _run_plan(
        self, steps: list[Any], enriched: Any, session: Any, context: dict[str, Any]
    ) -> dict[str, Any]:
        from src.core.contracts import ActionRequest

        executed: list[dict[str, Any]] = []
        for index, step in enumerate(steps):
            if step.kind == "memory":
                self.memory_store.save_record(
                    MemoryRecord(
                        session_id=session.session_id,
                        user_id=session.user_id,
                        type="task",
                        content={"kind": step.name, "intent": enriched.name, "args": step.args},
                        provenance="planner",
                        confidence=enriched.intent.confidence,
                    )
                )
                executed.append({"step": step.description, "tool": step.name, "status": "recorded"})
            elif step.kind == "approval":
                action_id = new_id()
                approval = self.action_executor.approvals.request(
                    action_id=action_id,
                    session_id=session.session_id,
                    summary=f"{step.description}: {step.args}",
                )
                self.context_manager.track_approval(session.session_id, approval.id)
                self._pending_plans[approval.id] = {
                    "steps": steps[index + 1 :],
                    "intent": enriched.name,
                    "session_id": session.session_id,
                }
                await self.bus.emit(
                    "approval.requested",
                    session_id=session.session_id,
                    payload={"approval_id": approval.id, "summary": approval.summary},
                )
                return {
                    "status": "awaiting_approval",
                    "approval_id": approval.id,
                    "summary": approval.summary,
                    "executed": executed,
                }
            elif step.kind == "action":
                target = step.name
                if self.action_executor.registry.get_action(target):
                    request = ActionRequest(
                        type=target,
                        payload=dict(step.args),
                        session_id=session.session_id,
                        user_id=session.user_id,
                        source="planner",
                    )
                    try:
                        action_result = await self.action_executor.execute_request(
                            request, context=context, session_id=session.session_id, confirmed=True
                        )
                    except VantageError as exc:
                        return {
                            "status": "failed",
                            "error": str(exc),
                            "executed": executed,
                        }
                    executed.append(
                        {
                            "step": step.description,
                            "tool": step.name,
                            "status": "ok" if action_result.success else "failed",
                        }
                    )
                    session.add_action({"type": target, "success": action_result.success})
                    if not action_result.success:
                        return {
                            "status": "failed",
                            "error": action_result.error,
                            "executed": executed,
                        }
                else:
                    try:
                        tool_result = await self.tool_router.route_call(
                            target, dict(step.args), context
                        )
                    except VantageError as exc:
                        return {"status": "failed", "error": str(exc), "executed": executed}
                    executed.append(
                        {
                            "step": step.description,
                            "tool": step.name,
                            "status": "ok" if tool_result.success else "failed",
                        }
                    )
                    if not tool_result.success:
                        return {
                            "status": "failed",
                            "error": tool_result.error,
                            "executed": executed,
                        }
            else:  # tool
                try:
                    tool_result = await self.tool_router.route_call(
                        target_step_name(step), dict(step.args), context
                    )
                except VantageError as exc:
                    return {"status": "failed", "error": str(exc), "executed": executed}
                executed.append(
                    {
                        "step": step.description,
                        "tool": step.name,
                        "status": "ok" if tool_result.success else "failed",
                    }
                )
                session.add_action({"type": f"tool:{step.name}", "success": tool_result.success})
                if not tool_result.success:
                    return {"status": "failed", "error": tool_result.error, "executed": executed}
        return {"status": "completed", "executed": executed}

    # -- actions & approvals -------------------------------------------------
    async def execute_action(
        self,
        action_type: str,
        payload: dict[str, Any],
        session_id: str | None = None,
        approval_id: str = "",
    ) -> Any:
        """Execute an action; high-risk actions raise ApprovalRequiredError."""
        from src.actions.policies import requires_approval

        self._require_init()
        session = self.context_manager.require_session(session_id) if session_id else None
        context = self._execution_context(session) if session else None
        policy = self.action_executor.policies.policy_for(action_type)
        if policy.requires_approval or requires_approval(policy.risk):
            if approval_id:
                self.action_executor.approvals.require_approved(approval_id)
                if session:
                    self.context_manager.track_approval(
                        session.session_id, approval_id, remove=True
                    )
                request = ActionRequest(
                    type=action_type,
                    payload=dict(payload),
                    session_id=session.session_id if session else "",
                    user_id=session.user_id if session else "",
                    source="api",
                    risk=policy.risk,
                )
                return await self.action_executor.execute_request(
                    request, context=context, session_id=request.session_id, confirmed=True
                )
            approval = self.action_executor.approvals.request(
                action_id=new_id(),
                session_id=session.session_id if session else "",
                summary=f"{action_type}: {payload}",
            )
            if session:
                self.context_manager.track_approval(session.session_id, approval.id)
            await self.bus.emit(
                "approval.requested",
                session_id=approval.session_id,
                payload={"approval_id": approval.id, "summary": approval.summary},
            )
            raise ApprovalRequiredError(
                f"Action '{action_type}' requires approval (id: {approval.id})", approval.id
            )
        request = ActionRequest(
            type=action_type,
            payload=dict(payload),
            session_id=session.session_id if session else "",
            user_id=session.user_id if session else "",
            source="api",
            risk=policy.risk,
        )
        return await self.action_executor.execute_request(
            request, context=context, session_id=request.session_id
        )

    async def approve_action(
        self, approval_id: str, session_id: str, decided_by: str = "user"
    ) -> dict[str, Any]:
        """Approve a request and resume any gated plan."""
        self._require_init()
        session = self.context_manager.require_session(session_id)
        await self.action_executor.approvals.approve(approval_id, decided_by)
        self.context_manager.track_approval(session.session_id, approval_id, remove=True)
        await self.bus.emit(
            "approval.decided",
            session_id=session.session_id,
            payload={"approval_id": approval_id, "decision": "approved"},
        )
        pending = self._pending_plans.pop(approval_id, None)
        if not pending:
            return {"status": "approved", "approval_id": approval_id}
        context = self._execution_context(session)
        context["idempotency_key"] = f"{session.session_id}:{approval_id}"
        resumed = await self._run_plan(
            pending["steps"],
            _ResumedIntent(pending["intent"]),
            session,
            context,
        )
        resumed["approval_id"] = approval_id
        return resumed

    async def reject_action(
        self, approval_id: str, session_id: str, decided_by: str = "user"
    ) -> dict[str, Any]:
        self._require_init()
        session = self.context_manager.require_session(session_id)
        await self.action_executor.approvals.reject(approval_id, decided_by)
        self.context_manager.track_approval(session.session_id, approval_id, remove=True)
        self._pending_plans.pop(approval_id, None)
        await self.bus.emit(
            "approval.decided",
            session_id=session.session_id,
            payload={"approval_id": approval_id, "decision": "rejected"},
        )
        return {"status": "rejected", "approval_id": approval_id}

    # -- inspection ------------------------------------------------------------
    def health(self) -> dict[str, Any]:
        settings = self.settings
        return {
            "status": "ok" if self._initialized else "starting",
            "version": __version__,
            "runtime": "asyncio",
            "storage": settings.storage if settings else "memory",
            "providers": {
                "llm": settings.llm_provider if settings else "mock",
                "speech": settings.speech_provider if settings else "mock",
                "vision": settings.vision_provider if settings else "mock",
                "gesture": settings.gesture_provider if settings else "mock",
            },
        }

    def ready(self) -> dict[str, Any]:
        ready = bool(self._initialized and self.orchestrator and self.orchestrator._running)
        return {"ready": ready, "initialized": self._initialized}

    def get_metrics(self) -> dict[str, Any]:
        return self.metrics.snapshot()

    def list_tools(self, vertical: str | None = None) -> list[dict[str, Any]]:
        self._require_init()
        return self.tool_router.list_tools(vertical)

    def list_verticals(self) -> list[str]:
        return ["field_technician", "clinician", "creative", "sales"]

    def session_snapshot(self, session_id: str) -> dict[str, Any]:
        self._require_init()
        snapshot = self.context_manager.snapshot(session_id)
        snapshot["fused"] = {
            "entities": [
                {"type": e.type, "value": e.value, "confidence": e.confidence}
                for e in self.fusion.get_fused(session_id).entities
            ]
        }
        return snapshot

    async def shutdown(self):
        """Shutdown the OS gracefully."""
        if self.memory_store:
            try:
                await self.memory_store.save_to_persistence()
            except Exception as exc:  # noqa: BLE001 - shutdown must not crash
                logger.error("Persistence flush failed on shutdown: %s", exc)
        if self.orchestrator:
            await self.orchestrator.shutdown()
        self._initialized = False

    # -- internals ---------------------------------------------------------------
    def _bridge(self, session: Any) -> Any:
        from src.core.orchestrator import ContextState

        if session is None:
            return None
        return ContextState(
            session_id=session.session_id,
            active_objects=list(session.active_objects),
            conversation_history=list(session.conversation_history),
            environment_context={"user_id": session.user_id, "vertical": session.vertical},
            current_task=session.current_task,
            user_intent=session.user_intent,
        )

    def _execution_context(self, session: Any) -> dict[str, Any]:
        relevant = self.context_manager.get_relevant_context(session.session_id)
        return {
            **relevant,
            "user_id": session.user_id,
            "authenticated": True,
            "role": session.vertical,
            "permissions": default_permissions(session.vertical),
        }

    def _result_text(self, modality: str, result: Any) -> str:
        if modality == "voice":
            return getattr(result, "transcript", "") or ""
        if modality == "vision":
            return getattr(result, "scene_description", "") or ""
        if modality == "gesture":
            return f"gesture:{getattr(result, 'gesture_type', '')}"
        if modality == "sensor":
            events = getattr(result, "events", [])
            return ",".join(f"{e.sensor_type}={e.value}" for e in events)
        return ""

    async def _trail_event(self, event: Any) -> None:
        try:
            session = (
                self.context_manager.get_session(event.session_id) if event.session_id else None
            )
        except Exception:  # noqa: BLE001 - observability only
            session = None
        if session is not None:
            session.add_event({"type": event.type, "payload": event.payload})


class _ResumedIntent:
    """Minimal intent duck-type for resuming a gated plan."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.intent = Intent(name=name, confidence=1.0, source="approval")
        self._entities: list[Any] = []

    @property
    def entities(self) -> list[Any]:
        return self._entities

    @property
    def active_object(self) -> dict[str, str]:
        return {}


def target_step_name(step: Any) -> str:
    return step.name


from src.core.orchestrator import (  # noqa: E402 - public re-exports
    ContextState,
    MultimodalInput,
    MultimodalOrchestrator,
)

__all__ = [
    "MultimodalOS",
    "MultimodalOrchestrator",
    "MultimodalInput",
    "ContextState",
    "VoiceProcessor",
    "VisionProcessor",
    "GestureProcessor",
    "ContextManager",
    "MemoryStore",
    "ActionExecutor",
    "ToolRouter",
]
