"""Multimodal fusion engine.

Combines observations across voice/vision/gesture/sensor into one coherent
fused state per session: deduplicated entities, merged confidence,
conflict detection, provenance, timestamps, active object and task.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from src.core.contracts import Entity, Observation, utcnow


@dataclass
class Conflict:
    entity_type: str
    values: list[str]
    modalities: list[str]
    kept: str


@dataclass
class FusedState:
    session_id: str
    entities: list[Entity] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    active_object: dict[str, str] | None = field(default=None)
    current_task: str | None = None
    conflicts: list[Conflict] = field(default_factory=list)

    def entity(self, type_name: str) -> Entity | None:
        for entity in self.entities:
            if entity.type == type_name:
                return entity
        return None


_MAX_OBSERVATIONS = 50


class MultimodalFusionEngine:
    """Stateful per-session fusion of multimodal observations."""

    def __init__(self) -> None:
        self._observations: dict[str, deque[Observation]] = {}
        self._tasks: dict[str, str] = {}

    def observe(self, session_id: str, observation: Observation) -> FusedState:
        observation.session_id = session_id
        if observation.timestamp is None:
            observation.timestamp = utcnow()
        window = self._observations.setdefault(session_id, deque(maxlen=_MAX_OBSERVATIONS))
        window.append(observation)
        return self.get_fused(session_id)

    def set_task(self, session_id: str, task: str) -> None:
        self._tasks[session_id] = task

    def get_fused(self, session_id: str) -> FusedState:
        window = list(self._observations.get(session_id, []))
        entities = self._merge_entities(window)
        conflicts = self._detect_conflicts(window)
        return FusedState(
            session_id=session_id,
            entities=entities,
            observations=window[-10:],
            active_object=self._active_object(window),
            current_task=self._tasks.get(session_id),
            conflicts=conflicts,
        )

    def clear(self, session_id: str) -> None:
        self._observations.pop(session_id, None)
        self._tasks.pop(session_id, None)

    # -- internals -----------------------------------------------------
    def _merge_entities(self, window: list[Observation]) -> list[Entity]:
        """Deduplicate by (type, value); keep max confidence, newest source."""
        merged: dict[str, Entity] = {}
        order: list[str] = []
        for obs in window:
            for entity in obs.entities:
                key = f"{entity.type}::{entity.value}"
                existing = merged.get(key)
                weight = obs.confidence * entity.confidence
                if existing is None:
                    order.append(key)
                    merged[key] = Entity(
                        type=entity.type,
                        value=entity.value,
                        confidence=weight,
                        source=f"{obs.modality}:{entity.source}",
                    )
                elif weight > existing.confidence:
                    existing.confidence = weight
                    existing.source = f"{obs.modality}:{entity.source}"
        # Most confident first; recency breaks ties via observation order.
        return sorted(
            (merged[k] for k in order),
            key=lambda e: e.confidence,
            reverse=True,
        )

    def _detect_conflicts(self, window: list[Observation]) -> list[Conflict]:
        by_type: dict[str, dict[str, str]] = {}
        for obs in window[-10:]:
            for entity in obs.entities:
                by_type.setdefault(entity.type, {})[str(entity.value)] = obs.modality
        conflicts = []
        for entity_type, values in by_type.items():
            if len(values) > 1:
                ordered = sorted(values)
                conflicts.append(
                    Conflict(
                        entity_type=entity_type,
                        values=ordered,
                        modalities=[values[v] for v in ordered],
                        kept=ordered[0],
                    )
                )
        return conflicts

    def _active_object(self, window: list[Observation]) -> dict[str, str] | None:
        for obs in reversed(window):
            if obs.modality == "vision":
                for entity in obs.entities:
                    if entity.type in ("object", "equipment"):
                        return {
                            "label": str(entity.value),
                            "source": entity.source,
                        }
            if obs.modality == "gesture" and isinstance(obs.content, dict):
                target = obs.content.get("target")
                if target:
                    return {"label": str(target), "source": "gesture"}
        return None


def merge_confidence(confidences: list[float], weights: list[float] | None = None) -> float:
    """Weighted-average confidence in [0, 1]. Empty input -> 0.0."""
    if not confidences:
        return 0.0
    if weights is None:
        weights = [1.0] * len(confidences)
    total = sum(weights)
    if total <= 0:
        return 0.0
    merged = sum(c * w for c, w in zip(confidences, weights, strict=True)) / total
    return max(0.0, min(1.0, merged))
