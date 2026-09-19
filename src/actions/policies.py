"""Action/tool risk policies.

Every action and tool maps to a :class:`RiskLevel`. High-risk and
external side effects require human approval before execution.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.core.contracts import RiskLevel

# Explicit per-name classification. Prefix fallbacks below cover the rest.
_RISK_BY_NAME: dict[str, RiskLevel] = {
    "show_information": RiskLevel.READ,
    "query_data": RiskLevel.READ,
    "answer_query": RiskLevel.READ,
    "query": RiskLevel.READ,
    "navigate_to": RiskLevel.LOW_RISK_WRITE,
    "navigate": RiskLevel.LOW_RISK_WRITE,
    "select": RiskLevel.LOW_RISK_WRITE,
    "confirm": RiskLevel.LOW_RISK_WRITE,
    "confirm_action": RiskLevel.LOW_RISK_WRITE,
    "cancel": RiskLevel.LOW_RISK_WRITE,
    "cancel_action": RiskLevel.LOW_RISK_WRITE,
    "order_part": RiskLevel.HIGH_RISK_WRITE,
    "place_order": RiskLevel.HIGH_RISK_WRITE,
    "purchase": RiskLevel.HIGH_RISK_WRITE,
    "modify_patient_record": RiskLevel.HIGH_RISK_WRITE,
    "send_notification": RiskLevel.EXTERNAL_SIDE_EFFECT,
    "send_message": RiskLevel.EXTERNAL_SIDE_EFFECT,
    "notify_supervisor": RiskLevel.EXTERNAL_SIDE_EFFECT,
    "notify_collaborator": RiskLevel.EXTERNAL_SIDE_EFFECT,
    "notify_sales_owner": RiskLevel.EXTERNAL_SIDE_EFFECT,
    "request_expert_help": RiskLevel.EXTERNAL_SIDE_EFFECT,
}

_READ_PREFIXES = (
    "get_",
    "find_",
    "lookup_",
    "retrieve_",
    "identify_",
    "check_",
    "inspect_",
    "summariz",
    "query_",
    "show_",
    "compare_",
    "search_",
)

_WRITE_PREFIXES = ("create_", "update_", "draft_", "schedule_", "log_", "order_")


def classify(name: str) -> RiskLevel:
    """Classify an action/tool name (unknown -> LOW_RISK_WRITE, safe default)."""
    if name in _RISK_BY_NAME:
        return _RISK_BY_NAME[name]
    lowered = name.lower()
    for prefix in _READ_PREFIXES:
        if lowered.startswith(prefix):
            return RiskLevel.READ
    for prefix in _WRITE_PREFIXES:
        if lowered.startswith(prefix):
            return RiskLevel.LOW_RISK_WRITE
    return RiskLevel.LOW_RISK_WRITE


def requires_approval(risk: RiskLevel) -> bool:
    return risk in (RiskLevel.HIGH_RISK_WRITE, RiskLevel.EXTERNAL_SIDE_EFFECT)


@dataclass
class ActionPolicy:
    """Per-action policy override."""

    name: str
    risk: RiskLevel = RiskLevel.LOW_RISK_WRITE
    requires_approval: bool = False
    allowed_verticals: list[str] = field(default_factory=list)
    required_permissions: list[str] = field(default_factory=list)

    def allows_vertical(self, vertical: str) -> bool:
        return not self.allowed_verticals or vertical in self.allowed_verticals


class PolicyEngine:
    """Registry of overrides on top of default classification."""

    def __init__(self) -> None:
        self._policies: dict[str, ActionPolicy] = {}

    def set_policy(self, policy: ActionPolicy) -> None:
        self._policies[policy.name] = policy

    def policy_for(self, name: str) -> ActionPolicy:
        override = self._policies.get(name)
        if override is not None:
            return override
        risk = classify(name)
        return ActionPolicy(name=name, risk=risk, requires_approval=requires_approval(risk))

    def check_vertical(self, name: str, vertical: str | None) -> bool:
        if not vertical:
            return True
        return self.policy_for(name).allows_vertical(vertical)
