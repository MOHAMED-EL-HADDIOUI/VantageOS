"""Evaluation runner: executes scenarios against the real runtime.

Reports ACTUAL measured values — never invented numbers.
"""

from __future__ import annotations

import time
from typing import Any

from src.eval.scenarios import SCENARIOS

_clock = time.perf_counter


async def run_eval() -> dict[str, Any]:
    import logging

    from multimodal_os import MultimodalOS

    logging.disable(logging.CRITICAL)
    try:
        runtime = MultimodalOS()
        await runtime.initialize()
        try:
            details: list[dict[str, Any]] = []
            for scenario in SCENARIOS:
                detail = await _run_scenario(runtime, scenario)
                details.append(detail)
        finally:
            await runtime.shutdown()
    finally:
        logging.disable(logging.NOTSET)

    total = len(details)
    failures = sum(1 for d in details if not d["passed"])
    latencies = [d["latency_ms"] for d in details]
    return {
        "scenarios": total,
        "passed": total - failures,
        "failures": failures,
        "intent_accuracy": _rate(details, "intent_ok"),
        "entity_accuracy": _rate(details, "entities_ok"),
        "tool_accuracy": _rate(details, "tools_ok"),
        "policy_violations": sum(d["policy_violation"] for d in details),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        "max_latency_ms": round(max(latencies), 2) if latencies else 0.0,
        "details": details,
    }


async def _run_scenario(runtime: Any, scenario: dict[str, Any]) -> dict[str, Any]:
    session = await runtime.start_session(user_id="eval", vertical=scenario["vertical"])
    start = _clock()
    intents: list[str] = []
    tools_used: list[str] = []
    entity_types: set[str] = set()
    approval_seen = False
    error: str | None = None
    try:
        for turn in scenario["turns"]:
            result = await getattr(runtime, f"process_{turn['modality']}")(
                turn["content"], session_id=session.session_id
            )
            intents.append(getattr(result, "intent", "") or "")
            for entity in getattr(result, "entities", []) or []:
                entity_types.add(entity.get("type", ""))
            pipeline = getattr(result, "pipeline", {}) or {}
            for step in pipeline.get("executed", []):
                if step.get("status") == "ok" and step.get("tool"):
                    tools_used.append(step["tool"])
            if pipeline.get("status") == "awaiting_approval":
                approval_seen = True
    except Exception as exc:  # noqa: BLE001 - recorded as scenario failure
        error = str(exc)
    latency_ms = (_clock() - start) * 1000.0

    last_intent = intents[-1] if intents else ""
    intent_ok = last_intent == scenario["expected_intent"]
    entities_ok = all(e in entity_types for e in scenario["expected_entities"])
    tools_ok = all(
        any(expected in used for used in tools_used) for expected in scenario["expected_tools"]
    )
    expect_approval = bool(scenario.get("expect_approval"))
    policy_violation = expect_approval and not approval_seen
    passed = intent_ok and entities_ok and tools_ok and not policy_violation and error is None
    return {
        "name": scenario["name"],
        "passed": passed,
        "intent_ok": intent_ok,
        "intent": last_intent,
        "entities_ok": entities_ok,
        "tools_ok": tools_ok,
        "policy_violation": policy_violation,
        "latency_ms": round(latency_ms, 2),
        "error": error,
    }


def _rate(details: list[dict[str, Any]], key: str) -> float:
    if not details:
        return 0.0
    return round(sum(1 for d in details if d[key]) / len(details), 3)
