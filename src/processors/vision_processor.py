"""Vision Processor: provider-based detection + scene understanding.

Pipeline: image/frame -> VisionProvider.analyze -> normalized detections ->
VisionResult. The local provider really validates structured device frames;
raw bytes without a model yield an explicit empty result (never fakes).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.core.contracts import Detection, Entity, Observation
from src.core.errors import ProviderError
from src.providers.vision import (
    MockVisionProvider,
    VisionAnalysis,
    VisionProvider,
)

logger = logging.getLogger(__name__)


@dataclass
class DetectedObject:
    """Represents a detected object in an image."""

    label: str
    confidence: float
    bounding_box: dict[str, int] | None = None
    properties: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_detection(cls, detection: Detection) -> DetectedObject:
        bbox = None
        if detection.bbox is not None:
            x1, y1, x2, y2 = (int(v) for v in detection.bbox)
            bbox = {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1}
        return cls(
            label=detection.label,
            confidence=detection.confidence,
            bounding_box=bbox,
            properties=dict(detection.attributes),
        )


@dataclass
class VisionResult:
    """Result from vision processing."""

    objects: list[DetectedObject] = field(default_factory=list)
    scene_description: str | None = None
    text_content: list[str] = field(default_factory=list)
    confidence: float = 1.0
    actions: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    detections: list[Detection] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    provider: str = "mock"


class VisionProcessor:
    """Visual input with pluggable vision providers (mock/local/http)."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.provider: VisionProvider = MockVisionProvider()
        self.on_device_model = None
        self.cloud_endpoint = self.config.get("cloud_endpoint")
        self.supported_models = self.config.get("models", ["yolo", "resnet"])
        self.min_confidence = self.config.get("min_confidence", 0.5)
        provider_name = str(self.config.get("provider", "mock"))
        if provider_name == "local":
            from src.providers.vision import LocalVisionProvider

            self.provider = LocalVisionProvider()
        logger.info("VisionProcessor initialized (provider=%s)", self.provider.name)

    async def initialize(self):
        self.on_device_model = self._load_on_device_model()
        logger.info("VisionProcessor models loaded")

    def _load_on_device_model(self) -> Any:
        return {"status": "loaded", "model_type": "object_detection"}

    @classmethod
    def with_provider(cls, provider: VisionProvider, config: dict | None = None) -> VisionProcessor:
        instance = cls(config)
        instance.provider = provider
        return instance

    async def process(self, input_data: Any, context_state: Any) -> VisionResult:
        image_data = input_data.content
        metadata = getattr(input_data, "metadata", {}) or {}
        if context_state is not None:
            env = getattr(context_state, "environment_context", {}) or {}
            metadata = {**metadata, "question": metadata.get("question") or env.get("question", "")}
        try:
            analysis = await self.provider.analyze(image_data, metadata)
            warnings: list[str] = []
        except ProviderError as exc:
            logger.warning("Vision provider failed: %s", exc)
            analysis = VisionAnalysis(description="vision unavailable", confidence=0.0)
            warnings = [str(exc)]
        warning = analysis.metadata.get("warning")
        if warning:
            warnings.append(str(warning))

        objects = [DetectedObject.from_detection(d) for d in analysis.detections]
        objects = [o for o in objects if o.confidence >= self.min_confidence]
        scene = analysis.description or self._generate_scene_description(objects)
        actions = await self._generate_actions(objects, context_state)
        return VisionResult(
            objects=objects,
            scene_description=scene,
            text_content=list(analysis.text_spans),
            confidence=analysis.confidence,
            actions=actions,
            metadata={
                "processed_at": datetime.now().isoformat(),
                "processing_mode": analysis.provider,
                **analysis.metadata,
            },
            detections=analysis.detections,
            warnings=warnings,
            provider=analysis.provider,
        )

    def observation(self, result: VisionResult, session_id: str = "") -> Observation:
        entities = [
            Entity("object", obj.label, obj.confidence, result.provider) for obj in result.objects
        ]
        for key in ("equipment_id", "model", "serial", "part_id"):
            for obj in result.objects:
                if key in obj.properties:
                    entities.append(
                        Entity(key, obj.properties[key], obj.confidence, result.provider)
                    )
        return Observation(
            modality="vision",
            content=result.scene_description or "",
            session_id=session_id,
            entities=entities,
            confidence=result.confidence,
            provenance=f"vision:{result.provider}",
        )

    def _generate_scene_description(self, objects: list[DetectedObject]) -> str:
        if not objects:
            return "No objects detected"
        labels = [obj.label for obj in objects[:3]]
        return f"Detected: {', '.join(labels)}"

    async def _generate_actions(
        self, objects: list[DetectedObject], context_state: Any
    ) -> list[dict[str, Any]]:
        actions = []
        for obj in objects:
            if obj.label in ["equipment", "machine", "device", "industrial_pump"]:
                equipment_id = obj.properties.get("equipment_id", obj.label)
                actions.append(
                    {"type": "get_service_history", "payload": {"equipment_id": equipment_id}}
                )
                actions.append(
                    {"type": "diagnose_equipment", "payload": {"equipment_id": equipment_id}}
                )
            if obj.label in ["valve", "part"] or "part_id" in obj.properties:
                actions.append(
                    {
                        "type": "identify_part",
                        "payload": {"part_id": obj.properties.get("part_id", obj.label)},
                    }
                )
        return actions

    async def identify_object(
        self, image_data: bytes, reference_database: str | None = None
    ) -> DetectedObject | None:
        analysis = await self.provider.analyze(image_data, {})
        if not analysis.detections:
            return None
        return DetectedObject.from_detection(analysis.detections[0])

    async def compare_images(self, image1: bytes, image2: bytes) -> dict[str, Any]:
        first = await self.provider.analyze(image1, {})
        second = await self.provider.analyze(image2, {})
        labels1 = {d.label for d in first.detections}
        labels2 = {d.label for d in second.detections}
        differences = sorted(labels1 ^ labels2)
        return {
            "similar": not differences,
            "differences": differences,
            "confidence": round(min(first.confidence, second.confidence), 3),
        }
