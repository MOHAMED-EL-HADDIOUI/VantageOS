"""Runtime metrics: counters, latency summaries, token/cost accounting."""

from __future__ import annotations

import threading
from typing import Any


class Metrics:
    """Thread-safe in-memory metrics registry."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, float] = {}
        self._latencies: dict[str, list[float]] = {}
        self._tokens_in = 0
        self._tokens_out = 0

    def inc(self, name: str, amount: float = 1.0) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0.0) + amount

    def observe(self, name: str, latency_ms: float) -> None:
        with self._lock:
            self._latencies.setdefault(name, []).append(latency_ms)

    def record_llm_usage(self, tokens_in: int, tokens_out: int, cost_per_1k: float = 0.0) -> None:
        with self._lock:
            self._tokens_in += tokens_in
            self._tokens_out += tokens_out
            self._counters["llm_cost_usd"] = (
                self._counters.get("llm_cost_usd", 0.0)
                + ((tokens_in + tokens_out) / 1000.0) * cost_per_1k
            )

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            summary: dict[str, Any] = {
                "counters": dict(self._counters),
                "llm_tokens_in": self._tokens_in,
                "llm_tokens_out": self._tokens_out,
            }
            latencies: dict[str, dict[str, float]] = {}
            for name, samples in self._latencies.items():
                ordered = sorted(samples)
                latencies[name] = {
                    "count": float(len(ordered)),
                    "avg_ms": sum(ordered) / len(ordered),
                    "p50_ms": ordered[len(ordered) // 2],
                    "p95_ms": ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))],
                    "max_ms": ordered[-1],
                }
            summary["latencies"] = latencies
            return summary
