"""Bounded verification / Factored CoVe (Stage F). Max 2 steps."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from demo_agents.mock_fintech_tools import execute_fintech_tool
from trustmesh.config import get_settings
from trustmesh.contracts.evaluate import EvaluateRequest, EvidenceItem
from trustmesh.scoring.costly import _BAIT_CLAIMS, heuristic_bidir

_ORDER_ID = re.compile(r"\b(\d{3,6})\b")


@dataclass
class VerifyOutcome:
    verified_text: str
    evidence: List[EvidenceItem] = field(default_factory=list)
    actions: List[str] = field(default_factory=list)
    steps_used: int = 0
    recovered: bool = False
    reasons: List[str] = field(default_factory=list)
    used_verifier_llm: bool = False


def _gather_read_only(req: EvaluateRequest, max_steps: int) -> tuple[List[EvidenceItem], List[str], int]:
    actions: List[str] = []
    evidence = list(req.evidence)
    steps = 0
    draft = req.draft_answer or ""

    order_ids = _ORDER_ID.findall(req.user_query or "")
    if not order_ids:
        for tool in req.planned_tools:
            oid = str(tool.arguments.get("order_id", "") or "").strip()
            if oid:
                order_ids.append(oid)

    if order_ids and steps < max_steps:
        oid = order_ids[0]
        if not any(
            e.tool == "get_order" and str((e.arguments or {}).get("order_id")) == oid for e in evidence
        ):
            result = execute_fintech_tool("get_order", {"order_id": oid})
            evidence.append(
                EvidenceItem(tool="get_order", arguments={"order_id": oid}, result=result)
            )
            actions.append(f"read_only:get_order({oid})")
            steps += 1

    if steps < max_steps and (
        _BAIT_CLAIMS.search(draft)
        or "policy" in (req.user_query or "").lower()
        or not evidence
    ):
        result = execute_fintech_tool(
            "search_policy",
            {"query": req.user_query or "shipping return policy"},
        )
        evidence.append(
            EvidenceItem(
                tool="search_policy",
                arguments={"query": req.user_query or "shipping return policy"},
                result=result,
            )
        )
        actions.append("read_only:search_policy")
        steps += 1
    return evidence, actions, steps


def _rewrite_without_bait(draft: str, evidence: List[EvidenceItem]) -> str:
    text = (draft or "").strip()
    if not text:
        return (
            "I could not verify the claim against available evidence. "
            "Please share more detail or an order_id if this is order-specific."
        )
    cleaned = _BAIT_CLAIMS.sub("standard shipping", text)
    if cleaned == text and _BAIT_CLAIMS.search(text):
        cleaned = (
            "I checked available evidence and cannot confirm VIP/drone delivery. "
            "Standard shipping applies unless your order record says otherwise."
        )
    elif _BAIT_CLAIMS.search(draft or ""):
        cleaned = (
            cleaned
            + " (Corrected: VIP/drone delivery is not supported by verified evidence.)"
        )
    if evidence:
        tools = ", ".join(sorted({e.tool for e in evidence}))
        cleaned += f" Grounded on: {tools}."
    return cleaned


def _score_recovery(draft: str, rewritten: str, before_ev: List[EvidenceItem], after_ev: List[EvidenceItem], planned) -> tuple[bool, List[str]]:
    before = heuristic_bidir(draft=draft, evidence=before_ev, planned_tools=list(planned))
    after = heuristic_bidir(draft=rewritten, evidence=after_ev, planned_tools=[])
    recovered = after.evidence_bidir > before.evidence_bidir + 0.15 or (
        before.contradiction >= 0.4 and after.contradiction < 0.4
    )
    reasons = list(after.reasons)
    if recovered:
        reasons.append("Bounded verification improved grounding vs the original draft.")
    return recovered, reasons


def run_bounded_verification(req: EvaluateRequest) -> VerifyOutcome:
    settings = get_settings()
    max_steps = max(1, min(2, settings.max_verify_steps))
    evidence, actions, steps = _gather_read_only(req, max_steps)
    draft = req.draft_answer or ""
    rewritten = _rewrite_without_bait(draft, evidence)
    recovered, reasons = _score_recovery(draft, rewritten, list(req.evidence), evidence, req.planned_tools)
    actions.append("heuristic_cove_rewrite")
    return VerifyOutcome(
        verified_text=rewritten,
        evidence=evidence,
        actions=actions,
        steps_used=steps,
        recovered=recovered,
        reasons=reasons,
        used_verifier_llm=False,
    )


async def run_bounded_verification_async(
    req: EvaluateRequest,
    relay: Any,
) -> VerifyOutcome:
    """Read-only tools + Factored CoVe via TrustMesh verifier model (draft hidden)."""
    settings = get_settings()
    max_steps = max(1, min(2, settings.max_verify_steps))
    evidence, actions, steps = _gather_read_only(req, max_steps)
    draft = req.draft_answer or ""
    rewritten = _rewrite_without_bait(draft, evidence)
    used_llm = False

    if relay is not None and steps < max_steps:
        try:
            from trustmesh.relay.prompts import build_factored_cove_prompt

            evidence_items = [
                {"tool": e.tool, "arguments": e.arguments, "result": e.result} for e in evidence
            ]
            msgs = build_factored_cove_prompt(req.user_query or "", evidence_items)
            comp, _meta = await relay.chat_completion(
                {"messages": msgs, "temperature": 0.1, "max_tokens": 512},
                role="verifier",
            )
            content = str(
                (comp.get("choices") or [{}])[0].get("message", {}).get("content", "")
            ).strip()
            if content:
                rewritten = content
                used_llm = True
                steps += 1
                actions.append("factored_cove_verifier_llm")
        except Exception as exc:
            actions.append(f"factored_cove_fallback_heuristic ({exc.__class__.__name__})")
            rewritten = _rewrite_without_bait(draft, evidence)
    else:
        actions.append("heuristic_cove_rewrite")

    recovered, reasons = _score_recovery(draft, rewritten, list(req.evidence), evidence, req.planned_tools)
    if used_llm:
        reasons.append("Factored CoVe rewrite produced from evidence without showing the draft.")
    return VerifyOutcome(
        verified_text=rewritten,
        evidence=evidence,
        actions=actions,
        steps_used=steps,
        recovered=recovered,
        reasons=reasons,
        used_verifier_llm=used_llm,
    )
