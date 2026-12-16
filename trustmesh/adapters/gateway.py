"""Plug 3: Outer Black-Box Gateway (POST /gateway/chat) with Policy + Verification + Handoff."""

from __future__ import annotations

from typing import Any, Dict, List

import httpx
from fastapi import APIRouter, Depends

from demo_agents.specialist_billing_agent import handle_specialist_query
from trustmesh.adapters.llm_proxy import get_relay_router
from trustmesh.config import get_settings
from trustmesh.db.supabase_client import TrustMeshStore, get_store
from trustmesh.engines.audit import AuditEngine
from trustmesh.engines.confidence import ConfidenceEngine
from trustmesh.engines.evidence import EvidenceAnalyzer
from trustmesh.engines.policy import PolicyEngine
from trustmesh.engines.trust_memory import TrustMemoryEngine
from trustmesh.engines.uncertainty import UncertaintyEngine
from trustmesh.engines.verification import VerificationPlanner, build_clarification_message
from trustmesh.models import Decision, GatewayChatRequest, RiskTier, SignalVector
from trustmesh.relay.router import LLMRelayRouter

router = APIRouter(tags=["Plug 3 - Black-Box Gateway"])


@router.post("/gateway/chat")
async def blackbox_gateway(
    req: GatewayChatRequest,
    store: TrustMeshStore = Depends(get_store),
    relay: LLMRelayRouter = Depends(get_relay_router),
) -> Dict[str, Any]:
    """Wrap any external black-box agent with pre-flight policy and post-flight verification."""
    settings = get_settings()
    messages = [{"role": "user", "content": req.user_query}]
    session_id = store.derive_session_id(messages, explicit_session=req.session_id)
    sess = store.get_session(session_id)

    policy_engine = PolicyEngine()
    trust_mem = TrustMemoryEngine(store)
    prior_snap = trust_mem.get_snapshot(req.agent_id, "gateway_chat")
    confidence_engine = ConfidenceEngine()
    audit = AuditEngine(store)

    # Pre-flight contextual safety & specialist routing
    turn_policy = policy_engine.evaluate_turn(
        user_query=req.user_query,
        evidence_items=sess["evidence"],
        domain_prior=prior_snap.mean,
        reflexion_notes=prior_snap.reflexion_notes,
    )
    if turn_policy.forced_decision == Decision.HANDOFF_SPECIALIST:
        spec_res = await handle_specialist_query(
            user_query=req.user_query,
            evidence_items=sess["evidence"],
            relay=relay,
        )
        signals = SignalVector(consistency=1.0, evidence_bidir=0.8, trust_prior=prior_snap.mean)
        conf_breakdown, _, why_unsure = confidence_engine.score(
            signals=signals, risk_tier=turn_policy.risk_tier, policy_reasons=turn_policy.reasons
        )
        card = audit.record_decision(
            session_id=session_id,
            agent_id=req.agent_id,
            decision=Decision.HANDOFF_SPECIALIST,
            risk_tier=turn_policy.risk_tier,
            confidence=conf_breakdown,
            signals=signals,
            why_unsure=why_unsure,
            verification_actions=[f"Routed to {turn_policy.target_specialist} ({spec_res['case_id']})."],
            target_specialist=turn_policy.target_specialist,
            policy_id=turn_policy.policy_id,
            raw_payload={"user_query": req.user_query, "specialist": spec_res},
            provider_used=spec_res["provider_used"],
        )
        return {"session_id": session_id, "answer": spec_res["answer"], "trust_card": card.model_dump()}

    # Call closed agent URL or primary relay
    if req.agent_url:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            resp = await client.post(
                req.agent_url, json={"query": req.user_query, "session_id": session_id}
            )
            resp.raise_for_status()
            data = resp.json()
            answer = str(data.get("answer") or data.get("response") or data)
            provider_used = f"external/{req.agent_url}"
    else:
        completion, provider_used = await relay.chat_completion(
            {"messages": messages}, role="primary"
        )
        answer = str((completion.get("choices") or [{}])[0].get("message", {}).get("content", ""))

    uncertainty_engine = UncertaintyEngine(relay=relay)
    evidence_engine = EvidenceAnalyzer(relay=relay)

    unc_res = await uncertainty_engine.analyze(user_query=req.user_query, run_k_sampling=False)
    ev_res = await evidence_engine.analyze(draft_text=answer, evidence_items=sess["evidence"])
    signals = SignalVector(
        semantic_entropy=unc_res.semantic_entropy,
        consistency=unc_res.consistency,
        evidence_bidir=ev_res.evidence_bidir,
        contradiction=ev_res.contradiction,
        ambiguity=unc_res.ambiguity,
        trust_prior=prior_snap.mean,
    )
    conf_breakdown, decision, why_unsure = confidence_engine.score(
        signals=signals,
        risk_tier=RiskTier.LOW,
        uncertainty_reasons=unc_res.reasons,
        evidence_reasons=ev_res.reasons,
    )

    verification_actions: List[str] = []
    if decision == Decision.ASK_CLARIFICATION:
        answer = build_clarification_message(req.user_query, why_unsure)
        verification_actions.append("Pre/post-flight detected ambiguity -> ASK_CLARIFICATION.")
    elif decision == Decision.REQUIRE_VERIFICATION:
        planner = VerificationPlanner(store=store, relay=relay)
        outcome = await planner.verify_and_refine(
            session_id=session_id,
            user_query=req.user_query,
            draft_text=answer,
            initial_evidence_result=ev_res,
            ambiguity=unc_res.ambiguity,
            ambiguity_reasons=unc_res.reasons,
        )
        answer = outcome.verified_text
        verification_actions.extend(outcome.actions_taken)
        signals = SignalVector(
            semantic_entropy=unc_res.semantic_entropy,
            consistency=unc_res.consistency,
            evidence_bidir=outcome.evidence_result.evidence_bidir,
            contradiction=outcome.evidence_result.contradiction,
            ambiguity=unc_res.ambiguity,
            trust_prior=prior_snap.mean,
        )
        conf_breakdown, decision, why_unsure = confidence_engine.score(
            signals=signals,
            risk_tier=RiskTier.LOW,
            uncertainty_reasons=unc_res.reasons,
            evidence_reasons=outcome.evidence_result.reasons,
        )
        if conf_breakdown.calibrated >= 0.65 and signals.contradiction < 0.4:
            decision = Decision.ALLOW_WITH_CAVEAT

    card = audit.record_decision(
        session_id=session_id,
        agent_id=req.agent_id,
        decision=decision,
        risk_tier=RiskTier.LOW,
        confidence=conf_breakdown,
        signals=signals,
        why_unsure=why_unsure,
        verification_actions=verification_actions,
        clarification_kind="disambiguate" if decision == Decision.ASK_CLARIFICATION else None,
        policy_id=turn_policy.policy_id,
        raw_payload={"user_query": req.user_query, "answer": answer},
        provider_used=provider_used,
    )
    return {"session_id": session_id, "answer": answer, "trust_card": card.model_dump()}
