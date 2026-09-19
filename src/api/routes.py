"""REST routes — thin handlers over the shared domain runtime.

No business logic lives here; every handler delegates to ``MultimodalOS``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from src.api.schemas import (
    ActionPayload,
    ApprovalDecision,
    InputPayload,
    SessionCreate,
    available_verticals,
    jsonable,
    result_summary,
)
from src.core.errors import (
    ApprovalDeniedError,
    ApprovalRequiredError,
    SessionError,
    ToolError,
    ValidationError,
    VantageError,
)

router = APIRouter()


def _runtime(request: Request) -> Any:
    return request.app.state.runtime


def _error(status: int, error: str, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "code": code})


@router.get("/health")
async def health(request: Request) -> Any:
    return _runtime(request).health()


@router.get("/ready")
async def ready(request: Request) -> Any:
    status = _runtime(request).ready()
    if not status.get("ready"):
        return _error(503, "runtime not ready", "not_ready")
    return status


@router.post("/sessions", status_code=201)
async def create_session(body: SessionCreate, request: Request) -> Any:
    runtime = _runtime(request)
    if body.vertical not in available_verticals():
        return _error(422, f"unknown vertical: {body.vertical}", "validation_error")
    session = await runtime.start_session(
        user_id=body.user_id, vertical=body.vertical, initial_context=body.initial_context
    )
    return jsonable(session.to_dict())


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, request: Request) -> Any:
    try:
        return jsonable(_runtime(request).session_snapshot(session_id))
    except SessionError as exc:
        return _error(404, str(exc), "session_error")


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, request: Request) -> Any:
    ok = await _runtime(request).end_session(session_id)
    if not ok:
        return _error(404, f"unknown session: {session_id}", "session_error")
    return {"deleted": True, "session_id": session_id}


@router.get("/sessions/{session_id}/context")
async def session_context(session_id: str, request: Request) -> Any:
    try:
        return jsonable(_runtime(request).session_snapshot(session_id))
    except SessionError as exc:
        return _error(404, str(exc), "session_error")


@router.get("/sessions/{session_id}/events")
async def session_events(session_id: str, request: Request, limit: int = 50) -> Any:
    try:
        snapshot = _runtime(request).session_snapshot(session_id)
    except SessionError as exc:
        return _error(404, str(exc), "session_error")
    return {"events": snapshot.get("recent_events", [])[-limit:]}


@router.get("/sessions/{session_id}/memory")
async def session_memory(session_id: str, request: Request, limit: int = 50) -> Any:
    runtime = _runtime(request)
    try:
        runtime.context_manager.require_session(session_id)
    except SessionError as exc:
        return _error(404, str(exc), "session_error")
    records = runtime.memory_store.list_session_memories(session_id, limit=limit)
    return {"memories": [jsonable(r.__dict__) for r in records]}


async def _process(request: Request, modality: str, body: InputPayload) -> Any:
    runtime = _runtime(request)
    try:
        method = getattr(runtime, f"process_{modality}")
        result = await method(body.content, session_id=body.session_id)
    except SessionError as exc:
        return _error(404, str(exc), "session_error")
    except VantageError as exc:
        return _error(422, str(exc), "runtime_error")
    if result is None:
        return _error(422, f"no processor for modality: {modality}", "validation_error")
    return result_summary(result)


@router.post("/inputs/voice")
async def input_voice(body: InputPayload, request: Request) -> Any:
    return await _process(request, "voice", body)


@router.post("/inputs/vision")
async def input_vision(body: InputPayload, request: Request) -> Any:
    return await _process(request, "vision", body)


@router.post("/inputs/gesture")
async def input_gesture(body: InputPayload, request: Request) -> Any:
    return await _process(request, "gesture", body)


@router.post("/inputs/sensor")
async def input_sensor(body: InputPayload, request: Request) -> Any:
    return await _process(request, "sensor", body)


@router.post("/actions/execute")
async def execute_action(body: ActionPayload, request: Request) -> Any:
    from src.actions.action_executor import ActionResult

    try:
        result = await _runtime(request).execute_action(
            body.type, body.payload, session_id=body.session_id
        )
    except ApprovalRequiredError as exc:
        return JSONResponse(
            status_code=202,
            content={"status": "awaiting_approval", "approval_id": exc.approval_id},
        )
    except (SessionError, ValidationError) as exc:
        return _error(404 if isinstance(exc, SessionError) else 422, str(exc), "request_error")
    if isinstance(result, ActionResult):
        return {
            "success": result.success,
            "action_type": result.action_type,
            "result_data": jsonable(result.result_data),
            "error": result.error,
        }
    return jsonable(result)


@router.post("/approvals/{approval_id}/approve")
async def approve(approval_id: str, body: ApprovalDecision, request: Request) -> Any:
    try:
        result = await _runtime(request).approve_action(
            approval_id, body.session_id, body.decided_by
        )
    except (SessionError, ApprovalDeniedError) as exc:
        return _error(404 if isinstance(exc, SessionError) else 409, str(exc), "approval_error")
    return jsonable(result)


@router.post("/approvals/{approval_id}/reject")
async def reject(approval_id: str, body: ApprovalDecision, request: Request) -> Any:
    try:
        result = await _runtime(request).reject_action(
            approval_id, body.session_id, body.decided_by
        )
    except (SessionError, ApprovalDeniedError) as exc:
        return _error(404 if isinstance(exc, SessionError) else 409, str(exc), "approval_error")
    return jsonable(result)


@router.get("/tools")
async def list_tools(request: Request, vertical: str | None = Query(default=None)) -> Any:
    try:
        return {"tools": _runtime(request).list_tools(vertical)}
    except VantageError as exc:
        return _error(500, str(exc), "runtime_error")


@router.get("/verticals")
async def list_verticals(request: Request) -> Any:
    return {"verticals": _runtime(request).list_verticals()}


@router.get("/metrics")
async def metrics(request: Request) -> Any:
    runtime = _runtime(request)
    try:
        return runtime.get_metrics()
    except ToolError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
