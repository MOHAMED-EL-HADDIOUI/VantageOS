"""Explicit multi-step planner: enriched intent -> ActionPlan.

Plans are data (inspectable, testable), never hidden inside giant
functions. Each step is a tool call, an action, an approval gate, or a
memory write.
"""

from __future__ import annotations

from collections.abc import Callable

from src.core.contracts import ActionPlan, PlanStep
from src.intelligence.reasoning import EnrichedIntent


def _arg(intent: EnrichedIntent, type_name: str, default: object = None) -> object:
    entity = intent.entity(type_name)
    return entity.value if entity is not None else default


def _plan_diagnose(intent: EnrichedIntent) -> list[PlanStep]:
    equipment = _arg(intent, "equipment_id") or (intent.active_object.get("label") or "")
    if not equipment:
        # Grounded systems ask rather than guess: no identifier, no diagnosis.
        return [
            PlanStep(
                "Ask which equipment to diagnose",
                "action",
                "show_information",
                {
                    "content": (
                        "Which equipment should I diagnose? "
                        "Show it to the camera or say its equipment ID."
                    )
                },
            )
        ]
    return [
        PlanStep("Identify equipment", "tool", "identify_equipment", {"label": equipment}),
        PlanStep(
            "Retrieve service history", "tool", "get_service_history", {"equipment_id": equipment}
        ),
        PlanStep("Find repair guide", "tool", "find_repair_guide", {"equipment_id": equipment}),
        PlanStep("Summarize diagnosis", "memory", "write", {"kind": "diagnosis"}),
    ]


def _plan_order_part(intent: EnrichedIntent) -> list[PlanStep]:
    part = _arg(intent, "part_id") or ""
    quantity = _arg(intent, "quantity", 1)
    return [
        PlanStep("Identify replacement part", "tool", "identify_part", {"part_id": part}),
        PlanStep("Check inventory", "tool", "check_inventory", {"part_id": part}),
        PlanStep(
            "Request approval", "approval", "order_part", {"part_id": part, "quantity": quantity}
        ),
        PlanStep("Create order", "action", "order_part", {"part_id": part, "quantity": quantity}),
        PlanStep("Record order", "memory", "write", {"kind": "order"}),
    ]


def _plan_simple(
    tool: str, extra: dict[str, object] | None = None
) -> Callable[[EnrichedIntent], list[PlanStep]]:
    # Common argument slots resolved from intent, fused context, then scene.
    _SLOTS = (
        "equipment_id",
        "part_id",
        "patient_id",
        "account_id",
        "opportunity_id",
        "asset_id",
        "project_id",
        "image_id",
        "document_id",
        "quantity",
        "question",
    )

    def build(intent: EnrichedIntent) -> list[PlanStep]:
        args: dict[str, object] = dict(extra or {})
        for slot in _SLOTS:
            if slot not in args:
                entity = intent.entity(slot)
                if entity is not None:
                    args[slot] = entity.value
        if intent.active_object:
            args.setdefault("active_object", intent.active_object.get("label"))
            args.setdefault("label", intent.active_object.get("label"))
        for entity in intent.intent.entities:
            args.setdefault(entity.type, entity.value)
        if tool in ("draft_documentation", "create_documentation_draft"):
            args.setdefault("content", intent.text)
        if tool == "draft_followup":
            args.setdefault("topic", intent.text)
        if tool == "create_crm_note" and "note" not in args:
            args["note"] = intent.text
        return [PlanStep(f"Run {tool}", "tool", tool, args)]

    return build


_TEMPLATES: dict[str, Callable[[EnrichedIntent], list[PlanStep]]] = {
    "diagnose_equipment": _plan_diagnose,
    "identify_equipment": _plan_simple("identify_equipment"),
    "get_service_history": _plan_simple("get_service_history"),
    "find_repair_guide": _plan_simple("find_repair_guide"),
    "identify_part": _plan_simple("identify_part"),
    "check_inventory": _plan_simple("check_inventory"),
    "order_part": _plan_order_part,
    "create_work_order": _plan_simple("create_work_order"),
    "request_expert_help": _plan_simple("notify_supervisor"),
    "retrieve_patient_record": _plan_simple("retrieve_patient_record"),
    "retrieve_visit_history": _plan_simple("retrieve_visit_history"),
    "draft_documentation": _plan_simple("create_documentation_draft"),
    "retrieve_image_metadata": _plan_simple("retrieve_image_metadata"),
    "summarize_note": _plan_simple("summarize_note"),
    "find_asset": _plan_simple("find_asset"),
    "generate_brief": _plan_simple("generate_brief"),
    "create_variation": _plan_simple("create_variation_request"),
    "update_asset_metadata": _plan_simple("update_asset_metadata"),
    "lookup_account": _plan_simple("lookup_account"),
    "lookup_opportunity": _plan_simple("lookup_opportunity"),
    "retrieve_product_information": _plan_simple("retrieve_product_information"),
    "draft_followup": _plan_simple("draft_followup"),
    "create_crm_note": _plan_simple("create_crm_note"),
    "schedule_followup": _plan_simple("schedule_followup"),
    "send_notification": _plan_simple("send_notification"),
    "confirm": _plan_simple("confirm_action"),
    "cancel": _plan_simple("cancel_action"),
}


def plan(intent: EnrichedIntent) -> ActionPlan:
    """Build an explicit plan for an enriched intent."""
    builder = _TEMPLATES.get(intent.name)
    if builder is None:
        steps = [
            PlanStep(
                "Answer general query",
                "tool",
                "answer_query",
                {"question": intent.intent.entities[0].value if intent.intent.entities else ""},
            )
        ]
    else:
        steps = builder(intent)
    return ActionPlan(intent=intent.name, steps=steps)
