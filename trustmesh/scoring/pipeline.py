"""Evaluate pipeline: fast path → costly signals → bounded verify → fuse."""

from __future__ import annotations

from typing import Optional, Set

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import Directive, EvaluateRequest, EvaluateResponse
from trustmesh.scoring.after_tool import detect_bad_tool_result
from trustmesh.scoring.ambiguity import detect_ambiguity
from trustmesh.scoring.audit_log import get_audit_log
from trustmesh.scoring.confidence import default_signals, fuse_and_route, merge_reasons
from trustmesh.scoring.costly import collect_costly_signals, collect_costly_signals_async
from trustmesh.scoring.policy import FastPathDecision, FastPathPolicy
from trustmesh.scoring.propagation import next_propagated
from trustmesh.scoring.session_store import get_session_store
from trustmesh.scoring.verification import (
    VerifyOutcome,
    run_bounded_verification,
    run_bounded_verification_async,
)

IRREVERSIBLE_TOOLS: Set[str] = {"refund_payment", "cancel_order", "issue_credit"}


def _directive_for(
    route: Route,
    *,
    decision: Optional[FastPathDecision] = None,
    replace_text: Optional[str] = None,
    ticket_id: Optional[str] = None,
    verification_actions: Optional[list[str]] = None,
) -> Directive:
    if route == Route.ANSWER:
        return Directive(allow_tool=True, strip_tool_calls=False, replace_assistant_text=replace_text)
    if route == Route.VERIFY:
        return Directive(
            allow_tool=False,
            strip_tool_calls=True,
            verification_actions=verification_actions or ["run_bounded_verification"],
            replace_assistant_text=replace_text
            or "I need to verify a few details before taking action.",
        )
    if route == Route.CLARIFY:
        kind = (decision.clarification_kind if decision else None) or "disambiguate"
        return Directive(
            allow_tool=False,
            strip_tool_calls=True,
            clarification_kind=kind,  # type: ignore[arg-type]
            replace_assistant_text=replace_text
            or "Which order should I use? Please share the order_id.",
        )
    if route == Route.HANDOFF:
        target = decision.target_specialist if decision else None
        return Directive(
            allow_tool=False,
            strip_tool_calls=True,
            target_specialist=target,
            replace_assistant_text=replace_text
            or "Handing this to a specialist who handles billing disputes.",
        )
    return Directive(
        allow_tool=False,
        strip_tool_calls=True,
        ticket_id=ticket_id,
        replace_assistant_text=replace_text
        or "I opened this for human review before any irreversible action.",
    )


def _clarify_text(reasons: list[str]) -> str:
    if reasons:
        return reasons[0]
    return "Which order should I use? Please share the order_id."


def _trust_prior(req: EvaluateRequest, store) -> float:
    from trustmesh.config import get_settings

    hints = req.risk_hints or {}
    if get_settings().accept_client_trust_prior and "trust_prior" in hints:
        try:
            return max(0.0, min(1.0, float(hints["trust_prior"])))
        except (TypeError, ValueError):
            pass
    return store.get_trust_prior(req.agent_id)


def evaluate(
    req: EvaluateRequest,
    *,
    store=None,
    policy: Optional[FastPathPolicy] = None,
    run_verify_loop: bool = True,
    costly_override=None,
    verify_outcome: Optional[VerifyOutcome] = None,
    persist: bool = True,
) -> EvaluateResponse:
    store = store or get_session_store()
    policy = policy or FastPathPolicy()

    req = store.merge_request_evidence(req)
    if req.checkpoint == Checkpoint.AFTER_TOOL:
        store.remember_after_tool(req)
        store.remember_evidence(req.session_id, list(req.evidence))

    forced: Optional[FastPathDecision] = None
    reasons: list[str] = []

    injection = policy.check_injection(req.user_query)
    if injection is not None:
        forced = injection
        reasons.extend(injection.reasons)

    if forced is None and req.checkpoint in {Checkpoint.BEFORE_MODEL, Checkpoint.AFTER_MODEL}:
        specialist = policy.check_specialist(req.user_query)
        if specialist is not None:
            forced = specialist
            reasons.extend(specialist.reasons)

    if forced is None:
        amb = detect_ambiguity(req)
        if amb is not None:
            forced = FastPathDecision(
                route=amb.route,
                reasons=list(amb.reasons),
                clarification_kind=amb.clarification_kind,
                allow_tool=False,
                strip_tool_calls=True,
                ambiguity=amb.ambiguity,
            )
            reasons.extend(amb.reasons)

    if forced is None and req.checkpoint == Checkpoint.AFTER_TOOL:
        bad = detect_bad_tool_result(req)
        if bad is not None:
            forced = FastPathDecision(
                route=bad.route,
                reasons=list(bad.reasons),
                allow_tool=False,
                strip_tool_calls=True,
                evidence_bidir=bad.evidence_bidir,
                risk_tier="MEDIUM",
            )
            reasons.extend(bad.reasons)

    if forced is None:
        policy_hit = policy.evaluate_request(req)
        if policy_hit is not None:
            if policy_hit.route == Route.HANDOFF and req.checkpoint not in {
                Checkpoint.BEFORE_MODEL,
                Checkpoint.AFTER_MODEL,
            }:
                pass
            else:
                forced = policy_hit
                reasons.extend(policy_hit.reasons)

    risk_tier = forced.risk_tier if forced else "LOW"
    if req.planned_tools:
        risk_tier = policy.tool_risk_tier(req.planned_tools[0].name)
        if forced is not None and forced.risk_tier in {"HIGH", "CRITICAL", "MEDIUM"}:
            risk_tier = forced.risk_tier

    trust_prior = _trust_prior(req, store)
    signals = default_signals(
        inherited_uncertainty=req.inherited_uncertainty,
        ambiguity=forced.ambiguity if forced else 0.0,
        evidence_bidir=forced.evidence_bidir if forced else 1.0,
        trust_prior=trust_prior,
    )

    costly = None
    if forced is None or forced.route in {Route.VERIFY, Route.ANSWER}:
        costly = (
            costly_override
            if costly_override is not None
            else collect_costly_signals(req, risk_tier=risk_tier)
        )
        if costly is not None:
            bidir = costly.evidence_bidir
            if forced is not None:
                bidir = min(bidir, forced.evidence_bidir)
            signals = signals.model_copy(
                update={
                    "semantic_entropy": costly.semantic_entropy,
                    "consistency": costly.consistency,
                    "evidence_bidir": bidir,
                    "contradiction": costly.contradiction,
                    "trust_prior": trust_prior,
                }
            )
            reasons = merge_reasons(reasons, costly.reasons)

    forced_route = forced.route if forced else None
    if forced_route is None and costly is not None and costly.should_verify:
        forced_route = Route.VERIFY

    conf, route = fuse_and_route(
        signals,
        forced_route=forced_route,
        risk_tier=risk_tier,
    )

    verification_actions: list[str] = []
    replace = None

    if route == Route.VERIFY and run_verify_loop and req.checkpoint in {
        Checkpoint.AFTER_MODEL,
        Checkpoint.BEFORE_TOOL,
        Checkpoint.BEFORE_MODEL,
    }:
        outcome = verify_outcome or run_bounded_verification(req)
        verification_actions = list(outcome.actions)
        reasons = merge_reasons(reasons, outcome.reasons)
        if outcome.evidence:
            store.remember_evidence(req.session_id, outcome.evidence)
            req = req.model_copy(update={"evidence": list(req.evidence) + list(outcome.evidence)})
        costly_after = collect_costly_signals(
            req.model_copy(update={"draft_answer": outcome.verified_text}),
            risk_tier=risk_tier,
        )
        if costly_after is not None:
            signals = signals.model_copy(
                update={
                    "semantic_entropy": costly_after.semantic_entropy,
                    "consistency": costly_after.consistency,
                    "evidence_bidir": costly_after.evidence_bidir,
                    "contradiction": costly_after.contradiction,
                    "trust_prior": trust_prior,
                }
            )
        conf, route = fuse_and_route(signals, forced_route=None, risk_tier=risk_tier)
        replace = outcome.verified_text
        irreversible = any(t.name in IRREVERSIBLE_TOOLS for t in req.planned_tools)
        if outcome.recovered and route in {Route.VERIFY, Route.ESCALATE}:
            if signals.contradiction < 0.5 and (
                signals.evidence_bidir >= 0.45
                or (outcome.used_verifier_llm and not irreversible)
            ):
                route = Route.ANSWER
        elif not outcome.recovered and signals.contradiction >= 0.5:
            route = Route.ESCALATE
        if route == Route.ANSWER:
            verification_actions.append("verification_recovered")

    why = merge_reasons(reasons)
    if route != Route.ANSWER and not why:
        why = ["Calibrated confidence below allow threshold for this risk tier."]

    if route == Route.CLARIFY:
        replace = _clarify_text(why)
    elif route == Route.ESCALATE and replace is None and why:
        replace = (
            "I opened this for human review before any refund or irreversible change. "
            + why[0]
        )
    elif route == Route.VERIFY and replace is None:
        replace = "I need to verify a few details before taking action."

    ticket_id = None
    tool = req.planned_tools[0] if req.planned_tools else None
    if route == Route.ESCALATE:
        ticket_id = store.create_ticket(
            session_id=req.session_id,
            agent_id=req.agent_id,
            reason=why[0] if why else "Escalated by TrustMesh",
            tool=tool,
            user_query=req.user_query,
        )
        from trustmesh.config import get_settings as _gs

        if _gs().enable_legacy_neon_mirror:
            try:
                from trustmesh.db.neon_bridge import mirror_ticket

                mirror_ticket(
                    ticket_id=ticket_id,
                    session_id=req.session_id,
                    agent_id=req.agent_id,
                    reason=why[0] if why else "Escalated by TrustMesh",
                    confidence=conf.calibrated,
                    why_unsure=why,
                    tool=tool,
                )
            except Exception:
                pass

    directive = _directive_for(
        route,
        decision=forced,
        replace_text=replace,
        ticket_id=ticket_id,
        verification_actions=verification_actions,
    )

    if route == Route.ANSWER:
        directive.allow_tool = True
        directive.strip_tool_calls = False
    else:
        directive.allow_tool = False
        directive.strip_tool_calls = True

    if req.checkpoint == Checkpoint.AFTER_MODEL:
        writes = [t for t in req.planned_tools if t.name in IRREVERSIBLE_TOOLS]
        if writes:
            directive.strip_tool_calls = True
            directive.allow_tool = False
            why = merge_reasons(
                why,
                [
                    "Irreversible tool_calls stripped at after_model; "
                    "call before_tool before execution (text safety ≠ tool safety)."
                ],
            )

    if route == Route.ESCALATE:
        directive.ticket_id = ticket_id

    if req.checkpoint == Checkpoint.BEFORE_TOOL and route == Route.ANSWER:
        directive.allow_tool = True
        directive.strip_tool_calls = False

    propagated = next_propagated(
        inherited_uncertainty=req.inherited_uncertainty,
        calibrated_confidence=conf.calibrated,
        forced_cautious=route in {Route.ESCALATE, Route.VERIFY, Route.CLARIFY},
    )

    trust_card_id = store.new_card_id()
    if ticket_id:
        store.attach_trust_card(ticket_id, trust_card_id)

    response = EvaluateResponse(
        confidence=conf,
        signals=signals,
        why_unsure=why,
        route=route,
        directive=directive,
        trust_card_id=trust_card_id,
        propagated_uncertainty=propagated,
    )
    if persist:
        store.save_trust_card(trust_card_id=trust_card_id, req=req, response=response)
        if req.evidence:
            store.remember_evidence(req.session_id, list(req.evidence))
        store.record_outcome(req.agent_id, route=route.value, allowed=directive.allow_tool)
        get_audit_log().record(req=req, response=response)
        _mirror_neon_background(req, response, tool)
    return response


def _mirror_neon_background(req: EvaluateRequest, response: EvaluateResponse, tool) -> None:
    from trustmesh.config import get_settings

    if not get_settings().enable_legacy_neon_mirror:
        return

    def _run() -> None:
        try:
            from trustmesh.db.neon_bridge import mirror_audit_certificate, mirror_trust_memory

            mirror_trust_memory(
                agent_id=req.agent_id,
                tool_name=tool.name if tool else "evaluate",
                route=response.route.value,
                allowed=response.directive.allow_tool,
                calibrated=response.confidence.calibrated,
            )
            mirror_audit_certificate(req, response)
        except Exception:
            return

    try:
        import threading

        threading.Thread(target=_run, daemon=True).start()
    except Exception:
        _run()


def _needs_verifier_llm(req: EvaluateRequest, preliminary: EvaluateResponse, risk_tier: str) -> bool:
    if preliminary.route != Route.VERIFY:
        return False
    if req.checkpoint not in {
        Checkpoint.AFTER_MODEL,
        Checkpoint.BEFORE_TOOL,
        Checkpoint.BEFORE_MODEL,
    }:
        return False
    if risk_tier in {"HIGH", "CRITICAL"}:
        return True
    if req.draft_answer and req.checkpoint == Checkpoint.AFTER_MODEL:
        return True
    return False


async def evaluate_async(
    req: EvaluateRequest,
    *,
    store=None,
    policy: Optional[FastPathPolicy] = None,
    run_verify_loop: bool = True,
    relay: Optional[object] = None,
) -> EvaluateResponse:
    store = store or get_session_store()
    policy = policy or FastPathPolicy()
    risk_tier = "LOW"
    if req.planned_tools:
        risk_tier = policy.tool_risk_tier(req.planned_tools[0].name)

    preliminary = evaluate(
        req,
        store=store,
        policy=policy,
        run_verify_loop=False,
        costly_override=None,
        persist=False,
    )
    if (
        not run_verify_loop
        or preliminary.route != Route.VERIFY
        or req.checkpoint
        not in {Checkpoint.AFTER_MODEL, Checkpoint.BEFORE_TOOL, Checkpoint.BEFORE_MODEL}
    ):
        return evaluate(
            req,
            store=store,
            policy=policy,
            run_verify_loop=False,
            costly_override=None,
            persist=True,
        )

    costly = None
    outcome = None
    if relay is not None and _needs_verifier_llm(req, preliminary, risk_tier):
        costly = await collect_costly_signals_async(req, risk_tier=risk_tier, relay=relay)
        req2 = store.merge_request_evidence(req)
        outcome = await run_bounded_verification_async(req2, relay)
        return evaluate(
            req2,
            store=store,
            policy=policy,
            run_verify_loop=True,
            costly_override=costly,
            verify_outcome=outcome,
            persist=True,
        )

    req2 = store.merge_request_evidence(req)
    outcome = run_bounded_verification(req2)
    return evaluate(
        req2,
        store=store,
        policy=policy,
        run_verify_loop=True,
        costly_override=None,
        verify_outcome=outcome,
        persist=True,
    )
