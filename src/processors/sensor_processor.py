"""Sensor Processor: normalized event ingestion + threshold alerts.

Accepts a mapping (single event) or list of mappings (batch). Each event is
validated into a :class:`SensorEvent`. Threshold breaches produce alert
actions (``send_notification``) instead of silent state.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from src.core.contracts import Entity, Observation, SensorEvent
from src.core.errors import ValidationError

logger = logging.getLogger(__name__)

SUPPORTED_SENSORS = (
    "temperature",
    "pressure",
    "motion",
    "proximity",
    "location",
    "device_state",
    "battery",
)

# sensor_type -> (low, high, unit) alert thresholds.
_THRESHOLDS: dict[str, dict[str, float]] = {
    "temperature": {"high": 80.0},
    "battery": {"low": 15.0},
    "pressure": {"high": 150.0},
}


@dataclass
class SensorResult:
    events: list[SensorEvent] = field(default_factory=list)
    alerts: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    confidence: float = 1.0
    warnings: list[str] = field(default_factory=list)
    provider: str = "local"


class SensorProcessor:
    """Streaming-compatible sensor ingestion."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.thresholds: dict[str, dict[str, float]] = dict(_THRESHOLDS)
        self.thresholds.update(self.config.get("thresholds", {}))
        logger.info("SensorProcessor initialized")

    async def initialize(self):
        logger.info("SensorProcessor ready")

    def _normalize_one(self, raw: Any) -> SensorEvent:
        if not isinstance(raw, dict):
            raise ValidationError(f"Sensor event must be a mapping: {raw!r}")
        sensor_type = str(raw.get("sensor_type", "")).lower()
        if sensor_type not in SUPPORTED_SENSORS:
            raise ValidationError(f"Unsupported sensor type: {sensor_type!r}")
        if "value" not in raw:
            raise ValidationError(f"Sensor event missing value: {raw!r}")
        return SensorEvent(
            sensor_type=sensor_type,
            value=raw["value"],
            unit=raw.get("unit"),
            source=str(raw.get("source", "device")),
            metadata={
                k: v for k, v in raw.items() if k not in ("sensor_type", "value", "unit", "source")
            },
        )

    async def process(self, input_data: Any, context_state: Any) -> SensorResult:
        content = input_data.content
        raws = content if isinstance(content, list) else [content]
        events: list[SensorEvent] = []
        warnings: list[str] = []
        for raw in raws:
            try:
                events.append(self._normalize_one(raw))
            except ValidationError as exc:
                logger.warning("Dropping invalid sensor event: %s", exc)
                warnings.append(str(exc))
        alerts = self._check_thresholds(events)
        actions = [
            {"type": "send_notification", "payload": {"message": alert["message"]}}
            for alert in alerts
        ]
        return SensorResult(events=events, alerts=alerts, actions=actions, warnings=warnings)

    def observation(self, result: SensorResult, session_id: str = "") -> Observation:
        entities = [
            Entity(f"sensor:{e.sensor_type}", e.value, result.confidence, "sensor")
            for e in result.events
        ]
        return Observation(
            modality="sensor",
            content={e.sensor_type: e.value for e in result.events},
            session_id=session_id,
            entities=entities,
            confidence=result.confidence,
            provenance="sensor:local",
        )

    def _check_thresholds(self, events: list[SensorEvent]) -> list[dict[str, Any]]:
        alerts = []
        for event in events:
            limits = self.thresholds.get(event.sensor_type, {})
            try:
                value = float(event.value)
            except (TypeError, ValueError):
                continue
            if "high" in limits and value > limits["high"]:
                alerts.append(
                    {
                        "sensor": event.sensor_type,
                        "level": "high",
                        "value": value,
                        "message": f"{event.sensor_type} above threshold: {value}",
                    }
                )
            if "low" in limits and value < limits["low"]:
                alerts.append(
                    {
                        "sensor": event.sensor_type,
                        "level": "low",
                        "value": value,
                        "message": f"{event.sensor_type} below threshold: {value}",
                    }
                )
        return alerts
