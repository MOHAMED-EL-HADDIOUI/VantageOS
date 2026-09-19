"""End-to-end pipeline, vertical, failure, API, WebSocket, and eval tests."""

import pytest

from src.core.errors import SessionError


async def test_pipeline_voice_to_tool_to_memory(runtime, session):
    result = await runtime.process_voice(
        "Show me the service history for PUMP-XJ400-8821", session_id=session.session_id
    )
    assert result.intent == "get_service_history"
    assert result.pipeline["status"] == "completed"
    memories = runtime.memory_store.list_session_memories(session.session_id)
    assert any(m.type == "episodic" for m in memories)
    assert (
        runtime.context_manager.get_session(session.session_id).current_task
        == "get_service_history"
    )


async def test_pipeline_order_approval_resume(runtime, session):
    result = await runtime.process_voice("Order one VALVE-442", session_id=session.session_id)
    assert result.pipeline["status"] == "awaiting_approval"
    approval_id = result.pipeline["approval_id"]
    done = await runtime.approve_action(approval_id, session.session_id)
    assert done["status"] == "completed"
    inventory = runtime.integrations["inventory"]
    assert inventory.parts["VALVE-442"]["stock"] == 6  # 7 - 1 ordered


async def test_pipeline_multimodal_fusion(runtime, session):
    await runtime.process_vision(
        {
            "detections": [
                {
                    "label": "industrial_pump",
                    "confidence": 0.94,
                    "attributes": {"equipment_id": "PUMP-XJ400-8821"},
                }
            ]
        },
        session_id=session.session_id,
    )
    result = await runtime.process_voice(
        "Show me the service history", session_id=session.session_id
    )
    assert result.pipeline["status"] == "completed"
    fused = runtime.fusion.get_fused(session.session_id)
    assert any(e.type == "equipment_id" for e in fused.entities)


async def test_pipeline_sensor_alert(runtime, session):
    result = await runtime.process_sensor(
        {"sensor_type": "temperature", "value": 95}, session_id=session.session_id
    )
    assert len(result.alerts) == 1
    assert result.pipeline["intent"] == "general_query"


async def test_vertical_catalog_coverage(runtime):
    tools = runtime.list_tools()
    names = {t["name"] for t in tools}
    for expected in (
        "identify_equipment",
        "diagnose_equipment",
        "get_service_history",
        "find_repair_guide",
        "identify_part",
        "check_inventory",
        "create_work_order",
        "order_part",
        "notify_supervisor",
        "retrieve_patient_record",
        "draft_documentation",
        "find_asset",
        "lookup_account",
        "create_crm_note",
    ):
        assert expected in names, expected
    assert len(tools) >= 38
    assert runtime.list_verticals() == ["field_technician", "clinician", "creative", "sales"]


async def test_clinician_safe_workflow(runtime):
    session = await runtime.start_session("dr", "clinician")
    result = await runtime.process_voice(
        "Pull up the chart for PAT-001", session_id=session.session_id
    )
    assert result.intent == "retrieve_patient_record"
    assert result.pipeline["status"] == "completed"


async def test_event_bus_and_metrics(runtime, session):
    seen: list = []
    runtime.bus.subscribe("intent.detected", lambda e: seen.append(e))
    await runtime.process_voice("hello", session_id=session.session_id)
    assert seen
    snapshot = runtime.get_metrics()
    assert snapshot["counters"].get("inputs_processed", 0) >= 1


async def test_failure_unknown_session_api(api_client):
    response = api_client.post("/inputs/voice", json={"session_id": "nope", "content": "hi"})
    assert response.status_code == 404


async def test_failure_malformed_tool_payload(runtime):
    from src.core.errors import ToolError

    # Schema violations raise explicit errors (fail fast, fail loud).
    with pytest.raises(ToolError):
        await runtime.tool_router.route_call("check_inventory", {"wrong": 1}, {})
    # Runtime failures (unknown IDs) return failed results without crashing.
    missing = await runtime.tool_router.route_call("check_inventory", {"part_id": "NOPE"}, {})
    assert missing.success is False


async def test_failure_unauthorized_tool(runtime):
    from src.core.errors import AuthorizationError

    with pytest.raises(AuthorizationError):
        await runtime.tool_router.route_call(
            "create_crm_note", {"account_id": "ACC-100", "note": "x"}, {"permissions": []}
        )


async def test_failure_provider_timeout():
    from src.intelligence.models import OpenAICompatibleProvider

    provider = OpenAICompatibleProvider(base_url="http://127.0.0.1:9", model="m")
    from src.core.errors import ProviderError

    with pytest.raises(ProviderError):
        await provider.complete([{"role": "user", "content": "hi"}], timeout=0.5, max_retries=0)


async def test_failure_conflicting_modalities_merge_without_crash(runtime, session):
    await runtime.process_voice("Order VALVE-111", session_id=session.session_id)
    await runtime.process_vision(
        {
            "detections": [
                {"label": "valve", "confidence": 0.9, "attributes": {"part_id": "VALVE-222"}}
            ]
        },
        session_id=session.session_id,
    )
    fused = runtime.fusion.get_fused(session.session_id)
    assert any(c.entity_type == "part_id" for c in fused.conflicts)


def test_api_full_flow(api_client):
    created = api_client.post(
        "/sessions", json={"user_id": "api_u", "vertical": "field_technician"}
    )
    assert created.status_code == 201
    sid = created.json()["session_id"]

    voice = api_client.post(
        "/inputs/voice",
        json={"session_id": sid, "content": "Show service history for PUMP-XJ400-8821"},
    )
    assert voice.status_code == 200
    assert voice.json()["intent"] == "get_service_history"

    assert api_client.get("/health").json()["status"] == "ok"
    assert api_client.get("/ready").status_code == 200
    assert api_client.get(f"/sessions/{sid}").status_code == 200
    assert api_client.get(f"/sessions/{sid}/context").status_code == 200
    assert api_client.get(f"/sessions/{sid}/events").status_code == 200
    assert api_client.get(f"/sessions/{sid}/memory").status_code == 200
    assert len(api_client.get("/tools").json()["tools"]) >= 38
    assert "field_technician" in api_client.get("/verticals").json()["verticals"]
    assert "counters" in api_client.get("/metrics").json()

    order = api_client.post(
        "/actions/execute",
        json={"session_id": sid, "type": "order_part", "payload": {"part_id": "VALVE-442"}},
    )
    assert order.status_code == 202
    approval_id = order.json()["approval_id"]
    approved = api_client.post(f"/approvals/{approval_id}/approve", json={"session_id": sid})
    assert approved.status_code == 200

    assert api_client.delete(f"/sessions/{sid}").status_code == 200
    assert api_client.get(f"/sessions/{sid}").status_code == 404
    with pytest.raises(SessionError):
        raise SessionError("sentinel")


def test_websocket_event_flow(api_client):
    sid = api_client.post("/sessions", json={"user_id": "ws_u", "vertical": "sales"}).json()[
        "session_id"
    ]
    with api_client.websocket_connect(f"/ws/sessions/{sid}") as ws:
        assert ws.receive_json()["type"] == "connected"
        ws.send_text('{"action": "ping"}')
        assert ws.receive_json()["type"] == "pong"
    # The full event stream is recorded on the session trail (deterministic).
    api_client.post(
        "/inputs/voice", json={"session_id": sid, "content": "Look up the Acme account"}
    )
    events = api_client.get(f"/sessions/{sid}/events").json()["events"]
    types = [e["type"] for e in events]
    assert "intent.detected" in types
    assert "tool.completed" in types


def test_websocket_unknown_session(api_client):
    with api_client.websocket_connect("/ws/sessions/missing") as ws:
        assert ws.receive_json()["type"] == "error"


async def test_eval_harness_reports_real_numbers():
    from src.eval.runner import run_eval

    report = await run_eval()
    assert report["scenarios"] == 8
    assert report["failures"] == 0
    assert report["policy_violations"] == 0
    assert report["intent_accuracy"] >= 0.8
