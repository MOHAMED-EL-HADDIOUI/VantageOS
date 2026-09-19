"""API schemas (pydantic — interface layer only, domain stays dataclasses)."""

from typing import Any

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    user_id: str
    vertical: str = "field_technician"
    initial_context: dict[str, Any] | None = None


class InputPayload(BaseModel):
    session_id: str
    content: Any = Field(default="")
    metadata: dict[str, Any] = Field(default_factory=dict)


class ActionPayload(BaseModel):
    session_id: str
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecision(BaseModel):
    session_id: str
    decided_by: str = "user"


class ErrorResponse(BaseModel):
    error: str
    code: str


def jsonable(value: Any) -> Any:
    """Best-effort conversion of runtime objects to JSON-safe structures."""
    from dataclasses import asdict, is_dataclass
    from datetime import datetime

    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return jsonable(asdict(value))
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return str(value)


def result_summary(result: Any) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for attr in (
        "transcript",
        "intent",
        "entities",
        "confidence",
        "objects",
        "scene_description",
        "text_content",
        "gesture_type",
        "parameters",
        "events",
        "alerts",
        "actions",
        "metadata",
        "warnings",
        "provider",
        "pipeline",
    ):
        if hasattr(result, attr):
            summary[attr] = jsonable(getattr(result, attr))
    return summary


def available_verticals() -> list[str]:
    return ["field_technician", "clinician", "creative", "sales"]
