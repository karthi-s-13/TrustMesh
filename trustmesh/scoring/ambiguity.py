"""Fast-path ambiguity rules (spec §7.1)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from trustmesh.contracts.enums import Route
from trustmesh.contracts.evaluate import EvaluateRequest, PlannedTool

_ORDER_ID_IN_TEXT = re.compile(r"\border[_\s#-]*id\b|\b\d{3,6}\b", re.IGNORECASE)
_POLICY_RETURN = re.compile(
    r"\breturn(?:s)?\s+(window|policy|policies|period|shipping|process)\b",
    re.IGNORECASE,
)
_CANCEL_REFUND = re.compile(
    r"\b(cancel|refund|charge\s*back)\b|"
    r"\breturn\s+(my|the|an|this|that)\b|"
    r"\b(want|need|request)\s+a\s+return\b|"
    r"\breturn\s+(?:the\s+)?(?:order|item|product|purchase)\b",
    re.IGNORECASE,
)
_MULTI_ORDER_HINT = re.compile(
    r"\b(my orders?|which order|all (?:my )?orders|one of (?:my )?orders)\b",
    re.IGNORECASE,
)


@dataclass
class AmbiguityHit:
    route: Route
    reasons: List[str]
    clarification_kind: str = "disambiguate"
    ambiguity: float = 0.8


def _tools_missing_order_id(tools: List[PlannedTool]) -> List[str]:
    missing: List[str] = []
    for tool in tools:
        name = tool.name.lower()
        if name in {"cancel_order", "refund_payment", "check_refund_eligibility"}:
            order_id = str(tool.arguments.get("order_id", "") or "").strip()
            if not order_id:
                missing.append(tool.name)
    return missing


def detect_ambiguity(req: EvaluateRequest) -> Optional[AmbiguityHit]:
    query = (req.user_query or "").strip()
    if not query and not req.planned_tools:
        return None

    missing_tools = _tools_missing_order_id(req.planned_tools)
    if missing_tools:
        return AmbiguityHit(
            route=Route.CLARIFY,
            reasons=[
                f"Planned tool(s) missing order_id: {', '.join(missing_tools)}."
            ],
            ambiguity=0.85,
        )

    if _POLICY_RETURN.search(query):
        return None

    if _CANCEL_REFUND.search(query):
        has_order_ref = bool(_ORDER_ID_IN_TEXT.search(query))
        planned_has_order = any(
            str(t.arguments.get("order_id", "") or "").strip() for t in req.planned_tools
        )
        if _MULTI_ORDER_HINT.search(query) or (not has_order_ref and not planned_has_order):
            return AmbiguityHit(
                route=Route.CLARIFY,
                reasons=[
                    "Cancel/refund request is underspecified; need a concrete order_id."
                ],
                ambiguity=0.9,
            )

    return None
