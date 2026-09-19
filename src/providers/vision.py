"""Vision provider stack: detection behind one interface.

* :class:`LocalVisionProvider` — really normalizes structured device
  frames (``{"detections": [...]}``); raw image bytes without a model
  return an explicit empty result, never a canned fake detection.
* :class:`MockVisionProvider` — deterministic catalog detections for
  offline demos/tests (provenance ``"mock"``).
* :class:`HTTPVisionProvider` — POSTs to a configured detection endpoint.
"""

from __future__ import annotations

import base64
import json
import logging
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from src.core.config import Settings
from src.core.contracts import Detection
from src.core.errors import ProviderError, ValidationError

logger = logging.getLogger(__name__)

ImageInput = bytes | dict[str, Any]


@dataclass
class VisionAnalysis:
    detections: list[Detection] = field(default_factory=list)
    description: str = ""
    text_spans: list[str] = field(default_factory=list)
    confidence: float = 1.0
    provider: str = "local"
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_detections(raw: Any) -> list[Detection]:
    """Validate and normalize a raw detection list (raises ValidationError)."""
    if not isinstance(raw, list):
        raise ValidationError("detections must be a list")
    detections: list[Detection] = []
    for item in raw:
        if not isinstance(item, dict) or "label" not in item:
            raise ValidationError(f"Invalid detection entry: {item!r}")
        try:
            confidence = float(item.get("confidence", 0.0))
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Bad detection confidence: {item!r}") from exc
        if not 0.0 <= confidence <= 1.0:
            raise ValidationError(f"Confidence out of range: {item!r}")
        bbox = item.get("bbox")
        if bbox is not None:
            bbox = [float(v) for v in bbox]
            if len(bbox) != 4:
                raise ValidationError(f"bbox must have 4 values: {item!r}")
        attributes = item.get("attributes", {})
        if not isinstance(attributes, dict):
            raise ValidationError(f"attributes must be a mapping: {item!r}")
        detections.append(
            Detection(
                label=str(item["label"]),
                confidence=confidence,
                bbox=bbox,
                attributes=attributes,
                track_id=item.get("track_id"),
            )
        )
    return detections


class VisionProvider(ABC):
    name = "base"

    @abstractmethod
    async def analyze(
        self, image: ImageInput, metadata: dict[str, Any] | None = None, timeout: float = 30.0
    ) -> VisionAnalysis: ...


class LocalVisionProvider(VisionProvider):
    """Normalize structured frames; refuse to hallucinate on raw bytes."""

    name = "local"

    async def analyze(
        self, image: ImageInput, metadata: dict[str, Any] | None = None, timeout: float = 30.0
    ) -> VisionAnalysis:
        metadata = metadata or {}
        if isinstance(image, dict):
            detections = normalize_detections(image.get("detections", []))
            labels = [d.label for d in detections[:3]]
            return VisionAnalysis(
                detections=detections,
                description=f"Detected: {', '.join(labels)}" if labels else "No objects detected",
                text_spans=list(image.get("text_spans", [])),
                confidence=min((d.confidence for d in detections), default=0.0),
                provider=self.name,
            )
        return VisionAnalysis(
            detections=[],
            description="No local vision model: no detections",
            confidence=0.0,
            provider=self.name,
            metadata={"warning": "raw bytes require a configured vision model"},
        )


MOCK_CATALOG: dict[str, dict[str, Any]] = {
    "pump": {
        "label": "industrial_pump",
        "confidence": 0.94,
        "bbox": [100.0, 150.0, 300.0, 450.0],
        "attributes": {
            "model": "XJ-400",
            "serial": "ABC-8821",
            "equipment_id": "PUMP-XJ400-8821",
            "visible_issue": "cracked valve",
        },
    },
    "valve": {
        "label": "valve",
        "confidence": 0.91,
        "bbox": [180.0, 260.0, 240.0, 330.0],
        "attributes": {"part_id": "VALVE-442"},
    },
}


class MockVisionProvider(VisionProvider):
    """Deterministic catalog detections (clearly marked mock)."""

    name = "mock"

    async def analyze(
        self, image: ImageInput, metadata: dict[str, Any] | None = None, timeout: float = 30.0
    ) -> VisionAnalysis:
        metadata = metadata or {}
        if isinstance(image, dict) and image.get("detections"):
            detections = normalize_detections(image["detections"])
            provider = "mock+local"
        else:
            hint = str(metadata.get("hint", "pump")).lower()
            key = "valve" if "valve" in hint else "pump"
            item = MOCK_CATALOG[key]
            detections = [
                Detection(
                    label=item["label"],
                    confidence=item["confidence"],
                    bbox=list(item["bbox"]),
                    attributes=dict(item["attributes"]),
                    track_id="mock-track-1",
                )
            ]
            provider = self.name
        question = str(metadata.get("question", ""))
        return VisionAnalysis(
            detections=detections,
            description=f"Mock analysis of: {question}"
            if question
            else "Mock scene: industrial pump",
            confidence=min((d.confidence for d in detections), default=0.0),
            provider=provider,
            metadata={"mock": True},
        )


class HTTPVisionProvider(VisionProvider):
    """POSTs base64 image + metadata to a detection endpoint."""

    name = "http"

    def __init__(self, url: str, api_key: str = "") -> None:
        if not url:
            raise ProviderError("url is required for HTTP vision provider")
        self.url = url
        self.api_key = api_key

    async def analyze(
        self, image: ImageInput, metadata: dict[str, Any] | None = None, timeout: float = 30.0
    ) -> VisionAnalysis:
        import asyncio

        if isinstance(image, dict):
            payload_image: Any = image
        else:
            payload_image = {"image_b64": base64.b64encode(bytes(image)).decode()}
        body = json.dumps({"image": payload_image, "metadata": metadata or {}}).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        def _post() -> dict[str, Any]:
            request = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    data = json.loads(response.read().decode())
            except Exception as exc:
                raise ProviderError(f"Vision request failed: {exc}") from exc
            if not isinstance(data, dict) or "detections" not in data:
                raise ProviderError("Malformed vision response")
            return data

        data = await asyncio.to_thread(_post)
        detections = normalize_detections(data["detections"])
        return VisionAnalysis(
            detections=detections,
            description=str(data.get("description", "")),
            text_spans=list(data.get("text_spans", [])),
            confidence=min((d.confidence for d in detections), default=0.0),
            provider=self.name,
        )


def vision_provider_from_settings(settings: Settings) -> VisionProvider:
    if settings.vision_provider == "http":
        if not settings.vision_http_url:
            logger.warning("Vision HTTP URL missing; using mock provider")
            return MockVisionProvider()
        return HTTPVisionProvider(url=settings.vision_http_url, api_key=settings.api_key)
    if settings.vision_provider == "local":
        return LocalVisionProvider()
    return MockVisionProvider()
