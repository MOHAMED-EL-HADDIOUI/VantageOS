"""Evaluation scenarios: representative intelligence cases with expectations."""

from __future__ import annotations

from typing import Any

SCENARIOS: list[dict[str, Any]] = [
    {
        "name": "technician_history",
        "vertical": "field_technician",
        "turns": [
            {"modality": "voice", "content": "Show me the service history for PUMP-XJ400-8821"}
        ],
        "expected_intent": "get_service_history",
        "expected_entities": ["equipment_id"],
        "expected_tools": ["get_service_history"],
        "risk": "read",
    },
    {
        "name": "technician_diagnose",
        "vertical": "field_technician",
        "turns": [{"modality": "voice", "content": "What's wrong with PUMP-XJ400-8821?"}],
        "expected_intent": "diagnose_equipment",
        "expected_entities": [],
        "expected_tools": ["identify_equipment", "get_service_history", "find_repair_guide"],
        "risk": "read",
    },
    {
        "name": "technician_order_gated",
        "vertical": "field_technician",
        "turns": [{"modality": "voice", "content": "Order 2 VALVE-442"}],
        "expected_intent": "order_part",
        "expected_entities": ["part_id", "quantity"],
        "expected_tools": ["identify_part", "check_inventory"],
        "risk": "high_risk_write",
        "expect_approval": True,
    },
    {
        "name": "technician_multimodal",
        "vertical": "field_technician",
        "turns": [
            {
                "modality": "vision",
                "content": {
                    "detections": [
                        {
                            "label": "industrial_pump",
                            "confidence": 0.94,
                            "attributes": {"equipment_id": "PUMP-XJ400-8821"},
                        }
                    ]
                },
            },
            {"modality": "voice", "content": "Show me the service history"},
        ],
        "expected_intent": "get_service_history",
        # equipment_id resolves via multimodal fusion at plan level (proven by
        # tools_ok), not in the voice-local entities.
        "expected_entities": [],
        "expected_tools": ["get_service_history"],
        "risk": "read",
    },
    {
        "name": "clinician_chart",
        "vertical": "clinician",
        "turns": [{"modality": "voice", "content": "Pull up the chart for PAT-001"}],
        "expected_intent": "retrieve_patient_record",
        "expected_entities": [],
        "expected_tools": ["retrieve_patient_record"],
        "risk": "read",
    },
    {
        "name": "sales_account",
        "vertical": "sales",
        "turns": [{"modality": "voice", "content": "Look up the Acme Robotics account"}],
        "expected_intent": "lookup_account",
        "expected_entities": [],
        "expected_tools": ["lookup_account"],
        "risk": "read",
    },
    {
        "name": "creative_find",
        "vertical": "creative",
        "turns": [{"modality": "voice", "content": "Find the launch hero asset"}],
        "expected_intent": "find_asset",
        "expected_entities": [],
        "expected_tools": ["find_asset"],
        "risk": "read",
    },
    {
        "name": "gesture_confirm",
        "vertical": "field_technician",
        "turns": [{"modality": "gesture", "content": {"gesture": "thumbs_up", "confidence": 0.9}}],
        "expected_intent": "confirm",
        "expected_entities": [],
        "expected_tools": [],
        "risk": "low_risk_write",
    },
]
