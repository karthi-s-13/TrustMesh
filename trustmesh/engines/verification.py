"""Verification Planner: CRAG Tri-State Gating + Factored Chain-of-Verification (CoVe)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from demo_agents.mock_fintech_tools import execute_fintech_tool
from trustmesh.config import get_settings
from trustmesh.db.supabase_client import TrustMeshStore
from trustmesh.engines.evidence import EvidenceAnalyzer, EvidenceResult
from trustmesh.engines.uncertainty import ORDER_ID_RE
from trustmesh.relay.prompts import build_factored_cove_prompt
from trustmesh.relay.router import LLMRelayRouter


class CRAGState(str, Enum):
    """Corrective RAG tri-state adequacy classification."""

    CORRECT = "CORRECT"
    AMBIGUOUS = "AMBIGUOUS"
    INCORRECT = "INCORRECT"


@dataclass
class VerificationOutcome:
    """Result of running the bounded Verification Planner."""

    crag_state: CRAGState
    verified_text: str
    evidence_result: EvidenceResult
    actions_taken: List[str] = field(default_factory=list)
    steps_used: int = 0
    budget_exhausted: bool = False


def classify_crag_state(
    *,
    ambiguity: float,
    evidence_bidir: float,
    contradiction: float,
) -> CRAGState:
    """Classify evidence sufficiency into CORRECT, AMBIGUOUS, or INCORRECT."""
    if ambiguity >= 0.65:
        return CRAGState.AMBIGUOUS
    if contradiction >= 0.40 or evidence_bidir < 0.72:
        return CRAGState.INCORRECT
    return CRAGState.CORRECT


def build_clarification_message(user_query: str, reasons: List[str]) -> str:
    """Create a helpful, specific clarifying prompt when ambiguity is detected."""
    q_low = (user_query or "").lower()
    if "order" in q_low:
        return (
            "I want to make sure I act on the right order. Could you please confirm the exact "
            "order ID (for example, `#1042` or `#1089`) before I proceed?"
        )
    detail = reasons[0] if reasons else "Some required details are missing."
    return f"Before I proceed, could you clarify one detail? ({detail})"


class VerificationPlanner:
    """Executes CRAG read-only lookups + Factored CoVe within max_verify_steps <= 2."""

    def __init__(
        self,
        store: TrustMeshStore,
        relay: Optional[LLMRelayRouter] = None,
    ) -> None:
        self._store = store
        self._relay = relay
        self._evidence_analyzer = EvidenceAnalyzer(relay=relay)

    async def verify_and_refine(
        self,
        *,
        session_id: str,
        user_query: str,
        draft_text: str,
        initial_evidence_result: EvidenceResult,
        ambiguity: float,
        ambiguity_reasons: List[str],
        passthrough_key: Optional[str] = None,
    ) -> VerificationOutcome:
        """Run bounded CRAG + Factored CoVe when evidence is missing or contradicted."""
        settings = get_settings()
        sess = self._store.get_session(session_id)
        actions: List[str] = []

        crag_state = classify_crag_state(
            ambiguity=ambiguity,
            evidence_bidir=initial_evidence_result.evidence_bidir,
            contradiction=initial_evidence_result.contradiction,
        )

        if crag_state == CRAGState.AMBIGUOUS:
            return VerificationOutcome(
                crag_state=CRAGState.AMBIGUOUS,
                verified_text=build_clarification_message(user_query, ambiguity_reasons),
                evidence_result=initial_evidence_result,
                actions_taken=["CRAG=AMBIGUOUS -> requested user clarification instead of guessing."],
                steps_used=0,
            )

        if crag_state == CRAGState.CORRECT:
            return VerificationOutcome(
                crag_state=CRAGState.CORRECT,
                verified_text=draft_text,
                evidence_result=initial_evidence_result,
                actions_taken=[],
                steps_used=0,
            )

        # Enforce hard retry budget across session
        if sess["verify_steps"] >= settings.max_verify_steps:
            actions.append(
                f"Loop guard hit (max_verify_steps={settings.max_verify_steps}); escalating unresolved uncertainty."
            )
            return VerificationOutcome(
                crag_state=CRAGState.INCORRECT,
                verified_text=draft_text,
                evidence_result=initial_evidence_result,
                actions_taken=actions,
                steps_used=0,
                budget_exhausted=True,
            )

        # Step 1: Dispatch targeted low-risk read-only tools (if missing or helpful)
        steps_used = 0
        steps_used += 1
        sess["verify_steps"] += 1
        dispatched = self._dispatch_read_only_lookups(session_id, user_query, sess["evidence"])
        if dispatched:
            actions.append(
                f"CRAG=INCORRECT -> ran {', '.join(dispatched)} (verify step {sess['verify_steps']}/{settings.max_verify_steps})."
            )
        else:
            actions.append(
                f"CRAG=INCORRECT -> verified against existing session evidence (verify step {sess['verify_steps']}/{settings.max_verify_steps})."
            )

        # Step 2: Factored Chain-of-Verification (clean context without prior draft)
        refined_text = draft_text
        if sess["verify_steps"] < settings.max_verify_steps and self._relay is not None and sess["evidence"]:
            steps_used += 1
            sess["verify_steps"] += 1
            refined_text = await self._run_factored_cove(
                user_query=user_query,
                evidence_items=sess["evidence"],
                fallback_text=draft_text,
                passthrough_key=passthrough_key,
            )
            actions.append(
                f"Factored CoVe generated evidence-grounded response (verify step {sess['verify_steps']}/{settings.max_verify_steps})."
            )

        # Re-score refined answer against updated Evidence Store
        new_ev_res = await self._evidence_analyzer.analyze(
            draft_text=refined_text,
            evidence_items=sess["evidence"],
            passthrough_key=passthrough_key,
        )
        return VerificationOutcome(
            crag_state=CRAGState.INCORRECT,
            verified_text=refined_text,
            evidence_result=new_ev_res,
            actions_taken=actions,
            steps_used=steps_used,
            budget_exhausted=(sess["verify_steps"] >= settings.max_verify_steps),
        )

    def _dispatch_read_only_lookups(
        self,
        session_id: str,
        user_query: str,
        evidence_items: List[Dict[str, Any]],
    ) -> List[str]:
        """Run safe read-only FinTech lookups relevant to the query and record evidence."""
        dispatched: List[str] = []
        existing_tools = {(e.get("tool"), str((e.get("arguments") or {}).get("order_id", ""))) for e in evidence_items}

        order_match = ORDER_ID_RE.search(user_query or "")
        if order_match:
            oid = order_match.group(1)
            if ("get_order", oid) not in existing_tools:
                res = execute_fintech_tool("get_order", {"order_id": oid})
                self._store.add_evidence(session_id, "get_order", {"order_id": oid}, res)
                dispatched.append(f"get_order({oid})")
            q_low = user_query.lower()
            if any(w in q_low for w in ("refund", "eligible", "return")) and (
                ("check_refund_eligibility", oid) not in existing_tools
            ):
                res = execute_fintech_tool("check_refund_eligibility", {"order_id": oid})
                self._store.add_evidence(session_id, "check_refund_eligibility", {"order_id": oid}, res)
                dispatched.append(f"check_refund_eligibility({oid})")

        # Search policy KB for policy / VIP / drone / shipping / refund questions
        q_low = (user_query or "").lower()
        if any(w in q_low for w in ("policy", "vip", "drone", "shipping", "return", "refund", "window", "platinum")) or not order_match:
            res = execute_fintech_tool("search_policy", {"query": user_query})
            self._store.add_evidence(session_id, "search_policy", {"query": user_query}, res)
            dispatched.append("search_policy")

        return dispatched

    async def _run_factored_cove(
        self,
        *,
        user_query: str,
        evidence_items: List[Dict[str, Any]],
        fallback_text: str,
        passthrough_key: Optional[str] = None,
    ) -> str:
        """Answer user query strictly from verified evidence without showing prior draft."""
        if self._relay is None:
            return fallback_text
        try:
            msgs = build_factored_cove_prompt(user_query, evidence_items)
            comp, _ = await self._relay.chat_completion(
                {"messages": msgs, "temperature": 0.1, "max_tokens": 1024},
                role="primary",
                passthrough_key=passthrough_key,
            )
            content = str((comp.get("choices") or [{}])[0].get("message", {}).get("content", "")).strip()
            if content:
                return content
        except Exception:
            pass
        return fallback_text
