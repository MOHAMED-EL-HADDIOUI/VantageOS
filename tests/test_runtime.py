"""Lifecycle, sessions, context, and backward-compat regression tests."""

import pytest

from src.core.errors import InitializationError, SessionError


async def test_not_initialized_raises():
    from multimodal_os import MultimodalOS

    os = MultimodalOS()
    with pytest.raises(InitializationError):
        await os.start_session("u", "field_technician")
    with pytest.raises(InitializationError):
        await os.process_voice("hi")
    with pytest.raises(InitializationError):
        await os.execute_action("show_information", {"content": "x"})


async def test_initialize_shutdown_cycle(runtime):
    assert runtime.ready()["ready"] is True
    health = runtime.health()
    assert health["status"] == "ok"
    assert health["version"] == "1.0.0"
    assert health["providers"]["llm"] == "mock"
    await runtime.shutdown()
    assert runtime.ready()["ready"] is False
    with pytest.raises(InitializationError):
        await runtime.process_voice("hi")


async def test_start_session_fields(runtime):
    session = await runtime.start_session("tech_001", "field_technician")
    assert session.user_id == "tech_001"
    assert session.vertical == "field_technician"
    assert session.session_id


async def test_unknown_session_raises(runtime):
    with pytest.raises(SessionError):
        await runtime.process_voice("hi", session_id="nope")


async def test_session_ttl_expiry(runtime):
    session = await runtime.start_session("u", "sales")
    runtime.context_manager.context_ttl_seconds = -1.0
    assert runtime.context_manager.get_session(session.session_id) is None
    with pytest.raises(SessionError):
        await runtime.process_voice("hi", session_id=session.session_id)


async def test_user_isolation(runtime):
    alice = await runtime.start_session("alice", "field_technician")
    bob = await runtime.start_session("bob", "field_technician")
    await runtime.process_voice("Order one VALVE-442", session_id=alice.session_id)
    bob_memories = runtime.memory_store.list_session_memories(bob.session_id)
    assert bob_memories == []
    alice_memories = runtime.memory_store.list_session_memories(alice.session_id)
    assert len(alice_memories) > 0


async def test_end_session_persists_summary(runtime, session):
    await runtime.process_voice("Show service history", session_id=session.session_id)
    assert await runtime.end_session(session.session_id) is True
    assert runtime.context_manager.get_session(session.session_id) is None
    assert await runtime.end_session(session.session_id) is False


async def test_modality_context_updates(runtime, session):
    await runtime.process_vision(
        {"detections": [{"label": "valve", "confidence": 0.9}]},
        session_id=session.session_id,
    )
    ctx = runtime.context_manager.get_relevant_context(session.session_id, "visual")
    assert ctx["vision_context"] is not None
    assert runtime.context_manager.set_current_task(session.session_id, "diagnosis") is True
    assert runtime.context_manager.get_session(session.session_id).current_task == "diagnosis"


async def test_snapshot_bounded(runtime, session):
    for i in range(5):
        await runtime.process_voice(f"query {i}", session_id=session.session_id)
    snapshot = runtime.session_snapshot(session.session_id)
    assert snapshot["session_id"] == session.session_id
    assert "fused" in snapshot
    assert len(snapshot["conversation_history"]) <= 10


async def test_regression_legacy_snippet():
    """Exact usage pattern from the original README must keep working."""
    from multimodal_os import MultimodalOS

    os = MultimodalOS()
    await os.initialize()
    session = await os.start_session(user_id="tech_001", vertical="field_technician")
    result = await os.process_voice("Show me the repair guide", session_id=session.session_id)
    assert result.transcript == "Show me the repair guide"
    assert result.intent
    await os.shutdown()


async def test_regression_legacy_imports():
    from multimodal_os import (
        ActionExecutor,
        ContextManager,
        ContextState,
        GestureProcessor,
        MemoryStore,
        MultimodalInput,
        MultimodalOrchestrator,
        ToolRouter,
        VisionProcessor,
        VoiceProcessor,
    )
    from src.actions.action_executor import ActionExecutor as AE2
    from src.actions.tool_router import ToolRouter as TR2
    from src.context.context_manager import ContextManager as CM2
    from src.context.memory_store import MemoryStore as MS2
    from src.core.orchestrator import MultimodalOrchestrator as MO2
    from src.processors.gesture_processor import GestureProcessor as GP2
    from src.processors.vision_processor import VisionProcessor as VP2
    from src.processors.voice_processor import VoiceProcessor as VPrc2
    from vantageos import MultimodalOS as MOS2

    assert ActionExecutor is AE2
    assert ToolRouter is TR2
    assert ContextManager is CM2
    assert MemoryStore is MS2
    assert MultimodalOrchestrator is MO2
    assert GestureProcessor is GP2
    assert VisionProcessor is VP2
    assert VoiceProcessor is VPrc2
    assert MOS2 is not None
    assert isinstance(MultimodalInput(modality="voice", content="x").confidence, float)
    assert ContextState(session_id="s").session_id == "s"


async def test_orchestrator_unknown_modality(runtime):
    from src.core.orchestrator import MultimodalInput

    assert (
        await runtime.orchestrator.process_input(MultimodalInput(modality="nope", content="x"))
        is None
    )
