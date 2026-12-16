"""Plug 2: Tool / MCP Firewall (/tools/{tool_name}) enforced by Progent + Trust Memory."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from demo_agents.mock_fintech_tools import execute_fintech_tool
from trustmesh.db.supabase_client import TrustMeshStore, get_store
from trustmesh.engines.audit import AuditEngine
from trustmesh.engines.confidence import ConfidenceEngine
from trustmesh.engines.policy import PolicyEngine
from trustmesh.engines.trust_memory import TrustMemoryEngine
from trustmesh.engines.uncertainty import detect_input_ambiguity
from trustmesh.models import (
    Decision,
    RiskTier,
    SignalVector,
    ToolGateRequest,
    ToolGateResponse,
)

router = APIRouter(tags=["Plug 2 - Tool Firewall"])


@router.post("/tools/{tool_name}", response_model=ToolGateResponse)
async def tool_firewall(
    tool_name: str,
    req: ToolGateRequest,
    store: TrustMeshStore = Depends(get_store),
) -> ToolGateResponse:
    """Intercept tool arguments before execution and enforce Progent + Confidence x Risk."""
    session_id = store.resolve_session_for_tool(
        explicit_session=req.session_id,
        tool_call_id=req.tool_call_id,
    )
    sess = store.get_session(session_id)

    policy_engine = PolicyEngine()
    trust_mem = TrustMemoryEngine(store)
    confidence_engine = ConfidenceEngine()
    audit = AuditEngine(store)

    snap = trust_mem.get_snapshot(req.agent_id, tool_name)
    risk_tier = policy_engine.get_tool_risk_tier(tool_name)

    # 1. LOW risk read-only tools execute and populate Evidence Store
    if risk_tier == RiskTier.LOW:
        result = execute_fintech_tool(tool_name, req.arguments)
        store.add_evidence(session_id, tool_name, req.arguments, result)
        signals = SignalVector(evidence_bidir=1.0, consistency=1.0, trust_prior=snap.mean)
        conf_breakdown, _, _ = confidence_engine.score(signals=signals, risk_tier=risk_tier)
        card = audit.record_decision(
            session_id=session_id,
            agent_id=req.agent_id,
            decision=Decision.ALLOW,
            risk_tier=risk_tier,
            confidence=conf_breakdown,
            signals=signals,
            why_unsure=[],
            verification_actions=[f"Executed read-only verification tool {tool_name}."],
            policy_id=policy_engine.policy_id,
            raw_payload={"tool_name": tool_name, "arguments": req.arguments, "result": result},
        )
        return ToolGateResponse(
            decision=Decision.ALLOW,
            risk_tier=risk_tier,
            confidence=conf_breakdown.calibrated,
            why_unsure=[],
            result=result,
            trust_card=card,
        )

    # 2. Evaluate Progent deterministic rules + Trust Memory Reflexion lessons
    policy_eval = policy_engine.evaluate_tool(
        tool_name=tool_name,
        arguments=req.arguments,
        evidence_items=sess["evidence"],
        reflexion_notes=snap.reflexion_notes,
    )
    planned_tc = [{"function": {"name": tool_name, "arguments": req.arguments}}]
    ambiguity, amb_reasons = detect_input_ambiguity("", planned_tool_calls=planned_tc)

    has_order_evidence = any(e.get("tool") == "get_order" for e in sess["evidence"])
    signals = SignalVector(
        consistency=1.0,
        evidence_bidir=1.0 if has_order_evidence else 0.15,
        ambiguity=ambiguity,
        trust_prior=snap.mean,
    )
    conf_breakdown, _, why_unsure = confidence_engine.score(
        signals=signals,
        risk_tier=risk_tier,
        uncertainty_reasons=amb_reasons,
        policy_reasons=policy_eval.reasons,
    )
    if snap.is_cold_start and policy_eval.forced_decision is not None:
        why_unsure.append(
            f"Cold-start Beta variance ({snap.variance:.3f}) on '{tool_name}' enforces strict verification."
        )

    if policy_eval.forced_decision == Decision.ASK_CLARIFICATION:
        card = audit.record_decision(
            session_id=session_id,
            agent_id=req.agent_id,
            decision=Decision.ASK_CLARIFICATION,
            risk_tier=risk_tier,
            confidence=conf_breakdown,
            signals=signals,
            why_unsure=why_unsure,
            verification_actions=[],
            clarification_kind=policy_eval.clarification_kind or "disambiguate",
            policy_id=policy_eval.policy_id,
            raw_payload={"tool_name": tool_name, "arguments": req.arguments},
        )
        return ToolGateResponse(
            decision=Decision.ASK_CLARIFICATION,
            risk_tier=risk_tier,
            confidence=conf_breakdown.calibrated,
            why_unsure=why_unsure,
            result={
                "error": "TRUSTMESH_CLARIFICATION_REQUIRED",
                "reasons": why_unsure,
                "instruction": f"Ask the user to supply missing parameter(s) before calling {tool_name}.",
            },
            trust_card=card,
        )

    if policy_eval.forced_decision == Decision.ESCALATE_HUMAN:
        ticket = store.create_ticket(
            session_id=session_id,
            agent_id=req.agent_id,
            tool_name=tool_name,
            arguments=req.arguments,
            confidence=conf_breakdown.calibrated,
            why_unsure=why_unsure,
        )
        card = audit.record_decision(
            session_id=session_id,
            agent_id=req.agent_id,
            decision=Decision.ESCALATE_HUMAN,
            risk_tier=risk_tier,
            confidence=conf_breakdown,
            signals=signals,
            why_unsure=why_unsure,
            verification_actions=[],
            ticket_id=ticket["id"],
            policy_id=policy_eval.policy_id,
            raw_payload={"tool_name": tool_name, "arguments": req.arguments, "ticket_id": ticket["id"]},
        )
        return ToolGateResponse(
            decision=Decision.ESCALATE_HUMAN,
            risk_tier=risk_tier,
            confidence=conf_breakdown.calibrated,
            why_unsure=why_unsure,
            ticket_id=ticket["id"],
            result={
                "status": "ESCALATED_PENDING_HUMAN",
                "ticket_id": ticket["id"],
                "confidence": conf_breakdown.calibrated,
                "reasons": why_unsure,
                "instruction": (
                    f"Do not retry {tool_name}. Inform the user ticket {ticket['id']} "
                    "is queued for human review."
                ),
            },
            trust_card=card,
        )

    # All Progent preconditions & confidence checks passed
    result = execute_fintech_tool(tool_name, req.arguments)
    card = audit.record_decision(
        session_id=session_id,
        agent_id=req.agent_id,
        decision=Decision.ALLOW,
        risk_tier=risk_tier,
        confidence=conf_breakdown,
        signals=signals,
        why_unsure=why_unsure,
        verification_actions=["Verified Progent preconditions, evidence, and amount limits."],
        policy_id=policy_eval.policy_id,
        raw_payload={"tool_name": tool_name, "arguments": req.arguments, "result": result},
    )
    return ToolGateResponse(
        decision=Decision.ALLOW,
        risk_tier=risk_tier,
        confidence=conf_breakdown.calibrated,
        why_unsure=why_unsure,
        result=result,
        trust_card=card,
    )
