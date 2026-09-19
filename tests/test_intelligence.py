"""Fusion, confidence, intent, planner, and router tests."""

from src.core.contracts import Entity, Observation
from src.intelligence import enrich, plan
from src.intelligence import intent as intent_engine
from src.intelligence.router import best_tool, select_tool
from src.multimodal.fusion import MultimodalFusionEngine, merge_confidence


def _obs(modality, entities, confidence=0.9, content="x"):
    return Observation(modality=modality, content=content, entities=entities, confidence=confidence)


def test_merge_confidence_bounds():
    assert merge_confidence([]) == 0.0
    assert 0.0 <= merge_confidence([0.9, 0.5]) <= 1.0
    assert merge_confidence([2.0]) == 1.0
    assert merge_confidence([0.9, 0.1], weights=[3.0, 1.0]) > 0.5


def test_fusion_dedupes_and_merges():
    engine = MultimodalFusionEngine()
    engine.observe("s", _obs("voice", [Entity("equipment_id", "P1", 0.8)], 0.9))
    fused = engine.observe("s", _obs("vision", [Entity("equipment_id", "P1", 0.9)], 0.9))
    matches = [e for e in fused.entities if e.type == "equipment_id"]
    assert len(matches) == 1
    assert "voice" in matches[0].source or "vision" in matches[0].source


def test_fusion_conflict_detection():
    engine = MultimodalFusionEngine()
    engine.observe("s", _obs("voice", [Entity("part_id", "VALVE-1", 0.8)]))
    fused = engine.observe("s", _obs("vision", [Entity("part_id", "VALVE-2", 0.8)]))
    assert len(fused.conflicts) == 1
    assert fused.conflicts[0].entity_type == "part_id"


def test_fusion_active_object_from_vision_and_gesture():
    engine = MultimodalFusionEngine()
    fused = engine.observe("s", _obs("vision", [Entity("object", "industrial_pump", 0.9)]))
    assert fused.active_object and fused.active_object["label"] == "industrial_pump"
    engine.observe(
        "s", Observation(modality="gesture", content={"target": "valve"}, confidence=0.9)
    )
    assert engine.get_fused("s").active_object["label"] == "valve"


def test_intent_field_technician_rules():
    assert (
        intent_engine.parse("Show me the service history", "field_technician").name
        == "get_service_history"
    )
    assert intent_engine.parse("Order 2 VALVE-442", "field_technician").name == "order_part"
    assert (
        intent_engine.parse("What's wrong with this?", "field_technician").name
        == "diagnose_equipment"
    )
    assert intent_engine.parse("approve", "field_technician").name == "confirm"


def test_intent_entities_and_constraints():
    parsed = intent_engine.parse("Order two VALVE-442 under $500 urgently", "field_technician")
    types = {e.type: e.value for e in parsed.entities}
    assert types["part_id"] == "VALVE-442"
    assert types["quantity"] == 2
    assert parsed.constraints["budget"] == 500.0
    assert parsed.constraints["urgency"] == "urgently"


def test_intent_id_prefixes():
    assert (
        intent_engine.parse("chart for PAT-001", "clinician").entity("patient_id").value
        == "PAT-001"
    )
    assert intent_engine.parse("account ACC-100", "sales").entity("account_id").value == "ACC-100"
    assert intent_engine.parse("asset AST-201", "creative").entity("asset_id").value == "AST-201"
    assert intent_engine.parse("equipment PUMP-XJ400-8821").entity("equipment_id")


def test_intent_unknown_and_empty():
    assert intent_engine.parse("").name == "unknown"
    assert intent_engine.parse("blarg zzz nothing").name == "general_query"


def test_planner_order_has_approval_gate():
    enriched = enrich(intent_engine.parse("Order one VALVE-442", "field_technician"))
    action_plan = plan(enriched)
    kinds = [s.kind for s in action_plan.steps]
    assert kinds == ["tool", "tool", "approval", "action", "memory"]
    assert action_plan.steps[2].args["part_id"] == "VALVE-442"


def test_planner_clarifies_without_identifier():
    enriched = enrich(intent_engine.parse("What's wrong with this?", "field_technician"))
    action_plan = plan(enriched)
    assert len(action_plan.steps) == 1
    assert action_plan.steps[0].name == "show_information"


def test_planner_uses_fused_entities():
    from src.multimodal.fusion import FusedState

    enriched = enrich(
        intent_engine.parse("Show me the service history", "field_technician"),
        fused=FusedState(session_id="s", entities=[Entity("equipment_id", "P1", 0.9, "vision")]),
    )
    action_plan = plan(enriched)
    assert action_plan.steps[0].args["equipment_id"] == "P1"


def test_tool_selection_exact_and_ranked():
    available = ["get_service_history", "check_inventory", "lookup_account"]
    ranked = select_tool("get_service_history", {}, available)
    assert ranked[0].name == "get_service_history" and ranked[0].score == 1.0
    assert best_tool("history lookup", {}, available) in available
    assert best_tool("x", {}, []) is None
