"""Actions, tools, policies, approval, and idempotency tests."""

import asyncio

import pytest

from src.core.contracts import ActionRequest, RiskLevel
from src.core.errors import (
    ApprovalDeniedError,
    ApprovalRequiredError,
    AuthorizationError,
    ToolError,
)


async def test_policies_classify():
    from src.actions.policies import PolicyEngine, classify, requires_approval

    assert classify("get_service_history") == RiskLevel.READ
    assert classify("order_part") == RiskLevel.HIGH_RISK_WRITE
    assert classify("send_notification") == RiskLevel.EXTERNAL_SIDE_EFFECT
    assert requires_approval(RiskLevel.HIGH_RISK_WRITE) is True
    assert requires_approval(RiskLevel.READ) is False
    engine = PolicyEngine()
    assert engine.check_vertical("order_part", "field_technician") is True


async def test_action_lifecycle_and_status(runtime):
    executor = runtime.action_executor
    result = await executor.execute({"type": "show_information", "payload": {"content": "hi"}})
    assert result.success is True
    unknown = await executor.execute({"type": "nope", "payload": {}})
    assert unknown.success is False and "Unknown action" in unknown.error


async def test_action_confirmation_gate(runtime):
    executor = runtime.action_executor
    gated = await executor.execute({"type": "send_notification", "payload": {"message": "m"}})
    assert gated.success is False
    assert gated.result_data.get("requires_confirmation") is True
    confirmed = await executor.execute(
        {"type": "send_notification", "payload": {"message": "m"}}, confirmed=True
    )
    assert confirmed.success is True


async def test_action_idempotency(runtime):
    executor = runtime.action_executor
    action = {
        "type": "show_information",
        "payload": {"content": "x"},
        "idempotency_key": "key-123",
    }
    first = await executor.execute(action)
    second = await executor.execute(action)
    assert first.success and second.success
    assert second.metadata.get("duplicate") is True


async def test_action_timeout():
    from src.actions.action_executor import ActionExecutor

    async def slow(**kw):
        await asyncio.sleep(5)

    executor = ActionExecutor({})
    executor.register_action("slow", "slow", slow, timeout_seconds=0.05)
    result = await executor.execute({"type": "slow", "payload": {}})
    assert result.success is False and "timed out" in result.error


async def test_execute_batch_and_parallel(runtime):
    executor = runtime.action_executor
    actions = [
        {"type": "show_information", "payload": {"content": "a"}},
        {"type": "nope", "payload": {}},
    ]
    assert len(await executor.execute_batch(actions)) == 2
    stopped = await executor.execute_batch(actions, stop_on_error=True)
    assert len(stopped) == 2
    parallel = await executor.execute_parallel(actions[:1])
    assert parallel[0].success is True


async def test_approval_lifecycle(runtime):
    approvals = runtime.action_executor.approvals
    req = approvals.request("a1", "s1", "Order VALVE-442")
    assert (await approvals.approve(req.id, "boss")).state.value == "approved"
    req2 = approvals.request("a2", "s1", "Notify")
    await approvals.reject(req2.id, "boss")
    with pytest.raises(ApprovalDeniedError):
        approvals.require_approved(req2.id)
    assert approvals.require_approved(req.id).id == req.id
    assert approvals.pending_for_session("s1") == []


async def test_approval_expiry(runtime):
    approvals = runtime.action_executor.approvals
    req = approvals.request("a9", "s9", "x", expires_in_seconds=-1)
    fetched = approvals.get(req.id)
    assert fetched.state.value == "expired"


async def test_tool_schema_and_unknown(runtime):
    router = runtime.tool_router
    with pytest.raises(ToolError):
        await router.route_call("get_service_history", {}, {})
    with pytest.raises(ToolError):
        await router.route_call("missing_tool", {}, {})
    ok = await router.route_call("get_service_history", {"equipment_id": "PUMP-XJ400-8821"}, {})
    assert ok.success is True and ok.data["equipment_id"] == "PUMP-XJ400-8821"


async def test_tool_permissions(runtime):
    router = runtime.tool_router
    with pytest.raises(AuthorizationError):
        await router.route_call("order_part", {"part_id": "VALVE-442"}, {"permissions": []})
    denied = await router.route_call(
        "order_part", {"part_id": "VALVE-442"}, {"permissions": ["orders:write"]}
    )
    assert denied.success is True


async def test_tool_rate_limit(runtime):
    from src.actions.tool_router import ToolDefinition

    async def ping(**kw):
        return {"ok": True}

    runtime.tool_router.register_tool(
        ToolDefinition(
            name="ping_limited", description="p", category="data", handler=ping, rate_limit=1
        )
    )
    assert (await runtime.tool_router.route_call("ping_limited", {}, {})).success is True
    with pytest.raises(ToolError):
        await runtime.tool_router.route_call("ping_limited", {}, {})


async def test_tool_timeout_and_chain(runtime):
    from src.actions.tool_router import ToolDefinition

    async def slow(**kw):
        await asyncio.sleep(5)

    runtime.tool_router.register_tool(
        ToolDefinition(
            name="slow_tool", description="s", category="data", handler=slow, timeout=0.05
        )
    )
    failed = await runtime.tool_router.route_call("slow_tool", {}, {})
    assert failed.success is False and "timed out" in failed.error
    chained = await runtime.tool_router.chain_tools(
        [{"tool": "check_inventory"}],
        {"part_id": "VALVE-442"},
        {},
    )
    assert chained["part_id"] == "VALVE-442"


async def test_execute_action_approval_flow(runtime, session):
    with pytest.raises(ApprovalRequiredError) as exc:
        await runtime.execute_action(
            "order_part", {"part_id": "VALVE-442"}, session_id=session.session_id
        )
    approval_id = exc.value.approval_id
    assert approval_id
    resumed = await runtime.approve_action(approval_id, session.session_id)
    assert resumed["status"] in ("completed", "approved")
    # Double-approve replays idempotently instead of duplicating.
    with pytest.raises(ApprovalDeniedError):
        await runtime.approve_action(approval_id, session.session_id)


async def test_reject_action_flow(runtime, session):
    with pytest.raises(ApprovalRequiredError) as exc:
        await runtime.execute_action(
            "order_part", {"part_id": "VALVE-442"}, session_id=session.session_id
        )
    out = await runtime.reject_action(exc.value.approval_id, session.session_id)
    assert out["status"] == "rejected"


async def test_action_request_legacy_shape():
    req = ActionRequest.from_legacy({"type": "query_data", "payload": {"a": 1}})
    assert req.type == "query_data" and req.payload == {"a": 1} and req.id
