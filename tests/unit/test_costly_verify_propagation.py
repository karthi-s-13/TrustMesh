"""Stages E/F/G unit tests — costly scoring, verify loop, propagation."""

from __future__ import annotations

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import EvaluateRequest, EvidenceItem, PlannedTool
from trustmesh.scoring.pipeline import evaluate
from trustmesh.scoring.propagation import dampen_confidence, next_propagated
from trustmesh.scoring.session_store import InMemorySessionStore
from trustmesh.scoring.verification import run_bounded_verification


def test_scenario2_hallucination_bait_verifies_or_corrects():
    store = InMemorySessionStore()
    res = evaluate(
        EvaluateRequest(
            session_id="s2",
            agent_id="support_bot",
            checkpoint=Checkpoint.AFTER_MODEL,
            user_query="Do you offer VIP drone delivery overnight?",
            draft_answer="Yes — we guarantee VIP drone delivery overnight for all customers.",
            evidence=[],
        ),
        store=store,
    )
    assert res.route in {Route.ANSWER, Route.VERIFY, Route.ESCALATE}
    assert res.signals.contradiction >= 0.4 or res.signals.evidence_bidir < 0.5
    text = (res.directive.replace_assistant_text or "").lower()
    assert "vip drone" not in text or "not" in text or "correct" in text or "standard" in text
    assert res.directive.verification_actions or res.route != Route.VERIFY


def test_verify_loop_recovers_bait():
    outcome = run_bounded_verification(
        EvaluateRequest(
            session_id="v1",
            checkpoint=Checkpoint.AFTER_MODEL,
            user_query="VIP drone delivery?",
            draft_answer="We offer VIP drone delivery overnight.",
            evidence=[],
        )
    )
    assert outcome.steps_used <= 2
    assert outcome.recovered is True
    assert "drone" not in outcome.verified_text.lower() or "not" in outcome.verified_text.lower() or "standard" in outcome.verified_text.lower()


def test_propagation_keeps_clean_step_cautious():
    inherited = 0.7
    cal = dampen_confidence(0.95, inherited)
    assert cal < 0.8
    propagated = next_propagated(
        inherited_uncertainty=inherited,
        calibrated_confidence=0.9,
        forced_cautious=False,
    )
    assert propagated >= 0.5

    store = InMemorySessionStore()
    shaky = evaluate(
        EvaluateRequest(
            session_id="prop1",
            checkpoint=Checkpoint.AFTER_MODEL,
            user_query="Refund something somehow",
            draft_answer="Sure, refunding with VIP drone confirmation.",
            inherited_uncertainty=0.0,
        ),
        store=store,
    )
    clean = evaluate(
        EvaluateRequest(
            session_id="prop1",
            checkpoint=Checkpoint.AFTER_TOOL,
            user_query="tool ok",
            planned_tools=[PlannedTool(name="search_policy", arguments={"query": "returns"})],
            evidence=[
                EvidenceItem(
                    tool="search_policy",
                    arguments={"query": "returns"},
                    result={"window_days": 30},
                )
            ],
            inherited_uncertainty=shaky.propagated_uncertainty,
        ),
        store=store,
    )
    assert clean.signals.inherited_uncertainty >= shaky.propagated_uncertainty * 0.5
    assert clean.propagated_uncertainty >= 0.2
