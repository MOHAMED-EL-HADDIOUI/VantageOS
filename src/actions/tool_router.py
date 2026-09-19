"""Tool Router: schema-validated, permission-checked tool execution.

Every tool declares name, description, input schema, permissions, risk,
timeout, retry and idempotency policy. Execution validates arguments,
checks authorization, enforces rate limits and timeouts, and emits
lifecycle events. Unknown tools and malformed payloads fail explicitly.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from src.actions.policies import RiskLevel, classify
from src.core.contracts import ToolCall, ToolResult, new_id, utcnow
from src.core.errors import AuthorizationError, ToolError

logger = logging.getLogger(__name__)


def _type_matches(value: Any, expected: str) -> bool:
    """Check a value against a schema type name."""
    if expected == "str":
        return isinstance(value, str)
    if expected == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "float":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "bool":
        return isinstance(value, bool)
    if expected == "dict":
        return isinstance(value, dict)
    if expected == "list":
        return isinstance(value, list)
    return True


def validate_schema(
    schema: dict[str, dict[str, Any]], args: dict[str, Any], tool_name: str
) -> None:
    """Strict argument validation (raises ToolError with a clear message)."""
    for name, spec in schema.items():
        required = bool(spec.get("required", False))
        expected = spec.get("type")
        if name not in args:
            if required:
                raise ToolError(f"Tool '{tool_name}' missing required argument: '{name}'")
            continue
        if expected and not _type_matches(args[name], expected):
            raise ToolError(
                f"Tool '{tool_name}' argument '{name}' must be {expected}, "
                f"got {type(args[name]).__name__}"
            )


@dataclass
class ToolDefinition:
    """Definition of an available tool."""

    name: str
    description: str
    category: str
    handler: Callable
    parameters: dict[str, Any] = field(default_factory=dict)
    returns: dict[str, Any] = field(default_factory=dict)
    verticals: list[str] = field(default_factory=list)
    rate_limit: int | None = None
    requires_auth: bool = False
    input_schema: dict[str, dict[str, Any]] = field(default_factory=dict)
    required_permissions: list[str] = field(default_factory=list)
    risk: RiskLevel = RiskLevel.READ
    timeout: float = 30.0
    max_retries: int = 0
    idempotent: bool = True

    def __post_init__(self) -> None:
        if self.risk == RiskLevel.READ and self.name:
            object.__setattr__(self, "risk", classify(self.name))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "parameters": self.parameters,
            "returns": self.returns,
            "verticals": self.verticals,
            "risk": self.risk.value,
            "requires_auth": self.requires_auth,
        }


class ToolRouter:
    """Routes requests to tools with safety enforcement."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.tools: dict[str, ToolDefinition] = {}
        self.tools_by_category: dict[str, list[str]] = {}
        self.tools_by_vertical: dict[str, list[str]] = {}
        self.rate_limiters: dict[str, Any] = {}
        self._bus = None
        self._metrics = None
        logger.info("ToolRouter initialized")

    def attach(self, bus: Any = None, metrics: Any = None) -> None:
        self._bus = bus
        self._metrics = metrics

    def register_tool(self, tool_def: ToolDefinition):
        self.tools[tool_def.name] = tool_def
        if tool_def.category not in self.tools_by_category:
            self.tools_by_category[tool_def.category] = []
        if tool_def.name not in self.tools_by_category[tool_def.category]:
            self.tools_by_category[tool_def.category].append(tool_def.name)
        for vertical in tool_def.verticals:
            if vertical not in self.tools_by_vertical:
                self.tools_by_vertical[vertical] = []
            if tool_def.name not in self.tools_by_vertical[vertical]:
                self.tools_by_vertical[vertical].append(tool_def.name)
        if tool_def.rate_limit:
            self._setup_rate_limiter(tool_def.name, tool_def.rate_limit)
        logger.info("Registered tool: %s (%s)", tool_def.name, tool_def.category)

    def _setup_rate_limiter(self, tool_name: str, limit: int):
        self.rate_limiters[tool_name] = {
            "tokens": float(limit),
            "max_tokens": float(limit),
            "last_update": time.monotonic(),
        }

    def _check_rate_limit(self, tool_name: str) -> bool:
        if tool_name not in self.rate_limiters:
            return True
        limiter = self.rate_limiters[tool_name]
        now = time.monotonic()
        elapsed = now - limiter["last_update"]
        limiter["tokens"] = min(limiter["max_tokens"], limiter["tokens"] + elapsed)
        limiter["last_update"] = now
        if limiter["tokens"] >= 1:
            limiter["tokens"] -= 1
            return True
        return False

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self.tools.get(name)

    def get_tools_for_vertical(self, vertical: str) -> list[ToolDefinition]:
        tool_names = self.tools_by_vertical.get(vertical, [])
        return [self.tools[name] for name in tool_names if name in self.tools]

    def get_tools_by_category(self, category: str) -> list[ToolDefinition]:
        tool_names = self.tools_by_category.get(category, [])
        return [self.tools[name] for name in tool_names if name in self.tools]

    def list_tools(self, vertical: str | None = None) -> list[dict[str, Any]]:
        if vertical:
            tools = self.get_tools_for_vertical(vertical)
        else:
            tools = list(self.tools.values())
        return [tool.to_dict() for tool in tools]

    def check_authorized(self, tool: ToolDefinition, context: dict[str, Any] | None) -> None:
        context = context or {}
        if tool.requires_auth and not context.get("authenticated"):
            raise AuthorizationError(f"Authentication required for tool: {tool.name}")
        if tool.required_permissions:
            granted = set(context.get("permissions", []))
            role = context.get("role")
            if role:
                granted.add(f"role:{role}")
            missing = [p for p in tool.required_permissions if p not in granted]
            if missing:
                raise AuthorizationError(
                    f"Tool '{tool.name}' missing permissions: {', '.join(missing)}"
                )

    async def route(
        self, tool_name: str, input_data: dict[str, Any], context: dict[str, Any] | None = None
    ) -> Any:
        """Route a request (returns the raw handler result; legacy shape)."""
        return (await self.route_call(tool_name, input_data, context)).data

    async def route_call(
        self, tool_name: str, input_data: dict[str, Any], context: dict[str, Any] | None = None
    ) -> ToolResult:
        """Route a request with full tracing (returns a ToolResult)."""
        tool = self.get_tool(tool_name)
        if not tool:
            raise ToolError(f"Unknown tool: {tool_name}")
        if not self._check_rate_limit(tool_name):
            raise ToolError(f"Rate limit exceeded for tool: {tool_name}")
        self.check_authorized(tool, context)
        args = dict(input_data or {})
        validate_schema(tool.input_schema, args, tool_name)

        call = ToolCall(
            tool=tool_name,
            args=args,
            session_id=str((context or {}).get("session_id", "")),
            user_id=str((context or {}).get("user_id", "")),
            authorized=True,
            timeout=tool.timeout,
        )
        await self._emit(
            "tool.called", call.session_id, {"tool": tool_name, "trace_id": call.trace_id}
        )
        start = time.monotonic()
        attempts = 1 + (tool.max_retries if tool.idempotent else 0)
        last_error = "tool failed"
        for _ in range(attempts):
            try:
                merged = dict(args)
                if context:
                    merged["context"] = context
                if asyncio.iscoroutinefunction(tool.handler):
                    data = await asyncio.wait_for(tool.handler(**merged), timeout=tool.timeout)
                else:
                    data = await asyncio.wait_for(
                        asyncio.to_thread(tool.handler, **merged), timeout=tool.timeout
                    )
                latency_ms = (time.monotonic() - start) * 1000.0
                await self._emit(
                    "tool.completed",
                    call.session_id,
                    {"tool": tool_name, "trace_id": call.trace_id, "success": True},
                )
                if self._metrics:
                    self._metrics.inc("tool_calls")
                    self._metrics.observe("tool_latency_ms", latency_ms)
                return ToolResult(
                    success=True, data=data, latency_ms=latency_ms, trace_id=call.trace_id
                )
            except asyncio.CancelledError:
                raise
            except asyncio.TimeoutError:
                last_error = f"Tool '{tool_name}' timed out after {tool.timeout}s"
            except (AuthorizationError, ToolError):
                raise
            except Exception as exc:  # noqa: BLE001 - converted to typed result
                logger.error("Tool '%s' failed: %s", tool_name, exc)
                last_error = str(exc)
        latency_ms = (time.monotonic() - start) * 1000.0
        await self._emit(
            "tool.completed",
            call.session_id,
            {"tool": tool_name, "trace_id": call.trace_id, "success": False},
        )
        if self._metrics:
            self._metrics.inc("tool_failures")
        return ToolResult(
            success=False, error=last_error, latency_ms=latency_ms, trace_id=call.trace_id
        )

    async def chain_tools(
        self,
        tool_chain: list[dict[str, Any]],
        initial_input: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> Any:
        current_data = initial_input
        for step in tool_chain:
            tool_name = step["tool"]
            transform = step.get("transform")
            if transform:
                current_data = transform(current_data)
            result = await self.route_call(tool_name, current_data, context)
            if not result.success:
                raise ToolError(f"Chain step '{tool_name}' failed: {result.error}")
            current_data = result.data if isinstance(result.data, dict) else {"result": result.data}
        return current_data

    def create_composite_tool(
        self,
        name: str,
        description: str,
        tool_sequence: list[dict[str, Any]],
        verticals: list[str] | None = None,
    ):
        async def composite_handler(**kwargs):
            return await self.chain_tools(tool_sequence, kwargs, kwargs.get("context"))

        tool_def = ToolDefinition(
            name=name,
            description=description,
            category="composite",
            handler=composite_handler,
            verticals=verticals or [],
        )
        self.register_tool(tool_def)
        return tool_def

    async def _emit(self, type: str, session_id: str, payload: dict[str, Any]) -> None:  # noqa: A002
        if self._bus is not None:
            try:
                await self._bus.emit(type, session_id=session_id, payload=payload)
            except Exception as exc:
                logger.error("Event emission failed: %s", exc)

    def call_record(self, call: ToolCall) -> dict[str, Any]:
        return {
            "id": call.id,
            "tool": call.tool,
            "session_id": call.session_id,
            "timestamp": utcnow().isoformat(),
            "trace_id": call.trace_id or new_id(),
        }


# Common tool handlers.


async def database_query(query: str, source: str, **kwargs) -> dict[str, Any]:
    """Query a database."""
    return {"results": [], "query": query, "source": source}


async def api_call(
    endpoint: str, method: str = "GET", params: dict | None = None, **kwargs
) -> dict[str, Any]:
    """Make an API call."""
    return {"status": 200, "endpoint": endpoint, "method": method}


async def file_operation(operation: str, path: str, **kwargs) -> dict[str, Any]:
    """Perform file operations."""
    return {"success": True, "operation": operation, "path": path}


async def send_message(
    recipient: str, message: str, channel: str = "email", **kwargs
) -> dict[str, Any]:
    """Send a message via various channels."""
    return {"sent": True, "recipient": recipient, "channel": channel}


async def schedule_task(
    task_type: str, scheduled_time: str, params: dict[str, Any], **kwargs
) -> dict[str, Any]:
    """Schedule a task for later execution."""
    return {"scheduled": True, "task_type": task_type, "time": scheduled_time}
