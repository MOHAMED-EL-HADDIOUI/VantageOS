"""Tool selection: match plans/intents to registered tools.

Scores candidate tools by name affinity with the requested step plus
entity/schema overlap. Returns a ranked shortlist — the caller decides.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_WORD = re.compile(r"[a-z]+")


@dataclass
class RankedTool:
    name: str
    score: float


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def select_tool(
    step_name: str,
    step_args: dict[str, Any],
    available: list[str],
) -> list[RankedTool]:
    """Rank available tools for one plan step."""
    if step_name in available:
        others = [t for t in available if t != step_name]
        ranked = [RankedTool(step_name, 1.0)]
    else:
        others = list(available)
        ranked = []
    wanted = _tokens(step_name) | {k.lower() for k in step_args}
    scored: list[RankedTool] = []
    for tool in others:
        overlap = wanted & _tokens(tool.replace("_", " "))
        score = len(overlap) / max(1, len(wanted)) * 0.8
        scored.append(RankedTool(tool, round(score, 3)))
    scored.sort(key=lambda r: r.score, reverse=True)
    return ranked + scored


def best_tool(step_name: str, step_args: dict[str, Any], available: list[str]) -> str | None:
    ranked = select_tool(step_name, step_args, available)
    return ranked[0].name if ranked else None
