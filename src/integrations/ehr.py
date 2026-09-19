"""Mock EHR (workflow/documentation demo only — never diagnosis)."""

from __future__ import annotations

from typing import Any


class MockEHR:
    """Fictional patients, visits, documents, and imaging metadata."""

    def __init__(self) -> None:
        self.patients: dict[str, dict[str, Any]] = {
            "PAT-001": {
                "patient_id": "PAT-001",
                "name": "Alex Morgan",
                "dob": "1984-03-12",
                "allergies": ["penicillin"],
                "conditions": ["hypertension"],
            }
        }
        self.visits: dict[str, list[dict[str, Any]]] = {
            "PAT-001": [
                {"date": "2026-07-19", "reason": "annual physical", "provider": "Dr. Lee"},
                {"date": "2026-08-30", "reason": "bp follow-up", "provider": "Dr. Lee"},
            ]
        }
        self.documents: dict[str, dict[str, Any]] = {}
        self.images: dict[str, dict[str, Any]] = {
            "IMG-771": {
                "image_id": "IMG-771",
                "modality": "CR",
                "body_part": "chest",
                "acquired": "2026-09-10",
                "patient_id": "PAT-001",
            }
        }
        self._seq = 900

    def patient_record(self, patient_id: str) -> dict[str, Any]:
        patient = self.patients.get(patient_id)
        if patient is None:
            raise KeyError(f"Unknown patient: {patient_id!r}")
        return dict(patient)

    def visit_history(self, patient_id: str) -> dict[str, Any]:
        if patient_id not in self.patients:
            raise KeyError(f"Unknown patient: {patient_id!r}")
        return {"patient_id": patient_id, "visits": list(self.visits.get(patient_id, []))}

    def document(self, document_id: str) -> dict[str, Any]:
        doc = self.documents.get(document_id)
        if doc is None:
            raise KeyError(f"Unknown document: {document_id!r}")
        return dict(doc)

    def summarize(self, text: str) -> dict[str, Any]:
        words = text.split()
        return {"summary": " ".join(words[:40]), "word_count": len(words)}

    def draft_documentation(
        self, patient_id: str, content: str, kind: str = "visit_note"
    ) -> dict[str, Any]:
        if patient_id not in self.patients:
            raise KeyError(f"Unknown patient: {patient_id!r}")
        self._seq += 1
        doc_id = f"DOC-{self._seq}"
        record = {
            "document_id": doc_id,
            "patient_id": patient_id,
            "kind": kind,
            "status": "draft",
            "content": content,
            "warning": "Draft only — requires clinician review and signature.",
        }
        self.documents[doc_id] = record
        return dict(record)

    def image_metadata(self, image_id: str) -> dict[str, Any]:
        image = self.images.get(image_id)
        if image is None:
            raise KeyError(f"Unknown image: {image_id!r}")
        return dict(image)
