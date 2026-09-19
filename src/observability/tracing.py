"""Tracing abstraction.

:class:`TraceContext` propagates ``trace_id`` through the pipeline today.
The :class:`Tracer` interface mirrors the OpenTelemetry span API surface so
a real OTel exporter can be plugged in later without touching call sites.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from src.core.contracts import new_id

_current_trace: ContextVar[str] = ContextVar("vantage_trace_id", default="")


class Span:
    def __init__(self, name: str, trace_id: str) -> None:
        self.name = name
        self.trace_id = trace_id
        self.attributes: dict[str, str] = {}

    def set_attribute(self, key: str, value: str) -> None:
        self.attributes[key] = value


class Tracer:
    """No-op tracer with OTel-compatible shape."""

    @contextmanager
    def span(self, name: str, trace_id: str | None = None) -> Iterator[Span]:
        tid = trace_id or _current_trace.get() or new_id()
        token = _current_trace.set(tid)
        try:
            yield Span(name, tid)
        finally:
            _current_trace.reset(token)


def current_trace_id() -> str:
    return _current_trace.get() or new_id()


tracer = Tracer()
