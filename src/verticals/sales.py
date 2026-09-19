"""
Sales Professional Vertical Configuration

Specialized tools and workflows for sales professionals:
- Product demos
- CRM updates
- Customer insights
- Deal management
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SalesConfig:
    """Configuration for sales professional vertical"""

    vertical_name: str = "sales"

    # CRM integrations
    crm_integrations: list[str] = field(
        default_factory=lambda: ["salesforce", "hubspot", "pipedrive", "microsoft_dynamics"]
    )

    # Voice commands for sales workflow
    voice_commands: dict[str, str] = field(
        default_factory=lambda: {
            "log this call": "log_call_activity",
            "update deal stage": "update_deal",
            "schedule follow up": "create_followup",
            "show me the pipeline": "display_pipeline",
            "prepare demo": "launch_product_demo",
        }
    )

    # Gesture controls for presentations
    custom_gestures: dict[str, str] = field(
        default_factory=lambda: {
            "swipe_left": "previous_slide",
            "swipe_right": "next_slide",
            "point": "highlight_object",
            "fist": "pause_presentation",
        }
    )

    # Integration endpoints
    integrations: dict[str, str] = field(
        default_factory=lambda: {
            "crm": "salesforce",
            "email": "gmail",
            "calendar": "google_calendar",
            "video_conferencing": "zoom",
            "product_demo": "demostack",
        }
    )


def get_sales_actions() -> list[dict[str, Any]]:
    """Return actions specific to sales professionals"""
    return [
        {
            "name": "log_customer_interaction",
            "description": "Log call/meeting notes to CRM",
            "parameters": ["customer_id", "interaction_type", "notes", "outcome"],
        },
        {
            "name": "update_deal_stage",
            "description": "Update deal progress in pipeline",
            "parameters": ["deal_id", "new_stage", "probability", "close_date"],
            "requires_confirmation": True,
        },
        {
            "name": "create_followup_task",
            "description": "Schedule follow-up activity",
            "parameters": ["contact_id", "task_type", "due_date", "notes"],
        },
        {
            "name": "prepare_product_demo",
            "description": "Launch customized product demo",
            "parameters": ["prospect_industry", "pain_points", "demo_type"],
        },
        {
            "name": "get_customer_insights",
            "description": "Show customer profile and insights",
            "parameters": ["customer_id"],
        },
        {
            "name": "generate_proposal",
            "description": "Create sales proposal",
            "parameters": ["opportunity_id", "products", "pricing", "terms"],
        },
        {
            "name": "check_inventory",
            "description": "Check product availability",
            "parameters": ["product_ids", "quantity"],
        },
        {
            "name": "send_contract",
            "description": "Send contract for signature",
            "parameters": ["contact_id", "contract_id"],
            "requires_confirmation": True,
        },
    ]


def get_sales_tools() -> list[dict[str, Any]]:
    """Return tools specific to sales professionals"""
    return [
        {"name": "crm_connector", "category": "data", "description": "Sync with CRM systems"},
        {
            "name": "pipeline_viewer",
            "category": "analysis",
            "description": "Visualize sales pipeline",
        },
        {
            "name": "demo_player",
            "category": "automation",
            "description": "Run interactive product demos",
        },
        {
            "name": "proposal_generator",
            "category": "automation",
            "description": "Create customized proposals",
        },
        {
            "name": "meeting_assistant",
            "category": "automation",
            "description": "Transcribe and summarize meetings",
        },
        {
            "name": "competitor_tracker",
            "category": "analysis",
            "description": "Track competitor intelligence",
        },
    ]


SALES_WORKFLOW = {
    "name": "customer_meeting",
    "steps": [
        {"step": 1, "action": "prep_brief", "description": "Review customer info"},
        {"step": 2, "action": "run_demo", "input_modalities": ["voice", "gesture"]},
        {"step": 3, "action": "capture_objections", "input_modality": "voice"},
        {"step": 4, "action": "update_crm", "auto": True},
        {"step": 5, "action": "schedule_followup"},
    ],
}
