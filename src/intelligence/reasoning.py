"""Context enrichment: attach session truth to a raw intent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.core.contracts import Entity, Intent
from src.multimodal.fusion import FusedState


@dataclass
class EnrichedIntent:
    intent: Intent
    user_id: str = ""
    session_id: str = ""
    vertical: str = ""
    current_task: str = ""
    text: str = ""
    active_object: dict[str, str] = field(default_factory=dict)
    fused_entities: list[Entity] = field(default_factory=list)
    preferences: dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.intent.name

    def entity(self, type_name: str) -> Entity | None:
        found = self.intent.entity(type_name)
        if found is not None:
            return found
        for entity in self.fused_entities:
            if entity.type == type_name:
                return entity
        return None


def enrich(
    intent: Intent,
    *,
    user_id: str = "",
    session_id: str = "",
    vertical: str = "",
    current_task: str = "",
    text: str = "",
    fused: FusedState | None = None,
    preferences: dict[str, Any] | None = None,
) -> EnrichedIntent:
    """Merge intent with fused multimodal entities (intent wins conflicts)."""
    fused_entities: list[Entity] = []
    active_object: dict[str, str] = {}
    if fused is not None:
        known = {e.type for e in intent.entities}
        fused_entities = [e for e in fused.entities if e.type not in known]
        if fused.active_object:
            active_object = dict(fused.active_object)
    return EnrichedIntent(
        intent=intent,
        user_id=user_id,
        session_id=session_id,
        vertical=vertical,
        current_task=current_task or "",
        text=text,
        active_object=active_object,
        fused_entities=fused_entities,
        preferences=dict(preferences or {}),
    )
