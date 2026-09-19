"""Structured logging for VantageOS.

JSON log lines carry ``timestamp level session_id user_id request_id
trace_id event latency_ms status`` so sessions can be traced end to end.
Secrets are redacted by key name before emission.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

_REDACTED_KEYS = {"api_key", "authorization", "token", "secret", "password"}
_configured = False


def redact(value: Any) -> Any:
    """Recursively replace secret values with ``***``."""
    if isinstance(value, dict):
        return {
            key: "***" if key.lower() in _REDACTED_KEYS else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in ("session_id", "user_id", "request_id", "trace_id", "event"):
            value = getattr(record, field, None)
            if value:
                payload[field] = value
        latency = getattr(record, "latency_ms", None)
        if latency is not None:
            payload["latency_ms"] = latency
        status = getattr(record, "status", None)
        if status:
            payload["status"] = status
        return json.dumps(redact(payload), default=str)


def configure_logging(level: str = "INFO") -> None:
    """Install the JSON handler once (idempotent)."""
    global _configured
    if _configured:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    _configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def log_event(
    logger: logging.Logger,
    level: int,
    message: str,
    *,
    session_id: str = "",
    user_id: str = "",
    trace_id: str = "",
    event: str = "",
    latency_ms: float | None = None,
    status: str = "",
) -> None:
    extra: dict[str, Any] = {}
    if session_id:
        extra["session_id"] = session_id
    if user_id:
        extra["user_id"] = user_id
    if trace_id:
        extra["trace_id"] = trace_id
    if event:
        extra["event"] = event
    if latency_ms is not None:
        extra["latency_ms"] = latency_ms
    if status:
        extra["status"] = status
    logger.log(level, message, extra=extra)
