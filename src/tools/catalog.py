"""Domain tool catalog: vertical workflows bound to mock integrations.

Registers ~38 tools on a :class:`ToolRouter` with input schemas, categories,
verticals, and permission requirements. Reads are open; writes require the
vertical permission granted by :func:`default_permissions`.
"""

from __future__ import annotations

from typing import Any

from src.actions.tool_router import ToolDefinition, ToolRouter
from src.integrations.assets import MockAssetManager
from src.integrations.crm import MockCRM
from src.integrations.ehr import MockEHR
from src.integrations.work_orders import MockInventorySystem, MockWorkOrderSystem


def default_permissions(vertical: str) -> list[str]:
    return {
        "field_technician": ["orders:write", "workorders:write", "notify:send"],
        "clinician": ["ehr:read", "docs:write", "notify:send"],
        "creative": ["assets:write", "notify:send"],
        "sales": ["crm:write", "notify:send"],
    }.get(vertical, ["notify:send"])


def _str(name: str, required: bool = True) -> dict[str, Any]:
    return {"type": "str", "required": required}


def build_catalog(
    router: ToolRouter,
    work_orders: MockWorkOrderSystem | None = None,
    inventory: MockInventorySystem | None = None,
    ehr: MockEHR | None = None,
    crm: MockCRM | None = None,
    assets: MockAssetManager | None = None,
) -> dict[str, Any]:
    """Create integrations (or reuse given ones) and register all tools."""
    work_orders = work_orders or MockWorkOrderSystem()
    inventory = inventory or MockInventorySystem()
    ehr = ehr or MockEHR()
    crm = crm or MockCRM()
    assets = assets or MockAssetManager()
    FT = "field_technician"

    def tool(name: str, desc: str, category: str, handler: Any, **kw: Any) -> None:
        router.register_tool(
            ToolDefinition(name=name, description=desc, category=category, handler=handler, **kw)
        )

    # -- field technician -------------------------------------------------
    async def identify_equipment(
        label: str = "", equipment_id: str = "", **kw: Any
    ) -> dict[str, Any]:
        return work_orders.identify(label=label, equipment_id=equipment_id)

    async def diagnose_equipment(
        equipment_id: str, symptoms: str = "", **kw: Any
    ) -> dict[str, Any]:
        return work_orders.diagnose(equipment_id, symptoms)

    async def get_service_history(equipment_id: str, **kw: Any) -> dict[str, Any]:
        return work_orders.service_history(equipment_id)

    async def find_repair_guide(equipment_id: str, **kw: Any) -> dict[str, Any]:
        return work_orders.repair_guide(equipment_id)

    async def identify_part(part_id: str = "", description: str = "", **kw: Any) -> dict[str, Any]:
        return inventory.identify_part(part_id=part_id, description=description)

    async def check_inventory(part_id: str, **kw: Any) -> dict[str, Any]:
        return inventory.check(part_id)

    async def create_work_order(equipment_id: str, notes: str = "", **kw: Any) -> dict[str, Any]:
        parts = kw.get("parts") or []
        return work_orders.create_work_order(equipment_id, notes, parts)

    async def order_part(part_id: str, quantity: int = 1, **kw: Any) -> dict[str, Any]:
        context = kw.get("context") or {}
        return inventory.order(part_id, int(quantity), str(context.get("idempotency_key", "")))

    async def notify_supervisor(message: str, **kw: Any) -> dict[str, Any]:
        return {"sent": True, "to": "supervisor", "message": message}

    tool(
        "identify_equipment",
        "Identify equipment by label or ID",
        "analysis",
        identify_equipment,
        input_schema={"label": _str("label", False), "equipment_id": _str("equipment_id", False)},
        verticals=[FT],
    )
    tool(
        "diagnose_equipment",
        "Diagnose equipment from symptoms",
        "analysis",
        diagnose_equipment,
        input_schema={"equipment_id": _str("equipment_id"), "symptoms": _str("symptoms", False)},
        verticals=[FT],
    )
    tool(
        "get_service_history",
        "Retrieve equipment service history",
        "data",
        get_service_history,
        input_schema={"equipment_id": _str("equipment_id")},
        verticals=[FT],
    )
    tool(
        "find_repair_guide",
        "Step-by-step repair instructions",
        "data",
        find_repair_guide,
        input_schema={"equipment_id": _str("equipment_id")},
        verticals=[FT],
    )
    tool(
        "identify_part",
        "Identify a part by ID or description",
        "data",
        identify_part,
        input_schema={"part_id": _str("part_id", False), "description": _str("description", False)},
        verticals=[FT],
    )
    tool(
        "check_inventory",
        "Check part stock",
        "data",
        check_inventory,
        input_schema={"part_id": _str("part_id")},
        verticals=[FT],
    )
    tool(
        "create_work_order",
        "Create a work order",
        "automation",
        create_work_order,
        input_schema={"equipment_id": _str("equipment_id"), "notes": _str("notes", False)},
        verticals=[FT],
        required_permissions=["workorders:write"],
        idempotent=True,
    )
    tool(
        "order_part",
        "Order a replacement part (approval required)",
        "automation",
        order_part,
        input_schema={"part_id": _str("part_id"), "quantity": {"type": "int", "required": False}},
        verticals=[FT],
        required_permissions=["orders:write"],
        idempotent=True,
        max_retries=0,
    )
    tool(
        "notify_supervisor",
        "Notify the supervisor",
        "communication",
        notify_supervisor,
        input_schema={"message": _str("message")},
        verticals=[FT],
        required_permissions=["notify:send"],
    )

    # -- clinician (documentation workflows only) --------------------------
    CL = "clinician"

    async def retrieve_patient_record(patient_id: str, **kw: Any) -> dict[str, Any]:
        return ehr.patient_record(patient_id)

    async def retrieve_visit_history(patient_id: str, **kw: Any) -> dict[str, Any]:
        return ehr.visit_history(patient_id)

    async def retrieve_document(document_id: str, **kw: Any) -> dict[str, Any]:
        return ehr.document(document_id)

    async def summarize_note(text: str, **kw: Any) -> dict[str, Any]:
        return ehr.summarize(text)

    async def draft_documentation(patient_id: str, content: str, **kw: Any) -> dict[str, Any]:
        return ehr.draft_documentation(patient_id, content)

    async def retrieve_image_metadata(image_id: str, **kw: Any) -> dict[str, Any]:
        return ehr.image_metadata(image_id)

    async def create_documentation_draft(
        patient_id: str, content: str, **kw: Any
    ) -> dict[str, Any]:
        return ehr.draft_documentation(patient_id, content)

    async def send_internal_notification(message: str, **kw: Any) -> dict[str, Any]:
        return {"sent": True, "to": "care-team", "message": message}

    tool(
        "retrieve_patient_record",
        "Retrieve a patient chart (read-only)",
        "data",
        retrieve_patient_record,
        input_schema={"patient_id": _str("patient_id")},
        verticals=[CL],
        required_permissions=["ehr:read"],
    )
    tool(
        "retrieve_visit_history",
        "Past encounters for a patient",
        "data",
        retrieve_visit_history,
        input_schema={"patient_id": _str("patient_id")},
        verticals=[CL],
        required_permissions=["ehr:read"],
    )
    tool(
        "retrieve_document",
        "Fetch a clinical document by ID",
        "data",
        retrieve_document,
        input_schema={"document_id": _str("document_id")},
        verticals=[CL],
        required_permissions=["ehr:read"],
    )
    tool(
        "summarize_note",
        "Summarize a clinical note",
        "analysis",
        summarize_note,
        input_schema={"text": _str("text")},
        verticals=[CL],
    )
    tool(
        "draft_documentation",
        "Draft documentation (requires review)",
        "automation",
        draft_documentation,
        input_schema={"patient_id": _str("patient_id"), "content": _str("content")},
        verticals=[CL],
        required_permissions=["docs:write"],
    )
    tool(
        "retrieve_image_metadata",
        "Imaging study metadata",
        "data",
        retrieve_image_metadata,
        input_schema={"image_id": _str("image_id")},
        verticals=[CL],
        required_permissions=["ehr:read"],
    )
    tool(
        "create_documentation_draft",
        "Create a documentation draft",
        "automation",
        create_documentation_draft,
        input_schema={"patient_id": _str("patient_id"), "content": _str("content")},
        verticals=[CL],
        required_permissions=["docs:write"],
    )
    tool(
        "send_internal_notification",
        "Notify the care team",
        "communication",
        send_internal_notification,
        input_schema={"message": _str("message")},
        verticals=[CL],
        required_permissions=["notify:send"],
    )

    # -- creative -----------------------------------------------------------
    CR = "creative"

    async def inspect_asset(asset_id: str, **kw: Any) -> dict[str, Any]:
        return assets.inspect(asset_id)

    async def find_asset(query: str = "", kind: str = "", **kw: Any) -> dict[str, Any]:
        return assets.find(query, kind)

    async def create_asset_record(
        title: str, kind: str = "image", project: str = "", **kw: Any
    ) -> dict[str, Any]:
        return assets.create(title, kind, project)

    async def retrieve_project_context(project_id: str, **kw: Any) -> dict[str, Any]:
        return assets.project_context(project_id)

    async def generate_brief(project_id: str = "", goal: str = "", **kw: Any) -> dict[str, Any]:
        return {
            "project_id": project_id,
            "goal": goal,
            "brief": f"Creative brief for {project_id or 'new project'}: {goal or 'define visual direction'}.",
        }

    async def create_variation_request(
        asset_id: str, instruction: str = "", **kw: Any
    ) -> dict[str, Any]:
        assets.inspect(asset_id)
        return {"asset_id": asset_id, "instruction": instruction, "status": "requested"}

    async def update_asset_metadata(asset_id: str, **kw: Any) -> dict[str, Any]:
        tags = kw.get("tags") or []
        return assets.update_metadata(asset_id, list(tags))

    async def notify_collaborator(message: str, **kw: Any) -> dict[str, Any]:
        return {"sent": True, "to": "collaborator", "message": message}

    tool(
        "inspect_asset",
        "Inspect a creative asset",
        "data",
        inspect_asset,
        input_schema={"asset_id": _str("asset_id")},
        verticals=[CR],
    )
    tool(
        "find_asset",
        "Search assets",
        "data",
        find_asset,
        input_schema={"query": _str("query", False), "kind": _str("kind", False)},
        verticals=[CR],
    )
    tool(
        "create_asset_record",
        "Register a new asset",
        "automation",
        create_asset_record,
        input_schema={"title": _str("title")},
        verticals=[CR],
        required_permissions=["assets:write"],
    )
    tool(
        "retrieve_project_context",
        "Project plus its assets",
        "data",
        retrieve_project_context,
        input_schema={"project_id": _str("project_id")},
        verticals=[CR],
    )
    tool(
        "generate_brief",
        "Draft a creative brief",
        "analysis",
        generate_brief,
        input_schema={"project_id": _str("project_id", False), "goal": _str("goal", False)},
        verticals=[CR],
    )
    tool(
        "create_variation_request",
        "Request an asset variation",
        "automation",
        create_variation_request,
        input_schema={"asset_id": _str("asset_id")},
        verticals=[CR],
        required_permissions=["assets:write"],
    )
    tool(
        "update_asset_metadata",
        "Update asset tags",
        "automation",
        update_asset_metadata,
        input_schema={"asset_id": _str("asset_id")},
        verticals=[CR],
        required_permissions=["assets:write"],
    )
    tool(
        "notify_collaborator",
        "Notify a collaborator",
        "communication",
        notify_collaborator,
        input_schema={"message": _str("message")},
        verticals=[CR],
        required_permissions=["notify:send"],
    )

    # -- sales ----------------------------------------------------------------
    SA = "sales"

    async def lookup_account(account_id: str = "", name: str = "", **kw: Any) -> dict[str, Any]:
        return crm.account(account_id, name)

    async def lookup_opportunity(opportunity_id: str, **kw: Any) -> dict[str, Any]:
        return crm.opportunity(opportunity_id)

    async def retrieve_account_history(account_id: str, **kw: Any) -> dict[str, Any]:
        return crm.account_history(account_id)

    async def summarize_customer(account_id: str, **kw: Any) -> dict[str, Any]:
        history = crm.account_history(account_id)
        opps = history["opportunities"]
        total = sum(o.get("amount_usd", 0) for o in opps)
        return {
            "account_id": account_id,
            "open_pipeline_usd": total,
            "note_count": len(history["notes"]),
        }

    async def retrieve_product_information(
        sku: str = "", query: str = "", **kw: Any
    ) -> dict[str, Any]:
        return crm.product(sku, query)

    async def draft_followup(account_id: str, topic: str = "", **kw: Any) -> dict[str, Any]:
        crm.account(account_id)
        return {
            "account_id": account_id,
            "draft": f"Follow-up for {account_id} re: {topic or 'our conversation'}.",
        }

    async def create_crm_note(account_id: str, note: str, **kw: Any) -> dict[str, Any]:
        return crm.add_note(account_id, note)

    async def schedule_followup(
        account_id: str, kind: str = "call", when: str = "", **kw: Any
    ) -> dict[str, Any]:
        return crm.schedule(account_id, kind, when)

    async def notify_sales_owner(message: str, **kw: Any) -> dict[str, Any]:
        return {"sent": True, "to": "sales-owner", "message": message}

    tool(
        "lookup_account",
        "Look up a customer account",
        "data",
        lookup_account,
        input_schema={"account_id": _str("account_id", False), "name": _str("name", False)},
        verticals=[SA],
    )
    tool(
        "lookup_opportunity",
        "Look up an opportunity",
        "data",
        lookup_opportunity,
        input_schema={"opportunity_id": _str("opportunity_id")},
        verticals=[SA],
    )
    tool(
        "retrieve_account_history",
        "Account timeline",
        "data",
        retrieve_account_history,
        input_schema={"account_id": _str("account_id")},
        verticals=[SA],
    )
    tool(
        "summarize_customer",
        "Customer summary",
        "analysis",
        summarize_customer,
        input_schema={"account_id": _str("account_id")},
        verticals=[SA],
    )
    tool(
        "retrieve_product_information",
        "Product details and pricing",
        "data",
        retrieve_product_information,
        input_schema={"sku": _str("sku", False), "query": _str("query", False)},
        verticals=[SA],
    )
    tool(
        "draft_followup",
        "Draft a follow-up message",
        "automation",
        draft_followup,
        input_schema={"account_id": _str("account_id")},
        verticals=[SA],
    )
    tool(
        "create_crm_note",
        "Log a CRM note",
        "automation",
        create_crm_note,
        input_schema={"account_id": _str("account_id"), "note": _str("note")},
        verticals=[SA],
        required_permissions=["crm:write"],
    )
    tool(
        "schedule_followup",
        "Schedule a call/meeting/demo",
        "automation",
        schedule_followup,
        input_schema={"account_id": _str("account_id")},
        verticals=[SA],
        required_permissions=["crm:write"],
    )
    tool(
        "notify_sales_owner",
        "Notify the account owner",
        "communication",
        notify_sales_owner,
        input_schema={"message": _str("message")},
        verticals=[SA],
        required_permissions=["notify:send"],
    )

    # -- global ---------------------------------------------------------------
    async def answer_query(question: str = "", **kw: Any) -> dict[str, Any]:
        return {"answer": f"Recorded query: {question}", "confidence": 0.5}

    async def confirm_action(confirmation: str = "yes", **kw: Any) -> dict[str, Any]:
        return {"confirmed": True, "confirmation": confirmation}

    async def cancel_action(reason: str = "", **kw: Any) -> dict[str, Any]:
        return {"cancelled": True, "reason": reason}

    async def send_notification(message: str, channel: str = "app", **kw: Any) -> dict[str, Any]:
        return {"sent": True, "channel": channel, "message": message}

    tool(
        "answer_query",
        "Answer a general query",
        "data",
        answer_query,
        input_schema={"question": _str("question", False)},
    )
    tool("confirm_action", "Confirm a pending step", "automation", confirm_action)
    tool("cancel_action", "Cancel a pending step", "automation", cancel_action)
    tool(
        "send_notification",
        "Send a notification",
        "communication",
        send_notification,
        input_schema={"message": _str("message")},
    )

    return {
        "work_orders": work_orders,
        "inventory": inventory,
        "ehr": ehr,
        "crm": crm,
        "assets": assets,
    }
