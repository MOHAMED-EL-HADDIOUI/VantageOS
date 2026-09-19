"""Deterministic offline demo scenarios (no credentials, no network).

Each scenario drives the REAL runtime pipeline and prints the classic
[VISION]/[VOICE]/[REASONING]/[TOOL]/[PLAN]/[APPROVAL]/[MEMORY] transcript.
Approval steps auto-approve unless ``--manual`` is passed.
"""

from __future__ import annotations

import asyncio
from typing import Any

DEMO_USERS = {
    "field-technician": ("tech_001", "field_technician"),
    "clinician": ("dr_lee", "clinician"),
    "creative": ("ava_design", "creative"),
    "sales": ("sam_rep", "sales"),
}

SCENARIOS: dict[str, list[dict[str, Any]]] = {
    "field-technician": [
        {
            "modality": "vision",
            "content": {
                "detections": [
                    {
                        "label": "industrial_pump",
                        "confidence": 0.94,
                        "attributes": {"equipment_id": "PUMP-XJ400-8821", "model": "XJ-400"},
                    }
                ]
            },
        },
        {"modality": "voice", "content": "What's wrong with this?"},
        {"modality": "voice", "content": "Show me the service history."},
        {"modality": "voice", "content": "Which part should I replace?"},
        {"modality": "voice", "content": "Do we have VALVE-442?"},
        {"modality": "voice", "content": "Order one VALVE-442."},
    ],
    "clinician": [
        {"modality": "voice", "content": "Pull up the chart for PAT-001."},
        {"modality": "voice", "content": "Show visit history."},
        {
            "modality": "voice",
            "content": "Draft a follow-up note for PAT-001: blood pressure stable, continue current plan.",
        },
    ],
    "creative": [
        {"modality": "voice", "content": "Find the launch hero asset."},
        {"modality": "voice", "content": "Generate a brief for PRJ-NOVA."},
    ],
    "sales": [
        {"modality": "voice", "content": "Look up the Acme Robotics account."},
        {"modality": "voice", "content": "Summarize the customer."},
        {"modality": "voice", "content": "Log a CRM note: demo went well, sending proposal."},
    ],
}


def _say(tag: str, text: str) -> None:
    print(f"\n[{tag}]\n{text}")


async def run_demo(vertical: str, manual_approval: bool = False) -> dict[str, Any]:
    from multimodal_os import MultimodalOS

    if vertical not in DEMO_USERS:
        raise SystemExit(f"Unknown demo: {vertical} (choose: {', '.join(DEMO_USERS)})")
    user_id, vertical_name = DEMO_USERS[vertical]
    runtime = MultimodalOS()
    await runtime.initialize()
    try:
        session = await runtime.start_session(user_id=user_id, vertical=vertical_name)
        _say("SESSION", f"user={user_id} vertical={vertical_name} id={session.session_id}")
        approvals = 0
        for turn in SCENARIOS[vertical]:
            modality, content = turn["modality"], turn["content"]
            if modality == "voice":
                _say("VOICE", f'"{content}"')
            elif modality == "vision":
                labels = [d.get("label") for d in content.get("detections", [])]
                _say("VISION", f"Detected: {', '.join(labels)}")
            result = await getattr(runtime, f"process_{modality}")(
                content, session_id=session.session_id
            )
            pipeline = getattr(result, "pipeline", {}) or {}
            intent = getattr(result, "intent", "?")
            _say("REASONING", f"intent={intent} confidence={getattr(result, 'confidence', 0):.2f}")
            for step in pipeline.get("executed", []):
                _say("TOOL", f"{step['step']} -> {step['status']}")
            if pipeline.get("status") == "awaiting_approval":
                approvals += 1
                _say("APPROVAL", pipeline.get("summary", ""))
                if manual_approval:
                    answer = input("[USER] approve? [Y/n] ").strip().lower()
                    verdict = await (
                        runtime.approve_action(pipeline["approval_id"], session.session_id)
                        if answer in ("", "y", "yes")
                        else runtime.reject_action(pipeline["approval_id"], session.session_id)
                    )
                else:
                    _say("USER", "approve")
                    verdict = await runtime.approve_action(
                        pipeline["approval_id"], session.session_id
                    )
                _say("ACTION", str(verdict.get("status")))
        memories = runtime.memory_store.list_session_memories(session.session_id)
        _say("MEMORY", f"Session updated ({len(memories)} records).")
        return {"vertical": vertical, "approvals": approvals, "memories": len(memories)}
    finally:
        await runtime.shutdown()


def main(argv: list[str] | None = None) -> dict[str, Any]:
    return asyncio.run(run_demo(argv[0] if argv else "field-technician"))
