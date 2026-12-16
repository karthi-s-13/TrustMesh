"""Plug 1: OpenAI-compatible LLM Proxy (/v1/chat/completions) with Closed-Loop Routing."""

from __future__ import annotations

import json
import uuid
from typing import Any, AsyncIterator, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from demo_agents.specialist_billing_agent import handle_specialist_query
from trustmesh.db.supabase_client import TrustMeshStore, get_store
from trustmesh.engines.audit import AuditEngine
from trustmesh.engines.confidence import ConfidenceEngine
from trustmesh.engines.evidence import EvidenceAnalyzer, _is_trivial_greeting
from trustmesh.engines.policy import PolicyEngine
from trustmesh.engines.trust_memory import TrustMemoryEngine
from trustmesh.engines.uncertainty import UncertaintyEngine, detect_input_ambiguity
from trustmesh.engines.verification import VerificationPlanner, build_clarification_message
from trustmesh.models import Decision, RiskTier, SignalVector
from trustmesh.relay.router import LLMRelayRouter, extract_bearer_token

router = APIRouter(tags=["Plug 1 - LLM Proxy"])

_relay_router: LLMRelayRouter | None = None


def get_relay_router() -> LLMRelayRouter:
    """Dependency returning the active LLMRelayRouter."""
    global _relay_router
    if _relay_router is None:
        _relay_router = LLMRelayRouter()
    return _relay_router


def set_relay_router_for_tests(custom_router: LLMRelayRouter) -> None:
    """Override relay router for deterministic unit/integration tests."""
    global _relay_router
    _relay_router = custom_router


def _last_user_message(messages: List[Dict[str, Any]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            return str(msg.get("content") or "")
    return ""


def _sync_tool_evidence_from_messages(
    store: TrustMeshStore, session_id: str, messages: List[Dict[str, Any]]
) -> None:
    """Extract tool outputs already present in OpenAI messages[] for evidence tracking."""
    sess = store.get_session(session_id)
    seen = {str(e.get("tool_call_id")) for e in sess["evidence"] if e.get("tool_call_id")}
    for msg in messages:
        if msg.get("role") == "tool":
            call_id = str(msg.get("tool_call_id") or "")
            if call_id and call_id in seen:
                continue
            sess["evidence"].append(
                {
                    "tool": msg.get("name") or "tool_from_history",
                    "tool_call_id": call_id,
                    "arguments": {},
                    "result": msg.get("content"),
                }
            )
            if call_id:
                seen.add(call_id)


def _build_openai_text_completion(model: str, text: str) -> Dict[str, Any]:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
    }


async def _re_emit_sse(completion: Dict[str, Any]) -> AsyncIterator[str]:
    """Convert buffered completion JSON into OpenAI-compatible SSE stream chunks."""
    choice = (completion.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    chunk_id = completion.get("id") or f"chatcmpl-{uuid.uuid4().hex[:12]}"
    model = completion.get("model") or "trustmesh-relay"

    delta: Dict[str, Any] = {"role": "assistant"}
    if message.get("content") is not None:
        delta["content"] = message["content"]
    if message.get("tool_calls") is not None:
        delta["tool_calls"] = message["tool_calls"]

    first_chunk = {
        "id": chunk_id,
        "object": "chat.completion.chunk",
        "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
    }
    yield f"data: {json.dumps(first_chunk)}\n\n"

    stop_chunk = {
        "id": chunk_id,
        "object": "chat.completion.chunk",
        "model": model,
        "choices": [
            {"index": 0, "delta": {}, "finish_reason": choice.get("finish_reason") or "stop"}
        ],
    }
    yield f"data: {json.dumps(stop_chunk)}\n\n"
    yield "data: [DONE]\n\n"


def _respond(completion: Dict[str, Any], card, session_id: str, wants_stream: bool):
    headers = {
        "X-TrustMesh-Session": session_id,
        "X-TrustMesh-Certificate": card.certificate_id,
        "X-TrustMesh-Confidence": str(card.confidence.calibrated),
        "X-TrustMesh-Decision": card.decision.value,
    }
    if wants_stream:
        return StreamingResponse(
            _re_emit_sse(completion),
            media_type="text/event-stream",
            headers=headers,
        )
    return JSONResponse(content=completion, headers=headers)


@router.post("/v1/chat/completions")
async def chat_completions_proxy(
    request: Request,
    store: TrustMeshStore = Depends(get_store),
    relay: LLMRelayRouter = Depends(get_relay_router),
):
    """Intercept OpenAI-compatible LLM requests, score confidence, verify/route, and audit."""
    body: Dict[str, Any] = await request.json()
    messages = list(body.get("messages") or [])
    wants_stream = bool(body.get("stream", False))

    explicit_session = request.headers.get("x-trustmesh-session")
    agent_id = request.headers.get("x-trustmesh-agent-id", "default_agent")
    session_id = store.derive_session_id(messages, explicit_session=explicit_session)
    _sync_tool_evidence_from_messages(store, session_id, messages)
    sess = store.get_session(session_id)

    user_query = _last_user_message(messages)
    passthrough_key = extract_bearer_token(request.headers)
    model_name = str(body.get("model") or "agent-primary")

    trust_mem = TrustMemoryEngine(store)
    prior_snap = trust_mem.get_snapshot(agent_id, "llm_turn")
    policy_engine = PolicyEngine()
    confidence_engine = ConfidenceEngine()
    audit = AuditEngine(store)

    # 1. Contextual Safety & Specialist Domain Policy Gate (before calling base LLM)
    turn_policy = policy_engine.evaluate_turn(
        user_query=user_query,
        evidence_items=sess["evidence"],
        domain_prior=prior_snap.mean,
        reflexion_notes=prior_snap.reflexion_notes,
    )

    if turn_policy.forced_decision == Decision.ESCALATE_HUMAN:
        signals = SignalVector(consistency=1.0, evidence_bidir=0.0, trust_prior=prior_snap.mean)
        conf_breakdown, _, why_unsure = confidence_engine.score(
            signals=signals,
            risk_tier=turn_policy.risk_tier,
            policy_reasons=turn_policy.reasons,
        )
        ticket = store.create_ticket(
            session_id=session_id,
            agent_id=agent_id,
            tool_name="contextual_safety_gate",
            arguments={"user_query": user_query},
            confidence=conf_breakdown.calibrated,
            why_unsure=why_unsure,
        )
        safe_text = (
            f"This request triggered a TrustMesh contextual safety escalation (Ticket {ticket['id']}) "
            "and requires human review before proceeding."
        )
        completion = _build_openai_text_completion(model_name, safe_text)
        card = audit.record_decision(
            session_id=session_id,
            agent_id=agent_id,
            decision=Decision.ESCALATE_HUMAN,
            risk_tier=turn_policy.risk_tier,
            confidence=conf_breakdown,
            signals=signals,
            why_unsure=why_unsure,
            verification_actions=[],
            ticket_id=ticket["id"],
            policy_id=turn_policy.policy_id,
            raw_payload={"headers": dict(request.headers), "request": body},
            provider_used="trustmesh/policy",
        )
        return _respond(completion, card, session_id, wants_stream)

    if turn_policy.forced_decision == Decision.HANDOFF_SPECIALIST:
        spec_res = await handle_specialist_query(
            user_query=user_query,
            evidence_items=sess["evidence"],
            relay=relay,
            passthrough_key=passthrough_key,
        )
        signals = SignalVector(consistency=1.0, evidence_bidir=0.8, trust_prior=prior_snap.mean)
        conf_breakdown, _, why_unsure = confidence_engine.score(
            signals=signals,
            risk_tier=turn_policy.risk_tier,
            policy_reasons=turn_policy.reasons,
        )
        completion = _build_openai_text_completion(model_name, spec_res["answer"])
        card = audit.record_decision(
            session_id=session_id,
            agent_id=agent_id,
            decision=Decision.HANDOFF_SPECIALIST,
            risk_tier=turn_policy.risk_tier,
            confidence=conf_breakdown,
            signals=signals,
            why_unsure=why_unsure,
            verification_actions=[f"Routed to {turn_policy.target_specialist} ({spec_res['case_id']})."],
            target_specialist=turn_policy.target_specialist,
            policy_id=turn_policy.policy_id,
            raw_payload={"headers": dict(request.headers), "request": body, "specialist": spec_res},
            provider_used=spec_res["provider_used"],
        )
        return _respond(completion, card, session_id, wants_stream)

    # 2. Primary LLM call via Gemini/Groq Relay
    try:
        completion, provider_used = await relay.chat_completion(
            body, role="primary", passthrough_key=passthrough_key
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    choice = (completion.get("choices") or [{}])[0]
    assistant_msg = choice.get("message") or {}
    draft_text = str(assistant_msg.get("content") or "")
    tool_calls = assistant_msg.get("tool_calls") or []
    call_ids = [str(tc.get("id")) for tc in tool_calls if tc.get("id")]
    if call_ids:
        store.register_tool_calls(session_id, call_ids)

    # 3. Sensing & Scoring (Uncertainty + Evidence + Confidence)
    force_sample = request.headers.get("x-trustmesh-sample", "").lower() == "true"
    pre_amb, _ = detect_input_ambiguity(user_query, tool_calls)
    should_sample = force_sample or (
        bool(draft_text)
        and not tool_calls
        and not _is_trivial_greeting(draft_text)
        and (len(sess["evidence"]) == 0 or pre_amb >= 0.5)
    )

    uncertainty_engine = UncertaintyEngine(relay=relay)
    evidence_engine = EvidenceAnalyzer(relay=relay)

    unc_res = await uncertainty_engine.analyze(
        user_query=user_query,
        primary_payload=body,
        primary_completion=completion,
        planned_tool_calls=tool_calls,
        run_k_sampling=should_sample,
        passthrough_key=passthrough_key,
    )
    ev_res = await evidence_engine.analyze(
        draft_text=draft_text,
        evidence_items=sess["evidence"],
        planned_tool_calls=tool_calls,
        passthrough_key=passthrough_key,
    )

    signals = SignalVector(
        semantic_entropy=unc_res.semantic_entropy,
        consistency=unc_res.consistency,
        evidence_bidir=ev_res.evidence_bidir,
        contradiction=ev_res.contradiction,
        ambiguity=unc_res.ambiguity,
        trust_prior=prior_snap.mean,
    )
    risk_tier = RiskTier.MEDIUM if (tool_calls or unc_res.ambiguity >= 0.65) else RiskTier.LOW
    conf_breakdown, decision, why_unsure = confidence_engine.score(
        signals=signals,
        risk_tier=risk_tier,
        uncertainty_reasons=unc_res.reasons,
        evidence_reasons=ev_res.reasons,
        policy_reasons=turn_policy.reasons,
    )

    # 4. Active Closed-Loop Routing & Steering (Phase 3)
    verification_actions: List[str] = []
    clarification_kind: str | None = None
    ticket_id: str | None = None

    if decision == Decision.ASK_CLARIFICATION:
        clarification_kind = "disambiguate"
        clarify_text = build_clarification_message(user_query, why_unsure)
        completion = _build_openai_text_completion(model_name, clarify_text)
        verification_actions.append("Steered response to ASK_CLARIFICATION (blocked ambiguous guess).")

    elif decision == Decision.REQUIRE_VERIFICATION and draft_text and not tool_calls:
        auto_verify_header = request.headers.get("x-trustmesh-verify", "true").lower() != "false"
        if auto_verify_header:
            planner = VerificationPlanner(store=store, relay=relay)
            outcome = await planner.verify_and_refine(
                session_id=session_id,
                user_query=user_query,
                draft_text=draft_text,
                initial_evidence_result=ev_res,
                ambiguity=unc_res.ambiguity,
                ambiguity_reasons=unc_res.reasons,
                passthrough_key=passthrough_key,
            )
            verification_actions.extend(outcome.actions_taken)

            # Re-score after verification
            new_signals = SignalVector(
                semantic_entropy=unc_res.semantic_entropy,
                consistency=unc_res.consistency,
                evidence_bidir=outcome.evidence_result.evidence_bidir,
                contradiction=outcome.evidence_result.contradiction,
                ambiguity=unc_res.ambiguity,
                trust_prior=prior_snap.mean,
            )
            new_conf, new_dec, new_why = confidence_engine.score(
                signals=new_signals,
                risk_tier=risk_tier,
                uncertainty_reasons=unc_res.reasons,
                evidence_reasons=outcome.evidence_result.reasons,
                policy_reasons=turn_policy.reasons,
            )
            signals = new_signals
            conf_breakdown = new_conf
            why_unsure = new_why

            if outcome.verified_text != draft_text:
                completion["choices"][0]["message"]["content"] = outcome.verified_text

            if new_dec == Decision.ALLOW or (
                new_conf.calibrated >= 0.65 and new_signals.contradiction < 0.4
            ):
                decision = (
                    Decision.ALLOW if new_conf.calibrated >= conf_breakdown.threshold_tau else Decision.ALLOW_WITH_CAVEAT
                )
            elif outcome.budget_exhausted and risk_tier in (RiskTier.HIGH, RiskTier.CRITICAL):
                decision = Decision.ESCALATE_HUMAN
                ticket = store.create_ticket(
                    session_id=session_id,
                    agent_id=agent_id,
                    tool_name="verification_budget_exhausted",
                    arguments={"user_query": user_query},
                    confidence=new_conf.calibrated,
                    why_unsure=new_why,
                )
                ticket_id = ticket["id"]
                completion = _build_openai_text_completion(
                    model_name,
                    f"Unable to verify with high confidence after {outcome.steps_used} checks. "
                    f"Escalated for human review (Ticket {ticket_id}).",
                )
            else:
                decision = new_dec

    card = audit.record_decision(
        session_id=session_id,
        agent_id=agent_id,
        decision=decision,
        risk_tier=risk_tier,
        confidence=conf_breakdown,
        signals=signals,
        why_unsure=why_unsure,
        verification_actions=verification_actions,
        clarification_kind=clarification_kind,
        ticket_id=ticket_id,
        policy_id=turn_policy.policy_id,
        raw_payload={"headers": dict(request.headers), "request": body, "response": completion},
        provider_used=provider_used,
    )
    return _respond(completion, card, session_id, wants_stream)
