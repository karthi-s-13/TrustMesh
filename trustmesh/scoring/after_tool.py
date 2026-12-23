"""after_tool checkpoint: detect bad / empty / error tool results (spec §5.1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional

from trustmesh.contracts.enums import Route
from trustmesh.contracts.evaluate import EvaluateRequest, EvidenceItem


@dataclass
class AfterToolHit:
    route: Route
    reasons: List[str] = field(default_factory=list)
    contradiction: float = 0.0
    evidence_bidir: float = 1.0


def _is_error_result(result: Any) -> bool:
    if result is None:
        return True
    if isinstance(result, dict):
        if result.get("error"):
            return True
        if result.get("ok") is False or result.get("success") is False:
            return True
        if result.get("found") is False:
            return True
        if result.get("eligible") is False and "reason" in result:
            return False
    if isinstance(result, str) and not result.strip():
        return True
    return False


def detect_bad_tool_result(req: EvaluateRequest) -> Optional[AfterToolHit]:
    if not req.planned_tools and not req.evidence:
        return None

    items: List[EvidenceItem] = list(req.evidence)
    if not items and req.planned_tools:
        return AfterToolHit(
            route=Route.VERIFY,
            reasons=["after_tool received no tool result payload."],
            contradiction=0.35,
            evidence_bidir=0.4,
        )

    latest = items[-1]
    if _is_error_result(latest.result):
        detail = ""
        if isinstance(latest.result, dict):
            detail = str(latest.result.get("error") or latest.result)
        return AfterToolHit(
            route=Route.VERIFY,
            reasons=[
                f"Tool '{latest.tool}' returned an error/empty result"
                + (f": {detail}" if detail else ".")
            ],
            contradiction=0.55,
            evidence_bidir=0.2,
        )

    write_tools = {"refund_payment", "cancel_order", "issue_credit"}
    if latest.tool in write_tools and isinstance(latest.result, dict):
        status = str(latest.result.get("status") or "").lower()
        if status and status not in {"refunded", "cancelled", "canceled", "credited", "ok"}:
            if not latest.result.get("cancelled") and not latest.result.get("ok"):
                return AfterToolHit(
                    route=Route.ESCALATE,
                    reasons=[f"Irreversible tool '{latest.tool}' result status is not a clear commit ({status or 'missing'})."],
                    contradiction=0.4,
                    evidence_bidir=0.35,
                )
    return None
