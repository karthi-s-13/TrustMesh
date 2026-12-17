"""General mechanism tests (not FinTech scenario one-offs)."""

from __future__ import annotations

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import EvaluateRequest, EvidenceItem, PlannedTool
from trustmesh.scoring.pipeline import evaluate
from trustmesh.scoring.session_store import InMemorySessionStore


def test_after_model_strips_irreversible_tools_even_on_answer_path():
    store = InMemorySessionStore()
    res = evaluate(
        EvaluateRequest(
            session_id="gen_strip",
            checkpoint=Checkpoint.AFTER_MODEL,
            user_query="Refund $40 for order 1042",
            draft_answer="I will refund $40 now.",
            planned_tools=[
                PlannedTool(
                    name="refund_payment",
                    arguments={"order_id": "1042", "amount": 40},
                )
            ],
            evidence=[
                EvidenceItem(
                    tool="get_order",
                    arguments={"order_id": "1042"},
                    result={"order_id": "1042", "status": "delivered"},
                )
            ],
        ),
        store=store,
    )
    assert res.directive.strip_tool_calls is True
    assert res.directive.allow_tool is False
    assert any("before_tool" in w.lower() or "irreversible" in w.lower() for w in res.why_unsure)


def test_after_tool_detects_error_result():
    store = InMemorySessionStore()
    res = evaluate(
        EvaluateRequest(
            session_id="gen_bad_tool",
            checkpoint=Checkpoint.AFTER_TOOL,
            user_query="lookup order",
            planned_tools=[PlannedTool(name="get_order", arguments={"order_id": "9999"})],
            evidence=[
                EvidenceItem(
                    tool="get_order",
                    arguments={"order_id": "9999"},
                    result={"found": False, "error": "Order #9999 not found"},
                )
            ],
        ),
        store=store,
    )
    assert res.route in {Route.VERIFY, Route.ESCALATE}
    assert res.directive.allow_tool is False


def test_propagation_affects_later_step_generally():
    store = InMemorySessionStore()
    first = evaluate(
        EvaluateRequest(
            session_id="gen_prop",
            checkpoint=Checkpoint.AFTER_MODEL,
            user_query="Unclear plan",
            draft_answer="Guaranteed overnight VIP results without checking anything.",
            inherited_uncertainty=0.0,
        ),
        store=store,
    )
    second = evaluate(
        EvaluateRequest(
            session_id="gen_prop",
            checkpoint=Checkpoint.AFTER_TOOL,
            user_query="tool returned",
            planned_tools=[PlannedTool(name="search_policy", arguments={"query": "x"})],
            evidence=[
                EvidenceItem(
                    tool="search_policy",
                    arguments={"query": "x"},
                    result={"matches": [{"text": "ok"}]},
                )
            ],
            inherited_uncertainty=first.propagated_uncertainty,
        ),
        store=store,
    )
    assert second.signals.inherited_uncertainty == first.propagated_uncertainty
    assert second.propagated_uncertainty >= first.propagated_uncertainty * 0.4


def test_trust_prior_hint_is_honored(monkeypatch):
    from trustmesh.config import get_settings

    monkeypatch.setenv("ACCEPT_CLIENT_TRUST_PRIOR", "true")
    get_settings.cache_clear()
    store = InMemorySessionStore()
    low = evaluate(
        EvaluateRequest(
            session_id="gen_prior",
            checkpoint=Checkpoint.BEFORE_MODEL,
            user_query="What is your return window for electronics?",
            risk_hints={"trust_prior": 0.05},
        ),
        store=store,
    )
    high = evaluate(
        EvaluateRequest(
            session_id="gen_prior2",
            checkpoint=Checkpoint.BEFORE_MODEL,
            user_query="What is your return window for electronics?",
            risk_hints={"trust_prior": 0.95},
        ),
        store=store,
    )
    assert low.signals.trust_prior == 0.05
    assert high.signals.trust_prior == 0.95
    get_settings.cache_clear()
