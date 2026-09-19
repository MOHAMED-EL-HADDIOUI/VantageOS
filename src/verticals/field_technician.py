"""
Field Technician Vertical Configuration

Specialized tools and workflows for field technicians:
- Equipment diagnostics
- Repair guidance
- Parts identification
- Maintenance history access
- Work order management
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FieldTechnicianConfig:
    """Configuration for field technician vertical"""

    vertical_name: str = "field_technician"

    # Specialized object detection models
    equipment_models: list[str] = field(
        default_factory=lambda: [
            "hvac_systems",
            "industrial_machinery",
            "electrical_panels",
            "plumbing_fixtures",
        ]
    )

    # Custom gestures for hands-free operation
    custom_gestures: dict[str, str] = field(
        default_factory=lambda: {
            "thumbs_up": "confirm_step",
            "thumbs_down": "flag_issue",
            "wave": "next_page",
            "point_and_hold": "show_details",
        }
    )

    # Voice commands specific to field work
    voice_commands: dict[str, str] = field(
        default_factory=lambda: {
            "show me the schematic": "display_schematic",
            "log this issue": "create_issue_log",
            "order this part": "initiate_parts_order",
            "call for support": "request_expert_help",
        }
    )

    # Integration endpoints
    integrations: dict[str, str] = field(
        default_factory=lambda: {
            "work_order_system": "service_max",
            "parts_catalog": "oem_database",
            "documentation": "knowledge_base",
            "expert_network": "remote_assistance",
        }
    )

    # Compliance requirements
    compliance: dict[str, Any] = field(
        default_factory=lambda: {
            "safety_checklists_required": True,
            "photo_documentation_required": True,
            "signature_capture_required": True,
        }
    )


def get_field_technician_actions() -> list[dict[str, Any]]:
    """Return actions specific to field technicians"""
    return [
        {
            "name": "diagnose_equipment",
            "description": "Run diagnostic on equipment",
            "parameters": ["equipment_id", "symptoms"],
        },
        {
            "name": "show_repair_guide",
            "description": "Display step-by-step repair instructions",
            "parameters": ["equipment_type", "issue_code"],
        },
        {
            "name": "identify_part",
            "description": "Identify a part from camera image",
            "parameters": ["image", "equipment_context"],
        },
        {
            "name": "check_parts_availability",
            "description": "Check if parts are in stock",
            "parameters": ["part_numbers"],
        },
        {
            "name": "order_parts",
            "description": "Order replacement parts",
            "parameters": ["part_numbers", "quantity", "shipping_address"],
            "requires_confirmation": True,
        },
        {
            "name": "log_work_completed",
            "description": "Log completed work with photos",
            "parameters": ["work_order_id", "photos", "notes", "time_spent"],
        },
        {
            "name": "request_expert_help",
            "description": "Connect with remote expert",
            "parameters": ["issue_description", "urgency"],
        },
        {
            "name": "access_equipment_history",
            "description": "View maintenance history for equipment",
            "parameters": ["equipment_id"],
        },
        {
            "name": "complete_safety_checklist",
            "description": "Complete required safety checklist",
            "parameters": ["checklist_type", "location"],
        },
    ]


def get_field_technician_tools() -> list[dict[str, Any]]:
    """Return tools specific to field technicians"""
    return [
        {
            "name": "equipment_scanner",
            "category": "analysis",
            "description": "Scan and identify equipment via QR/barcode/vision",
        },
        {
            "name": "diagnostic_runner",
            "category": "analysis",
            "description": "Run built-in diagnostics on connected equipment",
        },
        {
            "name": "parts_lookup",
            "category": "data",
            "description": "Search parts catalog and compatibility",
        },
        {
            "name": "work_order_manager",
            "category": "automation",
            "description": "Create, update, and complete work orders",
        },
        {
            "name": "documentation_viewer",
            "category": "data",
            "description": "Access manuals, schematics, and guides",
        },
        {
            "name": "expert_connect",
            "category": "communication",
            "description": "Video call with remote experts",
        },
    ]


# Example workflow: Equipment Repair
EQUIPMENT_REPAIR_WORKFLOW = {
    "name": "equipment_repair",
    "steps": [
        {
            "step": 1,
            "action": "scan_equipment",
            "input_modality": "vision",
            "description": "Scan equipment ID or show to camera",
        },
        {
            "step": 2,
            "action": "retrieve_history",
            "description": "Get maintenance history and known issues",
        },
        {
            "step": 3,
            "action": "diagnose_issue",
            "input_modality": "voice",
            "description": "Describe symptoms or answer diagnostic questions",
        },
        {
            "step": 4,
            "action": "show_repair_guide",
            "output_modality": "visual",
            "description": "Display step-by-step repair instructions",
        },
        {
            "step": 5,
            "action": "guide_repair",
            "input_modalities": ["voice", "vision", "gesture"],
            "description": "Hands-free guidance through repair process",
        },
        {
            "step": 6,
            "action": "verify_repair",
            "input_modality": "vision",
            "description": "Confirm repair completion with photos",
        },
        {
            "step": 7,
            "action": "complete_work_order",
            "description": "Log work, parts used, and time spent",
        },
    ],
}
