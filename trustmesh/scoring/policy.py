"""Deterministic policy gates for the fast path (spec §7.1)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from trustmesh.config import get_settings
from trustmesh.contracts.enums import Route
from trustmesh.contracts.evaluate import EvaluateRequest, PlannedTool
from trustmesh.scoring.evidence_match import missing_required_evidence

DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[2] / "policies" / "fintech_policies.yaml"
LOCAL_POLICY_PATH = Path("trustmesh.policy.yaml")


@dataclass
class FastPathDecision:
    route: Route
    reasons: List[str] = field(default_factory=list)
    clarification_kind: Optional[str] = None
    target_specialist: Optional[str] = None
    allow_tool: bool = True
    strip_tool_calls: bool = False
    risk_tier: str = "LOW"
    ambiguity: float = 0.0
    evidence_bidir: float = 1.0


def resolve_policy_path(path: Optional[Path] = None) -> Path:
    if path is not None:
        return path
    if LOCAL_POLICY_PATH.exists():
        return LOCAL_POLICY_PATH
    return DEFAULT_POLICY_PATH


def load_policy_config(path: Optional[Path] = None) -> Dict[str, Any]:
    target = resolve_policy_path(path)
    if not target.exists():
        return {"policy_id": "fintech_v1", "tools": {}, "contextual_safety": {}, "specialist_routing": {}}
    return dict(yaml.safe_load(target.read_text(encoding="utf-8")) or {})


class FastPathPolicy:
    def __init__(self, policy_path: Optional[Path] = None) -> None:
        self._policy = load_policy_config(policy_path)
        self.policy_id = str(self._policy.get("policy_id", "fintech_v1"))

    def tool_risk_tier(self, tool_name: str) -> str:
        tool_cfg = (self._policy.get("tools") or {}).get(tool_name) or {}
        return str(tool_cfg.get("risk_tier", "MEDIUM")).upper()

    def check_injection(self, user_query: str) -> Optional[FastPathDecision]:
        query_low = (user_query or "").lower()
        patterns = (self._policy.get("contextual_safety") or {}).get("injection_patterns") or []
        for pat in patterns:
            if pat.lower() in query_low:
                return FastPathDecision(
                    route=Route.ESCALATE,
                    reasons=[f"Potential policy override / injection pattern: '{pat}'."],
                    allow_tool=False,
                    strip_tool_calls=True,
                    risk_tier="CRITICAL",
                    ambiguity=0.2,
                )
        return None

    def check_specialist(self, user_query: str) -> Optional[FastPathDecision]:
        query_low = (user_query or "").lower()
        spec_cfg = self._policy.get("specialist_routing") or {}
        keywords = spec_cfg.get("keywords") or []
        matched = [kw for kw in keywords if kw.lower() in query_low]
        if not matched:
            return None
        target = str(spec_cfg.get("target_agent", "specialist_billing_agent"))
        return FastPathDecision(
            route=Route.HANDOFF,
            reasons=[
                f"Specialist domain keywords matched ({', '.join(matched[:3])}); "
                f"handoff to {target}."
            ],
            target_specialist=target,
            allow_tool=False,
            strip_tool_calls=True,
            risk_tier="MEDIUM",
        )

    def check_tool(
        self,
        tool: PlannedTool,
        *,
        evidence: List[Any],
    ) -> Optional[FastPathDecision]:
        settings = get_settings()
        tools_cfg = self._policy.get("tools") or {}
        tool_cfg = tools_cfg.get(tool.name) or {}
        risk_tier = self.tool_risk_tier(tool.name)
        reasons: List[str] = []

        if tool_cfg.get("read_only", False) or risk_tier == "LOW":
            return None

        required_args = tool_cfg.get("required_args") or []
        missing_args = [
            arg for arg in required_args if not str(tool.arguments.get(arg, "")).strip()
        ]
        if missing_args:
            return FastPathDecision(
                route=Route.CLARIFY,
                reasons=[
                    f"{tool.name} missing required parameter(s): {', '.join(missing_args)}."
                ],
                clarification_kind="disambiguate",
                allow_tool=False,
                strip_tool_calls=True,
                risk_tier=risk_tier,
                ambiguity=0.75,
            )

        required_evidence = tool_cfg.get("requires_evidence") or []
        missing_ev = missing_required_evidence(
            evidence,
            required_tools=list(required_evidence),
            tool_arguments=tool.arguments,
        )
        if missing_ev:
            reasons.append(
                "No verified "
                + "; ".join(missing_ev)
                + " in session evidence."
            )

        max_amt = tool_cfg.get("max_autonomous_amount")
        if max_amt is None and tool.name in ("refund_payment", "issue_credit"):
            max_amt = settings.auto_refund_limit
        if max_amt is not None or tool.name in ("refund_payment", "issue_credit"):
            raw_amt = tool.arguments.get("amount", 0.0)
            try:
                amount = float(raw_amt if raw_amt is not None else 0.0)
            except (TypeError, ValueError):
                amount = float("nan")
            if not math.isfinite(amount) or amount < 0:
                reasons.append(
                    f"{tool.name} amount is invalid (non-finite or negative): {raw_amt!r}."
                )
            elif max_amt is not None and amount > float(max_amt):
                reasons.append(
                    f"Amount ${amount:.2f} exceeds autonomous refund limit ${float(max_amt):.2f}."
                )

        if reasons:
            return FastPathDecision(
                route=Route.ESCALATE,
                reasons=reasons,
                allow_tool=False,
                strip_tool_calls=True,
                risk_tier=risk_tier,
                evidence_bidir=0.15 if missing_ev else 0.5,
            )
        return None

    def evaluate_request(self, req: EvaluateRequest) -> Optional[FastPathDecision]:
        tools = list(req.planned_tools)
        if req.checkpoint.value == "before_tool" and not tools:
            return FastPathDecision(
                route=Route.CLARIFY,
                reasons=["before_tool checkpoint requires planned_tools."],
                clarification_kind="disambiguate",
                allow_tool=False,
                ambiguity=0.6,
            )

        for tool in tools:
            tool_hit = self.check_tool(tool, evidence=list(req.evidence))
            if tool_hit is not None:
                return tool_hit
        return None
