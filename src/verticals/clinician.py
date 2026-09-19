"""
Clinician Vertical Configuration

Specialized tools and workflows for healthcare clinicians:
- Patient data access (HIPAA compliant)
- Clinical documentation
- Imaging analysis support
- Medication management
- Care coordination
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ClinicianConfig:
    """Configuration for clinician vertical"""

    vertical_name: str = "clinician"

    # Compliance and security requirements
    compliance: dict[str, Any] = field(
        default_factory=lambda: {
            "hipaa_compliant": True,
            "encryption_required": True,
            "audit_logging_required": True,
            "session_timeout_minutes": 15,
            "mfa_required": True,
        }
    )

    # Specialized medical imaging models
    imaging_models: list[str] = field(
        default_factory=lambda: [
            "xray_analysis",
            "ct_scan_viewer",
            "mri_viewer",
            "ultrasound_analysis",
            "pathology_slides",
        ]
    )

    # Voice commands for clinical workflow
    voice_commands: dict[str, str] = field(
        default_factory=lambda: {
            "show patient vitals": "display_vitals",
            "add progress note": "create_progress_note",
            "order labs": "initiate_lab_order",
            "review medications": "display_medication_list",
            "discharge summary": "create_discharge_summary",
        }
    )

    # Hands-free gestures for sterile environments
    custom_gestures: dict[str, str] = field(
        default_factory=lambda: {
            "swipe_left": "previous_image",
            "swipe_right": "next_image",
            "pinch_out": "zoom_in",
            "pinch_in": "zoom_out",
            "hold_palm": "pause",
        }
    )

    # EHR integrations
    integrations: dict[str, str] = field(
        default_factory=lambda: {
            "ehr_system": "epic",
            "lab_system": "cerner",
            "imaging_pacs": "merge_imaging",
            "pharmacy": "meditech",
        }
    )


def get_clinician_actions() -> list[dict[str, Any]]:
    """Return actions specific to clinicians"""
    return [
        {
            "name": "access_patient_record",
            "description": "Access patient medical record",
            "parameters": ["patient_id"],
            "requires_auth": True,
            "requires_confirmation": False,
        },
        {
            "name": "document_encounter",
            "description": "Document patient encounter via voice",
            "parameters": ["patient_id", "encounter_type", "notes"],
            "requires_auth": True,
        },
        {
            "name": "review_labs",
            "description": "Review laboratory results",
            "parameters": ["patient_id", "date_range"],
        },
        {
            "name": "order_medications",
            "description": "Prescribe medications",
            "parameters": ["patient_id", "medications", "dosage", "instructions"],
            "requires_confirmation": True,
            "requires_auth": True,
        },
        {
            "name": "view_imaging",
            "description": "View medical images",
            "parameters": ["patient_id", "study_id", "modality"],
        },
        {
            "name": "analyze_imaging",
            "description": "Get AI-assisted imaging analysis",
            "parameters": ["image_data", "analysis_type"],
            "requires_auth": True,
        },
        {
            "name": "check_drug_interactions",
            "description": "Check for medication interactions",
            "parameters": ["medication_list"],
        },
        {
            "name": "create_care_plan",
            "description": "Create or update care plan",
            "parameters": ["patient_id", "goals", "interventions"],
        },
        {
            "name": "coordinate_care",
            "description": "Send care coordination message",
            "parameters": ["recipient", "patient_id", "message"],
            "requires_confirmation": True,
        },
    ]


def get_clinician_tools() -> list[dict[str, Any]]:
    """Return tools specific to clinicians"""
    return [
        {
            "name": "ehr_connector",
            "category": "data",
            "description": "Secure connection to EHR systems",
            "requires_auth": True,
        },
        {
            "name": "clinical_dict",
            "category": "data",
            "description": "Medical dictionary and drug reference",
        },
        {
            "name": "calculation_engine",
            "category": "analysis",
            "description": "Medical calculators (dosing, scores, etc.)",
        },
        {
            "name": "imaging_viewer",
            "category": "analysis",
            "description": "DICOM viewer with annotation support",
        },
        {
            "name": "voice_scribe",
            "category": "automation",
            "description": "Clinical voice documentation",
        },
        {
            "name": "secure_messaging",
            "category": "communication",
            "description": "HIPAA-compliant messaging",
            "requires_auth": True,
        },
    ]


# Example workflow: Patient Round
PATIENT_ROUND_WORKFLOW = {
    "name": "patient_round",
    "steps": [
        {
            "step": 1,
            "action": "authenticate",
            "input_modality": "voice",
            "description": "Voice authentication for HIPAA compliance",
        },
        {
            "step": 2,
            "action": "load_patient_list",
            "description": "Display assigned patients for rounds",
        },
        {
            "step": 3,
            "action": "select_patient",
            "input_modality": "voice",
            "description": "Select patient by name or room number",
        },
        {
            "step": 4,
            "action": "display_summary",
            "output_modality": "visual",
            "description": "Show overnight events, vitals, new labs",
        },
        {
            "step": 5,
            "action": "examine_patient",
            "input_modalities": ["voice", "vision"],
            "description": "Document findings during examination",
        },
        {
            "step": 6,
            "action": "update_orders",
            "input_modality": "voice",
            "description": "Modify orders based on assessment",
        },
        {
            "step": 7,
            "action": "document_progress_note",
            "input_modality": "voice",
            "description": "Generate SOAP note from conversation",
        },
        {
            "step": 8,
            "action": "sign_orders",
            "requires_confirmation": True,
            "description": "Review and sign all new orders",
        },
    ],
}
