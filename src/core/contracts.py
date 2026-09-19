"""VantageOS domain contracts.

Typed dataclasses shared across runtime layers. All timestamps are
timezone-aware UTC; all stable identifiers are UUID hex strings unless a
caller supplies a deterministic ID (e.g. idempotency keys).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

Modality = Literal["voice", "vision", "gesture", "sensor"]

EVENT_TYPES = (
    "input.received",
    "processor.started",
    "processor.completed",
    "context.updated",
    "intent.detected",
    "plan.created",
    "tool.called",
    "tool.completed",
    "approval.requested",
    "approval.decided",
    "action.started",
    "action.completed",
    "memory.written",
    "error",
)


def utcnow() -> datetime:
    """Current UTC time (timezone-aware)."""
    return datetime.now(timezone.utc)


def new_id() -> str:
    """New random hex identifier."""
    return uuid.uuid4().hex


class RiskLevel(str, Enum):
    """Action/tool risk classification driving policy decisions."""

    READ = "read"
    LOW_RISK_WRITE = "low_risk_write"
    HIGH_RISK_WRITE = "high_risk_write"
    EXTERNAL_SIDE_EFFECT = "external_side_effect"


class ActionStatus(str, Enum):
    """Full lifecycle of an action request."""

    PROPOSED = "proposed"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ApprovalState(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


@dataclass
class Entity:
    """A typed extracted entity with provenance."""

    type: str
    value: Any
    confidence: float = 1.0
    source: str = "local"


@dataclass
class Intent:
    """Structured interpretation of user intent."""

    name: str
    entities: list[Entity] = field(default_factory=list)
    constraints: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    source: str = "local"  # 'local' | 'llm' | 'mock'

    def entity(self, type_name: str) -> Entity | None:
        for entity in self.entities:
            if entity.type == type_name:
                return entity
        return None


@dataclass
class Observation:
    """One normalized modality observation feeding fusion."""

    modality: str
    content: Any
    session_id: str = ""
    entities: list[Entity] = field(default_factory=list)
    confidence: float = 1.0
    timestamp: datetime = field(default_factory=utcnow)
    provenance: str = "local"  # provider name that produced it
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Detection:
    """Normalized visual detection."""

    label: str
    confidence: float
    bbox: list[float] | None = None  # [x1, y1, x2, y2]
    attributes: dict[str, Any] = field(default_factory=dict)
    track_id: str | None = None


@dataclass
class SensorEvent:
    """Normalized sensor reading."""

    sensor_type: str  # temperature|pressure|motion|proximity|location|device_state|battery
    value: Any
    unit: str | None = None
    timestamp: datetime = field(default_factory=utcnow)
    source: str = "device"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PlanStep:
    """One explicit step of an action plan."""

    description: str
    kind: str  # 'tool' | 'action' | 'approval' | 'memory'
    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class ActionPlan:
    id: str = field(default_factory=new_id)
    intent: str = ""
    steps: list[PlanStep] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class ActionRequest:
    """Everything the executor needs to run an action safely."""

    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=new_id)
    session_id: str = ""
    user_id: str = ""
    source: str = "runtime"
    risk: RiskLevel = RiskLevel.READ
    requires_approval: bool = False
    idempotency_key: str | None = None
    created_at: datetime = field(default_factory=utcnow)

    @classmethod
    def from_legacy(cls, action: dict[str, Any]) -> ActionRequest:
        """Build from the legacy ``{'type': ..., 'payload': ...}`` mapping."""
        return cls(
            id=str(action.get("id") or new_id()),
            type=str(action.get("type", "")),
            payload=dict(action.get("payload") or {}),
            session_id=str(action.get("session_id") or ""),
            user_id=str(action.get("user_id") or ""),
            source=str(action.get("source") or "runtime"),
            idempotency_key=action.get("idempotency_key"),
        )


@dataclass
class ToolCall:
    id: str = field(default_factory=new_id)
    tool: str = ""
    args: dict[str, Any] = field(default_factory=dict)
    session_id: str = ""
    user_id: str = ""
    authorized: bool = False
    timeout: float = 30.0
    trace_id: str = field(default_factory=new_id)


@dataclass
class ToolResult:
    success: bool
    data: Any = None
    error: str | None = None
    latency_ms: float = 0.0
    trace_id: str = ""


@dataclass
class ApprovalRequest:
    id: str = field(default_factory=new_id)
    action_id: str = ""
    session_id: str = ""
    summary: str = ""
    state: ApprovalState = ApprovalState.PENDING
    requested_at: datetime = field(default_factory=utcnow)
    decided_at: datetime | None = None
    decided_by: str = ""
    expires_in_seconds: float = 3600.0


@dataclass
class MemoryRecord:
    """One unit of stored memory with full provenance."""

    id: str = field(default_factory=new_id)
    session_id: str = ""
    user_id: str = ""
    type: str = "episodic"  # episodic|semantic|task|evidence
    content: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    provenance: str = "runtime"
    confidence: float = 0.5
    created_at: datetime = field(default_factory=utcnow)
    expires_at: datetime | None = None


@dataclass
class RuntimeEvent:
    type: str
    session_id: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=utcnow)
    trace_id: str = field(default_factory=new_id)
