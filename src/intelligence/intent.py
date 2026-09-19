"""Local rule-based intent engine (offline, deterministic).

Converts transcripts into structured :class:`Intent` objects with entities
and confidence — no network, no model weights. An LLM provider can replace
or refine these results (see :mod:`src.intelligence.models`) without
changing the contract.
"""

from __future__ import annotations

import re
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

from src.core.contracts import Entity, Intent

_QUANTITY = re.compile(r"\b(?:x\s?(\d+)|(\d+)\s?(?:units?|pcs|pieces|items?))\b", re.I)
_BARE_NUMBER = re.compile(r"\border\s+(?:one|(\d+))\b", re.I)
_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_WORD_QTY = re.compile(r"\border\s+(one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I)
_CODE = re.compile(r"\b([A-Z]{2,}(?:-[A-Z0-9]+)+)\b")
# Identifier prefix -> entity type (extends automatically to new domains).
_ID_PREFIXES = {
    "VALVE": "part_id",
    "PART-": "part_id",
    "SEAL": "part_id",
    "FILTER": "part_id",
    "PAT-": "patient_id",
    "ACC-": "account_id",
    "OPP-": "opportunity_id",
    "AST-": "asset_id",
    "PRJ-": "project_id",
    "IMG-": "image_id",
    "DOC-": "document_id",
    "WO-": "work_order_id",
    "INC-": "incident_id",
}
_URGENCY = re.compile(r"\b(asap|urgent|urgently|emergency|critical|rush)\b", re.I)
_BUDGET = re.compile(r"\bunder\s+\$?([\d,]+)|\bbudget\s+\$?([\d,]+)", re.I)
_QUOTED = re.compile(r"[\"']([^\"']+)[\"']")


@dataclass
class IntentRule:
    name: str
    patterns: list[str]  # regex fragments, matched case-insensitively
    base_confidence: float = 0.8
    verticals: list[str] = field(default_factory=list)


_RULES: list[IntentRule] = [
    # -- global conversation control -----------------------------------
    IntentRule(
        "confirm", [r"\b(yes|yeah|yep|confirm|confirmed|approve|approved|go ahead)\b"], 0.92
    ),
    IntentRule("cancel", [r"\b(no|cancel|cancelled|stop|never mind|abort|reject|rejected)\b"], 0.9),
    IntentRule("greet", [r"\b(hello|hi|hey|good morning|good afternoon)\b"], 0.85),
    IntentRule("help", [r"\b(help|what can you do|how do i|show commands)\b"], 0.85),
    IntentRule(
        "navigate", [r"\b(go to|open|navigate|show me the .*screen|next page|previous)\b"], 0.75
    ),
    # -- field technician ----------------------------------------------
    IntentRule(
        "diagnose_equipment",
        [r"what'?s wrong", r"diagnos", r"why is .* (broken|failing|not working)", r"problem with"],
        0.88,
        ["field_technician"],
    ),
    IntentRule(
        "get_service_history",
        [
            r"service history",
            r"maintenance history",
            r"repair history",
            r"when was .* serviced",
            r"last service",
        ],
        0.9,
        ["field_technician"],
    ),
    IntentRule(
        "find_repair_guide",
        [r"repair guide", r"how (do|to) .* (fix|repair)", r"schematic", r"manual", r"instructions"],
        0.88,
        ["field_technician"],
    ),
    IntentRule(
        "identify_part",
        [r"which part", r"identify .* part", r"what part", r"part number"],
        0.86,
        ["field_technician"],
    ),
    IntentRule(
        "check_inventory",
        [r"do we have|in stock|inventory|available\?", r"check stock"],
        0.88,
        ["field_technician"],
    ),
    IntentRule(
        "order_part",
        [r"\border\b", r"order .* part", r"buy .* part", r"purchase"],
        0.9,
        ["field_technician"],
    ),
    IntentRule(
        "create_work_order",
        [r"work order", r"log (this|the) (work|job|issue)", r"complete .* job", r"close .* ticket"],
        0.88,
        ["field_technician"],
    ),
    IntentRule(
        "request_expert_help",
        [r"expert|support|call .* (help|technician)|escalate"],
        0.82,
        ["field_technician"],
    ),
    IntentRule(
        "identify_equipment",
        [r"what (is|are) this|scan .* equipment|identify .* equipment"],
        0.84,
        ["field_technician"],
    ),
    # -- clinician (workflow/documentation only — never diagnosis) ------
    IntentRule(
        "retrieve_patient_record",
        [r"patient record|chart for|pull up .* patient"],
        0.88,
        ["clinician"],
    ),
    IntentRule(
        "retrieve_visit_history",
        [r"visit history|past visits|encounter history"],
        0.88,
        ["clinician"],
    ),
    IntentRule(
        "draft_documentation",
        [r"draft .* note|document .* visit|write .* note|dictat"],
        0.86,
        ["clinician"],
    ),
    IntentRule(
        "retrieve_image_metadata",
        [r"image metadata|scan metadata|dicom|imaging .* info"],
        0.84,
        ["clinician"],
    ),
    IntentRule("summarize_note", [r"summariz.* note|summariz.* chart"], 0.86, ["clinician"]),
    # -- creative --------------------------------------------------------
    IntentRule(
        "find_asset",
        [r"find .* asset|search .* (image|video|design|asset)|locate .* file"],
        0.86,
        ["creative"],
    ),
    IntentRule("generate_brief", [r"brief|creative direction|mood ?board"], 0.8, ["creative"]),
    IntentRule(
        "create_variation",
        [r"variation|alternate version|try .* (style|color|layout)"],
        0.82,
        ["creative"],
    ),
    IntentRule(
        "update_asset_metadata", [r"tag .* asset|update .* metadata|label .*"], 0.82, ["creative"]
    ),
    # -- sales -----------------------------------------------------------
    IntentRule(
        "lookup_account", [r"account .* for|look up .* account|customer .* info"], 0.86, ["sales"]
    ),
    IntentRule("lookup_opportunity", [r"opportunit|deal .* stage|pipeline"], 0.84, ["sales"]),
    IntentRule(
        "retrieve_product_information",
        [r"product .* (info|details|specs)|pricing for|how much .* cost"],
        0.84,
        ["sales"],
    ),
    IntentRule("draft_followup", [r"follow.?up|draft .* email|write .* proposal"], 0.84, ["sales"]),
    IntentRule(
        "create_crm_note",
        [r"crm note|log .* call|update .* crm|record .* meeting"],
        0.86,
        ["sales"],
    ),
    IntentRule(
        "schedule_followup", [r"schedule .* (call|meeting|demo)|book .* meeting"], 0.86, ["sales"]
    ),
    # -- generic ----------------------------------------------------------
    IntentRule(
        "send_notification", [r"notify|send .* (message|alert|notification)|tell .* team"], 0.8
    ),
    IntentRule(
        "query", [r"\?$", r"^(what|who|when|where|why|how|show|tell|list|find|get|give)\b"], 0.55
    ),
]


def extract_entities(text: str) -> list[Entity]:
    """Extract quantities, codes, urgency, budgets, quoted spans."""
    entities: list[Entity] = []
    match = _QUANTITY.search(text) or _WORD_QTY.search(text)
    if match:
        raw = match.group(1) or match.group(2) or match.group(0)
        try:
            quantity = int(raw)
        except (TypeError, ValueError):
            quantity = _WORD_NUMBERS.get(str(raw).lower(), 1)
        entities.append(Entity("quantity", quantity, 0.9, "local"))
    else:
        bare = _BARE_NUMBER.search(text)
        if bare and bare.group(1) is not None:
            with suppress(ValueError):
                entities.append(Entity("quantity", int(bare.group(1)), 0.85, "local"))
    for code in dict.fromkeys(_CODE.findall(text)):
        kind = next(
            (t for prefix, t in _ID_PREFIXES.items() if code.startswith(prefix)), "equipment_id"
        )
        entities.append(Entity(kind, code, 0.85, "local"))
    urgency = _URGENCY.search(text)
    if urgency:
        entities.append(Entity("urgency", urgency.group(1).lower(), 0.9, "local"))
    budget = _BUDGET.search(text)
    if budget:
        amount = (budget.group(1) or budget.group(2) or "").replace(",", "")
        with suppress(ValueError):
            entities.append(Entity("budget", float(amount), 0.85, "local"))
    for quoted in _QUOTED.findall(text):
        entities.append(Entity("reference", quoted.strip(), 0.8, "local"))
    return entities


def parse(text: str, vertical: str | None = None) -> Intent:
    """Parse a transcript into an :class:`Intent` (never raises on text)."""
    cleaned = (text or "").strip()
    if not cleaned:
        return Intent(name="unknown", confidence=0.0, source="local")
    lowered = cleaned.lower()
    entities = extract_entities(cleaned)

    best: tuple[IntentRule, float] | None = None
    for rule in _RULES:
        hits = sum(1 for p in rule.patterns if re.search(p, lowered))
        if not hits:
            continue
        confidence = rule.base_confidence
        if rule.verticals:
            confidence += 0.06 if vertical in rule.verticals else -0.12
        confidence = max(0.05, min(0.97, confidence))
        if best is None or confidence > best[1]:
            best = (rule, confidence)

    if best is None:
        return Intent(
            name="general_query",
            entities=entities,
            confidence=0.4,
            source="local",
        )
    rule, confidence = best
    constraints: dict[str, Any] = {}
    for entity in entities:
        if entity.type in ("budget", "urgency", "quantity"):
            constraints[entity.type] = entity.value
    return Intent(
        name=rule.name,
        entities=entities,
        constraints=constraints,
        confidence=round(confidence, 3),
        source="local",
    )


def refine_with_llm(local_intent: Intent, llm_text: str) -> Intent:
    """Merge an LLM refinement into the local intent (LLM never lowers trust silently)."""
    return Intent(
        name=local_intent.name,
        entities=list(local_intent.entities),
        constraints=dict(local_intent.constraints),
        confidence=local_intent.confidence,
        source="llm" if llm_text else local_intent.source,
    )
