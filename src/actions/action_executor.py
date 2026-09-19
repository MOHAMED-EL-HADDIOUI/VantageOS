"""Action Executor: safe, observable action execution.

Features: action registry with risk policies, full lifecycle tracking
(PROPOSED -> … -> SUCCEEDED/FAILED), human approval gates, idempotency
keys (retries never duplicate side effects), timeouts, and execution
history. Handlers may be sync or async and receive ``**payload`` with
``payload['context']`` injected.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.actions.approval import ApprovalManager
from src.actions.policies import PolicyEngine, classify
from src.core.contracts import (
    ActionRequest,
    ActionStatus,
    RiskLevel,
    ToolResult,
    new_id,
)

logger = logging.getLogger(__name__)


@dataclass
class ActionResult:
    """Result of an action execution."""

    success: bool
    action_type: str
    result_data: dict[str, Any] | None = None
    error: str | None = None
    execution_time_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ActionDefinition:
    """Definition of an executable action."""

    name: str
    description: str
    handler: Callable
    parameters: dict[str, Any] = field(default_factory=dict)
    verticals: list[str] = field(default_factory=list)
    requires_confirmation: bool = False
    timeout_seconds: float = 30.0
    risk: RiskLevel = RiskLevel.LOW_RISK_WRITE
    max_retries: int = 0


class ActionRegistry:
    """Registry for available actions."""

    def __init__(self):
        self.actions: dict[str, ActionDefinition] = {}
        self.vertical_actions: dict[str, list[str]] = {}

    def register(self, action_def: ActionDefinition):
        self.actions[action_def.name] = action_def
        for vertical in action_def.verticals:
            if vertical not in self.vertical_actions:
                self.vertical_actions[vertical] = []
            if action_def.name not in self.vertical_actions[vertical]:
                self.vertical_actions[vertical].append(action_def.name)
        logger.info("Registered action: %s", action_def.name)

    def get_action(self, name: str) -> ActionDefinition | None:
        return self.actions.get(name)

    def get_actions_for_vertical(self, vertical: str) -> list[ActionDefinition]:
        action_names = self.vertical_actions.get(vertical, [])
        return [self.actions[name] for name in action_names if name in self.actions]

    def list_actions(self) -> list[str]:
        return list(self.actions.keys())


class ActionExecutor:
    """Executes actions with policy, approval, and idempotency enforcement."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.registry = ActionRegistry()
        self.policies = PolicyEngine()
        self.approvals = ApprovalManager(ttl_seconds=float(self.config.get("approval_ttl", 3600)))
        self.execution_history: list[dict[str, Any]] = []
        self.max_history_size = self.config.get("max_history", 100)
        self.require_confirmation_types = self.config.get(
            "require_confirmation", ["delete", "purchase", "send_message"]
        )
        self._statuses: dict[str, ActionStatus] = {}
        self._idempotent_results: dict[str, ActionResult] = {}
        self._bus = None
        self._metrics = None

    def attach(self, bus: Any = None, metrics: Any = None) -> None:
        self._bus = bus
        self._metrics = metrics

    def register_action(
        self,
        name: str,
        description: str,
        handler: Callable,
        parameters: dict[str, Any] | None = None,
        verticals: list[str] | None = None,
        requires_confirmation: bool = False,
        timeout_seconds: float = 30.0,
        risk: RiskLevel | None = None,
        max_retries: int = 0,
    ):
        resolved_risk = risk or classify(name)
        action_def = ActionDefinition(
            name=name,
            description=description,
            handler=handler,
            parameters=parameters or {},
            verticals=verticals or [],
            requires_confirmation=requires_confirmation or name in self.require_confirmation_types,
            timeout_seconds=timeout_seconds,
            risk=resolved_risk,
            max_retries=max_retries,
        )
        self.registry.register(action_def)

    def get_status(self, action_id: str) -> ActionStatus | None:
        return self._statuses.get(action_id)

    async def execute(
        self,
        action: dict[str, Any],
        context: dict[str, Any] | None = None,
        confirmed: bool = False,
    ) -> ActionResult:
        """Execute an action (legacy mapping input, full lifecycle inside)."""
        request = ActionRequest.from_legacy(action)
        session_id = (context or {}).get("session_id", request.session_id)
        return await self.execute_request(
            request, context=context, session_id=session_id, confirmed=confirmed
        )

    async def execute_request(
        self,
        request: ActionRequest,
        context: dict[str, Any] | None = None,
        session_id: str = "",
        confirmed: bool = False,
    ) -> ActionResult:
        action_type = request.type
        payload = dict(request.payload)
        start_time = datetime.now()
        self._statuses[request.id] = ActionStatus.PROPOSED

        action_def = self.registry.get_action(action_type)
        if not action_def:
            self._statuses[request.id] = ActionStatus.FAILED
            return ActionResult(
                success=False, action_type=action_type, error=f"Unknown action type: {action_type}"
            )

        # Idempotency: retries with the same key replay the stored result.
        if request.idempotency_key and request.idempotency_key in self._idempotent_results:
            stored = self._idempotent_results[request.idempotency_key]
            replay = ActionResult(
                success=stored.success,
                action_type=stored.action_type,
                result_data=stored.result_data,
                error=stored.error,
                execution_time_ms=0.0,
                metadata={**stored.metadata, "duplicate": True},
            )
            logger.info("Idempotent replay for key %s", request.idempotency_key)
            return replay

        needs_confirmation = action_def.requires_confirmation or action_def.risk in (
            RiskLevel.HIGH_RISK_WRITE,
            RiskLevel.EXTERNAL_SIDE_EFFECT,
        )
        if needs_confirmation and not confirmed:
            self._statuses[request.id] = ActionStatus.AWAITING_APPROVAL
            return ActionResult(
                success=False,
                action_type=action_type,
                result_data={"requires_confirmation": True},
                metadata={"confirmation_prompt": f"Confirm {action_def.description}?"},
            )

        self._statuses[request.id] = ActionStatus.EXECUTING
        await self._emit(
            "action.started", session_id, {"action_id": request.id, "type": action_type}
        )
        attempts = 1 + (action_def.max_retries if action_def.risk == RiskLevel.READ else 0)
        last_error: str | None = None
        for attempt in range(attempts):
            try:
                result = await asyncio.wait_for(
                    self._execute_handler(action_def, payload, context),
                    timeout=action_def.timeout_seconds,
                )
                execution_time = (datetime.now() - start_time).total_seconds() * 1000
                action_result = ActionResult(
                    success=True,
                    action_type=action_type,
                    result_data=result,
                    execution_time_ms=execution_time,
                    metadata={"attempt": attempt + 1},
                )
                self._statuses[request.id] = ActionStatus.SUCCEEDED
                if request.idempotency_key:
                    self._idempotent_results[request.idempotency_key] = action_result
                self._log_execution(action_type, payload, action_result)
                await self._emit(
                    "action.completed",
                    session_id,
                    {"action_id": request.id, "type": action_type, "success": True},
                )
                if self._metrics:
                    self._metrics.inc("actions_executed")
                    self._metrics.observe("action_latency_ms", execution_time)
                return action_result
            except asyncio.CancelledError:
                self._statuses[request.id] = ActionStatus.CANCELLED
                raise
            except asyncio.TimeoutError:
                last_error = f"Action timed out after {action_def.timeout_seconds}s"
            except Exception as exc:  # noqa: BLE001 - converted to typed result
                logger.error("Action execution failed: %s", exc)
                last_error = str(exc)
        self._statuses[request.id] = ActionStatus.FAILED
        failed = ActionResult(success=False, action_type=action_type, error=last_error or "failed")
        self._log_execution(action_type, payload, failed)
        await self._emit(
            "action.completed",
            session_id,
            {"action_id": request.id, "type": action_type, "success": False},
        )
        if self._metrics:
            self._metrics.inc("actions_failed")
        return failed

    async def _execute_handler(
        self, action_def: ActionDefinition, payload: dict[str, Any], context: dict[str, Any] | None
    ) -> Any:
        if context:
            payload["context"] = context
        if asyncio.iscoroutinefunction(action_def.handler):
            return await action_def.handler(**payload)
        return action_def.handler(**payload)

    def _log_execution(self, action_type: str, payload: dict[str, Any], result: ActionResult):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "action_type": action_type,
            "payload_summary": {k: str(v)[:50] for k, v in payload.items()},
            "success": result.success,
            "execution_time_ms": result.execution_time_ms,
        }
        self.execution_history.append(entry)
        if len(self.execution_history) > self.max_history_size:
            self.execution_history = self.execution_history[-self.max_history_size :]

    async def _emit(self, type: str, session_id: str, payload: dict[str, Any]) -> None:  # noqa: A002
        if self._bus is not None:
            try:
                await self._bus.emit(type, session_id=session_id, payload=payload)
            except Exception as exc:  # observability must not break execution
                logger.error("Event emission failed: %s", exc)

    async def execute_batch(
        self,
        actions: list[dict[str, Any]],
        context: dict[str, Any] | None = None,
        stop_on_error: bool = False,
    ) -> list[ActionResult]:
        results = []
        for action in actions:
            result = await self.execute(action, context)
            results.append(result)
            if stop_on_error and not result.success:
                break
        return results

    async def execute_parallel(
        self, actions: list[dict[str, Any]], context: dict[str, Any] | None = None
    ) -> list[ActionResult]:
        tasks = [self.execute(action, context) for action in actions]
        return await asyncio.gather(*tasks)

    def get_execution_history(self, limit: int = 10) -> list[dict[str, Any]]:
        return self.execution_history[-limit:]

    def get_stats(self) -> dict[str, Any]:
        total = len(self.execution_history)
        successful = sum(1 for h in self.execution_history if h["success"])
        avg_time = 0.0
        if total > 0:
            avg_time = sum(h["execution_time_ms"] for h in self.execution_history) / total
        return {
            "total_executions": total,
            "successful": successful,
            "failed": total - successful,
            "success_rate": successful / total if total > 0 else 0,
            "avg_execution_time_ms": avg_time,
        }

    def tool_result_from(self, result: ActionResult, trace_id: str = "") -> ToolResult:
        return ToolResult(
            success=result.success,
            data=result.result_data,
            error=result.error,
            latency_ms=result.execution_time_ms,
            trace_id=trace_id or new_id(),
        )


# Common action handlers that can be reused.


async def show_information(content: str, **kwargs) -> dict[str, Any]:
    """Display information to the user."""
    return {"displayed": True, "content_length": len(content)}


async def navigate_to(location: str, **kwargs) -> dict[str, Any]:
    """Navigate to a screen/location."""
    return {"navigated": True, "location": location}


async def query_data(source: str, query: str, **kwargs) -> dict[str, Any]:
    """Query a data source."""
    return {"results": [], "source": source}


async def send_notification(message: str, channel: str = "app", **kwargs) -> dict[str, Any]:
    """Send a notification."""
    return {"sent": True, "channel": channel}
