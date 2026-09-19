"""Gesture Processor: provider-based recognition + context-aware intents."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.core.contracts import Entity, Observation
from src.core.errors import ProviderError
from src.providers.gesture import (
    SUPPORTED_GESTURES,
    GestureProvider,
    MockGestureProvider,
)

logger = logging.getLogger(__name__)

_GESTURE_INTENTS = {
    "point": "select_object",
    "select": "select_object",
    "swipe": "navigate",
    "pinch": "zoom",
    "wave": "greet",
    "thumbs_up": "confirm",
    "confirm": "confirm_action",
    "stop": "cancel",
    "cancel": "cancel_action",
    "thumbs_down": "flag_issue",
}


@dataclass
class GestureResult:
    """Result from gesture processing."""

    gesture_type: str
    confidence: float
    parameters: dict[str, Any] = field(default_factory=dict)
    intent: str | None = None
    actions: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    provider: str = "mock"


class GestureProcessor:
    """Gesture input with pluggable providers (mock/local)."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.provider: GestureProvider = MockGestureProvider()
        self.on_device_model = None
        self.cloud_endpoint = self.config.get("cloud_endpoint")
        self.supported_gestures = self.config.get("gestures", list(SUPPORTED_GESTURES))
        self.min_confidence = self.config.get("min_confidence", 0.6)
        if str(self.config.get("provider", "mock")) == "local":
            from src.providers.gesture import LocalGestureProvider

            self.provider = LocalGestureProvider(tuple(self.supported_gestures))
        logger.info("GestureProcessor initialized (provider=%s)", self.provider.name)

    async def initialize(self):
        self.on_device_model = self._load_on_device_model()
        logger.info("GestureProcessor models loaded")

    def _load_on_device_model(self) -> Any:
        return {"status": "loaded", "model_type": "hand_tracking"}

    @classmethod
    def with_provider(
        cls, provider: GestureProvider, config: dict | None = None
    ) -> GestureProcessor:
        instance = cls(config)
        instance.provider = provider
        return instance

    async def process(self, input_data: Any, context_state: Any) -> GestureResult:
        gesture_data = input_data.content
        try:
            reading = await self.provider.recognize(gesture_data)
            warnings: list[str] = []
        except ProviderError as exc:
            logger.warning("Gesture provider failed: %s", exc)
            return GestureResult(
                gesture_type="unknown",
                confidence=0.0,
                warnings=[str(exc)],
                provider="unavailable",
            )
        if reading.confidence < self.min_confidence:
            logger.warning("Low confidence gesture: %s (%s)", reading.gesture, reading.confidence)
            warnings = [f"low confidence: {reading.confidence:.2f}"]
        else:
            warnings = []
        intent = self._map_to_intent(reading.gesture, context_state)
        params = dict(reading.coordinates)
        if reading.target:
            params["target"] = reading.target
        actions = await self._generate_actions(reading.gesture, params, context_state)
        return GestureResult(
            gesture_type=reading.gesture,
            confidence=reading.confidence,
            parameters=params,
            intent=intent,
            actions=actions,
            metadata={
                "processed_at": datetime.now().isoformat(),
                "processing_mode": reading.provider,
                **reading.metadata,
            },
            warnings=warnings,
            provider=reading.provider,
        )

    def observation(self, result: GestureResult, session_id: str = "") -> Observation:
        content: dict[str, Any] = {"gesture": result.gesture_type, **result.parameters}
        entities = [Entity("gesture", result.gesture_type, result.confidence, result.provider)]
        if result.parameters.get("target"):
            entities.append(
                Entity("target", result.parameters["target"], result.confidence, result.provider)
            )
        return Observation(
            modality="gesture",
            content=content,
            session_id=session_id,
            entities=entities,
            confidence=result.confidence,
            provenance=f"gesture:{result.provider}",
        )

    def _map_to_intent(self, gesture_type: str, context_state: Any) -> str | None:
        base_intent = _GESTURE_INTENTS.get(gesture_type)
        current_task = getattr(context_state, "current_task", None) if context_state else None
        if current_task == "viewing_details" and gesture_type == "swipe":
            return "next_item"
        if current_task == "confirmation_dialog" and gesture_type == "thumbs_up":
            return "confirm_action"
        return base_intent

    async def _generate_actions(
        self, gesture_type: str, params: dict, context_state: Any
    ) -> list[dict[str, Any]]:
        actions = []
        if gesture_type in ("point", "select"):
            actions.append(
                {
                    "type": "select",
                    "payload": {
                        "target": params.get("target", "object_at_coordinates"),
                        "coordinates": {k: params[k] for k in ("x", "y") if k in params},
                    },
                }
            )
        elif gesture_type == "swipe":
            actions.append(
                {"type": "navigate", "payload": {"direction": params.get("direction", "right")}}
            )
        elif gesture_type in ("thumbs_up", "confirm"):
            actions.append({"type": "confirm", "payload": {"source": "gesture"}})
        elif gesture_type in ("stop", "cancel"):
            actions.append({"type": "cancel", "payload": {"source": "gesture"}})
        return actions

    async def track_hands(self, frame_data: bytes) -> list[dict[str, Any]]:
        return [{"hand_id": 1, "landmarks": [], "gesture": "open", "confidence": 0.95}]

    def register_custom_gesture(self, name: str, pattern: dict[str, Any]):
        if name not in self.supported_gestures:
            self.supported_gestures.append(name)
        if isinstance(self.provider, object) and hasattr(self.provider, "supported"):
            try:
                supported = tuple(self.provider.supported)  # type: ignore[attr-defined]
                if name not in supported:
                    self.provider.supported = supported + (name,)  # type: ignore[attr-defined]
            except AttributeError:
                pass
        logger.info("Registered custom gesture: %s", name)

    async def calibrate_for_user(self, user_id: str, sample_gestures: list[Any]):
        logger.info("Calibrating gestures for user: %s", user_id)
