"""Mock work-order + inventory systems (deterministic, session-consistent)."""

from __future__ import annotations

from typing import Any


class MockWorkOrderSystem:
    """In-memory work orders + equipment registry with realistic seed data."""

    def __init__(self) -> None:
        self.equipment: dict[str, dict[str, Any]] = {
            "PUMP-XJ400-8821": {
                "equipment_id": "PUMP-XJ400-8821",
                "model": "XJ-400",
                "serial": "ABC-8821",
                "kind": "industrial_pump",
                "status": "degraded",
                "location": "Building B — Pump Room 2",
                "last_service": "2026-08-14",
                "open_incidents": [
                    {"id": "INC-2091", "title": "valve instability", "severity": "medium"}
                ],
                "recommended_part": "VALVE-442",
            },
            "HVAC-RT5-0117": {
                "equipment_id": "HVAC-RT5-0117",
                "model": "RT-5",
                "serial": "H117",
                "kind": "hvac",
                "status": "operational",
                "location": "Roof — Unit 5",
                "last_service": "2026-09-02",
                "open_incidents": [],
                "recommended_part": "FILTER-X9",
            },
        }
        self.guides: dict[str, dict[str, Any]] = {
            "PUMP-XJ400-8821": {
                "equipment_id": "PUMP-XJ400-8821",
                "title": "XJ-400 valve replacement",
                "steps": [
                    "Lock out power and close inlet valve.",
                    "Drain residual pressure via bleed port.",
                    "Remove valve bonnet (4x M10 bolts).",
                    "Replace cartridge with VALVE-442.",
                    "Reassemble, pressurize, leak-check.",
                ],
            }
        }
        self.work_orders: dict[str, dict[str, Any]] = {}
        self._seq = 1000

    def identify(self, label: str = "", equipment_id: str = "") -> dict[str, Any]:
        if equipment_id and equipment_id in self.equipment:
            return dict(self.equipment[equipment_id])
        for unit in self.equipment.values():
            if label.lower() in (unit["kind"], unit["model"].lower(), unit["equipment_id"].lower()):
                return dict(unit)
        raise KeyError(f"Unknown equipment: {label or equipment_id!r}")

    def service_history(self, equipment_id: str) -> dict[str, Any]:
        unit = self.equipment.get(equipment_id)
        if unit is None:
            raise KeyError(f"Unknown equipment: {equipment_id!r}")
        return {
            "equipment_id": equipment_id,
            "status": unit["status"],
            "last_service": unit["last_service"],
            "open_incidents": list(unit["open_incidents"]),
            "recommended_part": unit["recommended_part"],
            "service_count_12m": 4,
        }

    def repair_guide(self, equipment_id: str) -> dict[str, Any]:
        guide = self.guides.get(equipment_id)
        if guide is None:
            return {
                "equipment_id": equipment_id,
                "title": "General inspection",
                "steps": ["Power down unit.", "Visual inspection.", "Log findings with photos."],
            }
        return dict(guide)

    def diagnose(self, equipment_id: str, symptoms: str = "") -> dict[str, Any]:
        unit = self.equipment.get(equipment_id)
        if unit is None:
            raise KeyError(f"Unknown equipment: {equipment_id!r}")
        return {
            "equipment_id": equipment_id,
            "likely_cause": "valve degradation"
            if unit["status"] == "degraded"
            else "no fault found",
            "confidence": 0.82,
            "symptoms": symptoms,
            "recommended_actions": [
                "retrieve service history",
                "inspect valve",
                "check VALVE-442 stock",
            ],
        }

    def create_work_order(
        self, equipment_id: str, notes: str = "", parts: list[str] | None = None
    ) -> dict[str, Any]:
        self._seq += 1
        wo_id = f"WO-{self._seq}"
        record = {
            "work_order_id": wo_id,
            "equipment_id": equipment_id,
            "status": "open",
            "notes": notes,
            "parts": parts or [],
        }
        self.work_orders[wo_id] = record
        return dict(record)


class MockInventorySystem:
    """In-memory parts inventory."""

    def __init__(self) -> None:
        self.parts: dict[str, dict[str, Any]] = {
            "VALVE-442": {
                "part_id": "VALVE-442",
                "name": "XJ-400 valve cartridge",
                "stock": 7,
                "price_usd": 189.0,
            },
            "PUMP-SEAL-118": {
                "part_id": "PUMP-SEAL-118",
                "name": "Pump shaft seal",
                "stock": 0,
                "price_usd": 64.5,
            },
            "FILTER-X9": {
                "part_id": "FILTER-X9",
                "name": "HVAC return filter",
                "stock": 23,
                "price_usd": 12.0,
            },
        }
        self.orders: dict[str, dict[str, Any]] = {}
        self._seq = 5000

    def identify_part(self, part_id: str = "", description: str = "") -> dict[str, Any]:
        if part_id in self.parts:
            return dict(self.parts[part_id])
        for part in self.parts.values():
            if description.lower() in part["name"].lower():
                return dict(part)
        raise KeyError(f"Unknown part: {part_id or description!r}")

    def check(self, part_id: str) -> dict[str, Any]:
        part = self.parts.get(part_id)
        if part is None:
            raise KeyError(f"Unknown part: {part_id!r}")
        return {"part_id": part_id, "stock": part["stock"], "available": part["stock"] > 0}

    def order(self, part_id: str, quantity: int = 1, idempotency_key: str = "") -> dict[str, Any]:
        part = self.parts.get(part_id)
        if part is None:
            raise KeyError(f"Unknown part: {part_id!r}")
        if quantity < 1:
            raise ValueError("quantity must be >= 1")
        for existing in self.orders.values():
            if existing.get("idempotency_key") == idempotency_key and idempotency_key:
                return {**existing, "duplicate": True}
        if part["stock"] < quantity:
            return {
                "ordered": False,
                "part_id": part_id,
                "reason": "insufficient stock",
                "stock": part["stock"],
            }
        part["stock"] -= quantity
        self._seq += 1
        order_id = f"PO-{self._seq}"
        record = {
            "order_id": order_id,
            "part_id": part_id,
            "quantity": quantity,
            "total_usd": round(part["price_usd"] * quantity, 2),
            "status": "created",
            "idempotency_key": idempotency_key,
        }
        self.orders[order_id] = record
        return dict(record)
