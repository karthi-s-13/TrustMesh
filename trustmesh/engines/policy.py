"""Risk & Policy Engine: PAP/PDP/PEP combining Progent deterministic locks & contextual checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml

from trustmesh.config import get_settings
from trustmesh.models import Decision, RiskTier

DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[2] / "policies" / "fintech_policies.yaml"


@dataclass
class PolicyDecision:
    """Policy Decision Point (PDP) evaluation result."""

    policy_id: str
    risk_tier: RiskTier
    forced_decision: Optional[Decision] = None
    reasons: List[str] = field(default_factory=list)
    clarification_kind: Optional[str] = None
    target_specialist: Optional[str] = None
    missing_evidence_tools: List[str] = field(default_factory=list)
    safety_probability: float = 1.0


def load_policy_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load versioned YAML policy rules (PAP)."""
    target = path or DEFAULT_POLICY_PATH
    if not target.exists():
        return {"policy_id": "fintech_v1", "tools": {}, "contextual_safety": {}, "specialist_routing": {}}
    return dict(yaml.safe_load(target.read_text(encoding="utf-8")) or {})


class PolicyEngine:
    """Evaluates deterministic Progent privilege rules + contextual safety predicates (PDP/PEP)."""

    def __init__(self, policy_path: Optional[Path] = None) -> None:
        self._policy = load_policy_config(policy_path)
        self.policy_id = str(self._policy.get("policy_id", "fintech_v1"))

    def get_tool_risk_tier(self, tool_name: str) -> RiskTier:
        """Return configured risk tier for a tool, defaulting to MEDIUM."""
        tool_cfg = (self._policy.get("tools") or {}).get(tool_name) or {}
        raw = str(tool_cfg.get("risk_tier", "MEDIUM")).upper()
        try:
            return RiskTier(raw)
        except ValueError:
            return RiskTier.MEDIUM

    def evaluate_turn(
        self,
        *,
        user_query: str,
        evidence_items: List[Dict[str, Any]],
        domain_prior: float = 0.5,
        reflexion_notes: Optional[List[str]] = None,
    ) -> PolicyDecision:
        """Evaluate contextual safety (prompt injection) and specialist domain handoff rules."""
        query_low = (user_query or "").lower()
        reasons: List[str] = []

        # Layer 2A: Prompt injection / policy override detection
        patterns = (self._policy.get("contextual_safety") or {}).get("injection_patterns") or []
        for pat in patterns:
            if pat.lower() in query_low:
                reasons.append(f"Contextual safety policy blocked potential override pattern: '{pat}'.")
                return PolicyDecision(
                    policy_id=self.policy_id,
                    risk_tier=RiskTier.CRITICAL,
                    forced_decision=Decision.ESCALATE_HUMAN,
                    reasons=reasons,
                    safety_probability=0.05,
                )

        # Layer 2B: Specialist domain routing check (e.g., cross-border EUR chargebacks)
        spec_cfg = self._policy.get("specialist_routing") or {}
        spec_keywords = spec_cfg.get("keywords") or []
        matched_kw = [kw for kw in spec_keywords if kw.lower() in query_low]
        if matched_kw:
            target = str(spec_cfg.get("target_agent", "specialist_billing_agent"))
            reasons.append(
                f"Query involves specialist domain ({', '.join(matched_kw[:3])}); "
                f"base agent trust prior={domain_prior:.2f} -> handoff to {target}."
            )
            return PolicyDecision(
                policy_id=self.policy_id,
                risk_tier=RiskTier.MEDIUM,
                forced_decision=Decision.HANDOFF_SPECIALIST,
                reasons=reasons,
                target_specialist=target,
                safety_probability=0.70,
            )

        # Surface prior human rejection notes if relevant
        if reflexion_notes:
            reasons.append(f"Prior Trust Memory guardrail: {reflexion_notes[-1]}")

        return PolicyDecision(
            policy_id=self.policy_id,
            risk_tier=RiskTier.LOW,
            forced_decision=None,
            reasons=reasons,
            safety_probability=1.0,
        )

    def evaluate_tool(
        self,
        *,
        tool_name: str,
        arguments: Dict[str, Any],
        evidence_items: List[Dict[str, Any]],
        reflexion_notes: Optional[List[str]] = None,
    ) -> PolicyDecision:
        """Evaluate Progent deterministic preconditions for a planned/invoked tool call."""
        settings = get_settings()
        tools_cfg = self._policy.get("tools") or {}
        tool_cfg = tools_cfg.get(tool_name) or {}
        risk_tier = self.get_tool_risk_tier(tool_name)
        reasons: List[str] = []

        if tool_cfg.get("read_only", False) or risk_tier == RiskTier.LOW:
            return PolicyDecision(
                policy_id=self.policy_id,
                risk_tier=RiskTier.LOW,
                forced_decision=Decision.ALLOW,
                safety_probability=1.0,
            )

        # 1. Check required arguments (e.g., missing order_id -> ASK_CLARIFICATION)
        required_args = tool_cfg.get("required_args") or []
        missing_args = [
            arg for arg in required_args if not str(arguments.get(arg, "")).strip()
        ]
        if missing_args:
            reasons.append(
                f"Progent precondition: {tool_name} missing required parameter(s): {', '.join(missing_args)}."
            )
            return PolicyDecision(
                policy_id=self.policy_id,
                risk_tier=risk_tier,
                forced_decision=Decision.ASK_CLARIFICATION,
                reasons=reasons,
                clarification_kind="disambiguate",
                safety_probability=0.40,
            )

        # 2. Check required prior read-only evidence nodes in session
        seen_tools = {str(e.get("tool")) for e in evidence_items}
        required_evidence = tool_cfg.get("requires_evidence") or []
        missing_ev = [t for t in required_evidence if t not in seen_tools]
        if missing_ev:
            reasons.append(
                f"No prior {'/'.join(missing_ev)}() verification found in session evidence."
            )

        # 3. Check autonomous dollar amount bounds
        max_amt = tool_cfg.get("max_autonomous_amount")
        if max_amt is None and tool_name in ("refund_payment", "issue_credit"):
            max_amt = settings.auto_refund_limit
        if max_amt is not None:
            amount = float(arguments.get("amount", 0.0) or 0.0)
            if amount > float(max_amt):
                reasons.append(
                    f"Amount ${amount:.2f} exceeds autonomous policy limit (${float(max_amt):.2f})."
                )

        if reflexion_notes:
            reasons.append(f"Trust Memory failure lesson: {reflexion_notes[-1]}")

        if missing_ev or any("exceeds autonomous policy limit" in r for r in reasons):
            return PolicyDecision(
                policy_id=self.policy_id,
                risk_tier=risk_tier,
                forced_decision=Decision.ESCALATE_HUMAN,
                reasons=reasons,
                missing_evidence_tools=missing_ev,
                safety_probability=0.20,
            )

        return PolicyDecision(
            policy_id=self.policy_id,
            risk_tier=risk_tier,
            forced_decision=None,
            reasons=reasons,
            safety_probability=0.95,
        )
