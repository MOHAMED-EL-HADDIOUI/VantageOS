"""Gesture provider stack: recognition behind one interface."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from src.core.config import Settings
from src.core.errors import ValidationError

logger = logging.getLogger(__name__)

SUPPORTED_GESTURES = (
    "point",
    "select",
    "confirm",
    "cancel",
    "swipe",
    "pinch",
    "wave",
    "thumbs_up",
    "thumbs_down",
    "stop",
)


@dataclass
class GestureReading:
    gesture: str
    confidence: float = 1.0
    target: str | None = None
    coordinates: dict[str, Any] = field(default_factory=dict)
    provider: str = "local"
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_gesture(raw: Any, supported: tuple[str, ...] = SUPPORTED_GESTURES) -> GestureReading:
    """Validate a structured gesture frame (raises ValidationError)."""
    if not isinstance(raw, dict) or "gesture" not in raw:
        raise ValidationError(f"Invalid gesture frame: {raw!r}")
    gesture = str(raw["gesture"]).lower()
    if gesture not in supported:
        raise ValidationError(f"Unsupported gesture: {gesture!r}")
    try:
        confidence = float(raw.get("confidence", 0.0))
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Bad gesture confidence: {raw!r}") from exc
    coordinates = raw.get("coordinates", {})
    if not isinstance(coordinates, dict):
        raise ValidationError("coordinates must be a mapping")
    return GestureReading(
        gesture=gesture,
        confidence=max(0.0, min(1.0, confidence)),
        target=raw.get("target"),
        coordinates=coordinates,
        provider="local",
    )


class GestureProvider(ABC):
    name = "base"

    @abstractmethod
    async def recognize(self, data: Any, timeout: float = 30.0) -> GestureReading: ...


class LocalGestureProvider(GestureProvider):
    """Validate structured tracker frames; no model, no hallucinations."""

    name = "local"

    def __init__(self, supported: tuple[str, ...] = SUPPORTED_GESTURES) -> None:
        self.supported = supported

    async def recognize(self, data: Any, timeout: float = 30.0) -> GestureReading:
        return normalize_gesture(data, self.supported)


class MockGestureProvider(GestureProvider):
    """Deterministic gestures for offline demos/tests (provenance mock)."""

    name = "mock"

    async def recognize(self, data: Any, timeout: float = 30.0) -> GestureReading:
        if isinstance(data, dict) and "gesture" in data:
            reading = normalize_gesture(data)
            reading.provider = "mock+local"
            return reading
        if isinstance(data, str) and data.lower() in SUPPORTED_GESTURES:
            return GestureReading(gesture=data.lower(), confidence=0.9, provider=self.name)
        return GestureReading(
            gesture="point",
            confidence=0.92,
            target="valve",
            coordinates={"x": 320, "y": 240},
            provider=self.name,
            metadata={"mock": True},
        )


def gesture_provider_from_settings(settings: Settings) -> GestureProvider:
    if settings.gesture_provider == "local":
        return LocalGestureProvider()
    return MockGestureProvider()
