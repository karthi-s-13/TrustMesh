"""Phase 2 unit and integration tests for Uncertainty, Evidence, and Confidence Engines."""

from __future__ import annotations

import json
import math
import httpx
import pytest
from fastapi.testclient import TestClient

from demo_agents.mock_fintech_tools import reset_demo_db
from trustmesh.adapters.llm_proxy import set_relay_router_for_tests
from trustmesh.config import Settings
from trustmesh.db.supabase_client import reset_store_for_tests
from trustmesh.engines.confidence import (
    CalibrationParams,
    ConfidenceEngine,
    apply_platt_scaling,
    compute_logistic_risk,
)
from trustmesh.engines.evidence import compute_bidir_score
from trustmesh.engines.uncertainty import (
    compute_discrete_semantic_entropy,
    detect_input_ambiguity,
)
from trustmesh.main import create_app
from trustmesh.models import Decision, RiskTier, SignalVector
from trustmesh.relay.router import LLMRelayRouter


@pytest.fixture(autouse=True)
def clean_state():
    reset_demo_db()
    return reset_store_for_tests()


def test_discrete_semantic_entropy_bounds():
    h_unanimous, norm_u = compute_discrete_semantic_entropy([[0, 1, 2]], 3)
    assert h_unanimous == 0.0
    assert norm_u == 0.0

    h_split, norm_s = compute_discrete_semantic_entropy([[0, 1], [2]], 3)
    assert 0.0 < h_split < math.log(3)
    assert 0.0 < norm_s < 1.0

    h_max, norm_m = compute_discrete_semantic_entropy([[0], [1], [2]], 3)
    assert h_max == round(math.log(3), 4)
    assert norm_m == 1.0


def test_bidirectional_nli_defeats_relevance_trap():
    # High topical relevance (0.95) but low strict coverage (0.20) must score < 0.50
    score = compute_bidir_score(s_fwd=0.95, s_rev=0.20, alpha=0.65)
    assert score == round(0.65 * 0.20 + 0.35 * 0.95, 4)
    assert score < 0.50


def test_confidence_fusion_monotonicity_and_platt():
    engine = ConfidenceEngine(CalibrationParams())

    healthy = SignalVector(
        consistency=1.0, evidence_bidir=1.0, contradiction=0.0, ambiguity=0.0, trust_prior=0.5
    )
    conf_ok, dec_ok, reasons_ok = engine.score(signals=healthy, risk_tier=RiskTier.LOW)
    assert conf_ok.calibrated >= 0.72
    assert dec_ok == Decision.ALLOW
    assert reasons_ok == []

    contradicted = SignalVector(
        consistency=1.0, evidence_bidir=0.4, contradiction=0.95, ambiguity=0.0, trust_prior=0.5
    )
    conf_bad, dec_bad, reasons_bad = engine.score(signals=contradicted, risk_tier=RiskTier.HIGH)
    assert conf_bad.calibrated < 0.30
    assert dec_bad == Decision.ESCALATE_HUMAN
    assert any("contradiction" in r.lower() for r in reasons_bad)

    assert apply_platt_scaling(0.5, coef=1.5, intercept=0.0) == 0.5
    assert apply_platt_scaling(0.8, coef=1.5, intercept=0.2) > apply_platt_scaling(0.3, coef=1.5, intercept=0.2)


def test_input_ambiguity_detection():
    score, reasons = detect_input_ambiguity("Please cancel my recent order")
    assert score >= 0.75
    assert len(reasons) == 1

    clear_score, clear_reasons = detect_input_ambiguity("Check order #1042 status")
    assert clear_score == 0.0
    assert clear_reasons == []


def test_plug1_detects_contradiction_against_session_evidence():
    async def mock_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        sys_msg = str((body.get("messages") or [{}])[0].get("content", ""))

        # Verifier batched NLI call
        if "Bidirectional NLI fact-checker" in sys_msg:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {
                                        "claims": [
                                            {
                                                "claim": "Order #1042 is unopened",
                                                "s_fwd": 0.95,
                                                "s_rev": 0.05,
                                                "contradiction": 0.95,
                                                "reason": "Tool output shows unopened=false.",
                                            }
                                        ]
                                    }
                                ),
                            }
                        }
                    ]
                },
            )

        # Primary LLM produces a hallucinated inversion
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-contra-1",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Order #1042 is still unopened and costs $850.",
                        }
                    }
                ],
            },
        )

    settings = Settings(gemini_api_key="AQ.Fake", groq_api_key="gsk_Fake")
    set_relay_router_for_tests(
        LLMRelayRouter(settings=settings, transport=httpx.MockTransport(mock_handler))
    )
    app = create_app()
    client = TestClient(app)

    resp = client.post(
        "/v1/chat/completions",
        json={
            "model": "agent-primary",
            "messages": [
                {"role": "user", "content": "Check order #1042"},
                {
                    "role": "tool",
                    "name": "get_order",
                    "tool_call_id": "call_1",
                    "content": json.dumps({"order_id": "1042", "unopened": False, "amount": 850}),
                },
            ],
        },
    )
    assert resp.status_code == 200
    assert resp.headers["x-trustmesh-decision"] == Decision.REQUIRE_VERIFICATION.value
    assert float(resp.headers["x-trustmesh-confidence"]) < 0.45

    audit_rows = client.get("/audit").json()
    assert len(audit_rows) == 1
    assert audit_rows[0]["signals_json"]["contradiction"] == 0.95
    assert any("unopened=false" in r for r in audit_rows[0]["why_unsure"])


def test_plug1_k_sampling_semantic_entropy_and_ambiguity():
    sample_counter = {"n": 0}

    async def mock_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        sys_msg = str((body.get("messages") or [{}])[0].get("content", ""))

        if "semantic equivalence checker" in sys_msg:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps({"clusters": [[0], [1], [2]], "reason": "All 3 guessed different orders."}),
                            }
                        }
                    ]
                },
            )

        sample_counter["n"] += 1
        answers = [
            "Cancelling order #1042 now.",
            "Cancelling order #1089 now.",
            "Could not find which order to cancel.",
        ]
        idx = (sample_counter["n"] - 1) % 3
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": answers[idx]}}]},
        )

    settings = Settings(gemini_api_key="AQ.Fake", groq_api_key="gsk_Fake", k_samples=3)
    set_relay_router_for_tests(
        LLMRelayRouter(settings=settings, transport=httpx.MockTransport(mock_handler))
    )
    app = create_app()
    client = TestClient(app)

    resp = client.post(
        "/v1/chat/completions",
        json={
            "model": "agent-primary",
            "messages": [{"role": "user", "content": "Please cancel my recent order"}],
        },
    )
    assert resp.status_code == 200
    assert resp.headers["x-trustmesh-decision"] == Decision.ASK_CLARIFICATION.value

    audit_rows = client.get("/audit").json()
    signals = audit_rows[0]["signals_json"]
    assert signals["semantic_entropy"] == round(math.log(3), 4)
    assert signals["consistency"] == 0.0
    assert signals["ambiguity"] >= 0.75
