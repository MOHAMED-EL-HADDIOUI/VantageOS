"""WebSocket session streaming: live runtime events + approve/reject commands."""

from __future__ import annotations

import json
import logging
from contextlib import suppress
from typing import Any

logger = logging.getLogger(__name__)


async def session_websocket(websocket: Any, session_id: str, runtime: Any) -> None:
    await websocket.accept()
    try:
        runtime.context_manager.require_session(session_id)
    except Exception as exc:
        await websocket.send_json({"type": "error", "error": str(exc)})
        await websocket.close()
        return

    queue: Any = None
    try:
        import asyncio

        queue = asyncio.Queue()

        async def forward(event: Any) -> None:
            if event.session_id == session_id:
                await queue.put(
                    {
                        "type": event.type,
                        "session_id": event.session_id,
                        "payload": event.payload,
                        "timestamp": event.timestamp.isoformat(),
                        "trace_id": event.trace_id,
                    }
                )

        runtime.bus.subscribe("*", forward)
        await websocket.send_json({"type": "connected", "session_id": session_id})
        while True:
            done, pending = await asyncio.wait(
                [asyncio.create_task(websocket.receive_text()), asyncio.create_task(queue.get())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            for task in done:
                outcome = task.result()
                if isinstance(outcome, dict) and "type" in outcome and "payload" in outcome:
                    await websocket.send_json(outcome)
                elif isinstance(outcome, str):
                    reply = await _handle_command(outcome, session_id, runtime)
                    if reply is not None:
                        await websocket.send_json(reply)
    except Exception as exc:  # disconnect or transport error ends the stream
        logger.debug("WebSocket closed for %s: %s", session_id, exc)
    finally:
        with suppress(Exception):
            runtime.bus.unsubscribe("*", forward)
        with suppress(Exception):
            await websocket.close()


async def _handle_command(raw: str, session_id: str, runtime: Any) -> Any:
    try:
        command = json.loads(raw)
    except ValueError:
        return {"type": "error", "error": "invalid JSON command"}
    action = command.get("action")
    try:
        if action == "approve":
            result = await runtime.approve_action(
                command["approval_id"], session_id, command.get("decided_by", "ws")
            )
            return {"type": "approval_result", "result": result}
        if action == "reject":
            result = await runtime.reject_action(
                command["approval_id"], session_id, command.get("decided_by", "ws")
            )
            return {"type": "approval_result", "result": result}
        if action == "ping":
            return {"type": "pong"}
    except Exception as exc:  # noqa: BLE001 - reported to the client
        return {"type": "error", "error": str(exc)}
    return {"type": "error", "error": f"unknown action: {action}"}
