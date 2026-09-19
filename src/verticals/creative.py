"""
Creative Professional Vertical Configuration

Specialized tools and workflows for creative professionals:
- Design iteration and feedback
- Asset management
- Collaboration tools
- Creative software integration
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CreativeConfig:
    """Configuration for creative professional vertical"""

    vertical_name: str = "creative"

    # Supported creative applications
    supported_apps: list[str] = field(
        default_factory=lambda: [
            "adobe_photoshop",
            "adobe_illustrator",
            "figma",
            "sketch",
            "blender",
            "premiere_pro",
            "after_effects",
        ]
    )

    # Voice commands for creative work
    voice_commands: dict[str, str] = field(
        default_factory=lambda: {
            "create new layer": "new_layer",
            "merge layers": "merge_layers",
            "export this": "export_asset",
            "show versions": "show_version_history",
            "send for review": "request_feedback",
        }
    )

    # Gesture controls for design work
    custom_gestures: dict[str, str] = field(
        default_factory=lambda: {
            "two_finger_swipe": "undo",
            "three_finger_swipe": "redo",
            "rotate_hand": "rotate_canvas",
            "spread_fingers": "zoom_in",
        }
    )

    # Integration endpoints
    integrations: dict[str, str] = field(
        default_factory=lambda: {
            "asset_library": "adobe_creative_cloud",
            "version_control": "abstract",
            "feedback_system": "figma_comments",
            "project_management": "asana",
        }
    )


def get_creative_actions() -> list[dict[str, Any]]:
    """Return actions specific to creative professionals"""
    return [
        {
            "name": "create_asset",
            "description": "Create new design asset",
            "parameters": ["asset_type", "dimensions", "template"],
        },
        {
            "name": "search_assets",
            "description": "Search asset library",
            "parameters": ["query", "filters"],
        },
        {
            "name": "export_asset",
            "description": "Export asset in specified format",
            "parameters": ["asset_id", "format", "quality"],
            "requires_confirmation": False,
        },
        {
            "name": "request_feedback",
            "description": "Send design for team feedback",
            "parameters": ["asset_id", "reviewers", "comments"],
        },
        {
            "name": "compare_versions",
            "description": "Compare different versions of a design",
            "parameters": ["asset_id", "version_ids"],
        },
        {
            "name": "apply_style",
            "description": "Apply brand style or template",
            "parameters": ["asset_id", "style_guide"],
        },
        {
            "name": "generate_variations",
            "description": "Generate design variations using AI",
            "parameters": ["base_asset", "variation_count", "constraints"],
        },
        {
            "name": "check_brand_compliance",
            "description": "Verify design meets brand guidelines",
            "parameters": ["asset_id", "brand_guidelines"],
        },
    ]


def get_creative_tools() -> list[dict[str, Any]]:
    """Return tools specific to creative professionals"""
    return [
        {
            "name": "asset_manager",
            "category": "data",
            "description": "Browse and manage creative assets",
        },
        {
            "name": "color_picker",
            "category": "analysis",
            "description": "Extract colors from images",
        },
        {
            "name": "font_matcher",
            "category": "analysis",
            "description": "Identify fonts from images",
        },
        {
            "name": "background_remover",
            "category": "automation",
            "description": "Remove backgrounds from images",
        },
        {
            "name": "mockup_generator",
            "category": "automation",
            "description": "Place designs on mockup templates",
        },
        {
            "name": "collaboration_hub",
            "category": "communication",
            "description": "Share and collect feedback",
        },
    ]


CREATIVE_WORKFLOW = {
    "name": "design_iteration",
    "steps": [
        {"step": 1, "action": "brief_capture", "input_modality": "voice"},
        {"step": 2, "action": "asset_search", "description": "Find relevant assets"},
        {"step": 3, "action": "create_draft", "output_modality": "visual"},
        {"step": 4, "action": "iterate", "input_modalities": ["voice", "gesture"]},
        {"step": 5, "action": "request_feedback"},
        {"step": 6, "action": "finalize_and_export"},
    ],
}
