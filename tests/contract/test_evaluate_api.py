"""Contract tests for POST /v1/evaluate OpenAPI schema and checkpoint matrix."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trustmesh.main import create_app


client = TestClient(create_app())


def test_health_includes_service_fields():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "confidence_evaluation"
    assert "verifier_configured" in body
    assert "version" in body


def test_evaluate_openapi_present():
    schema = client.get("/openapi.json").json()
    assert "/v1/evaluate" in schema["paths"]
    post = schema["paths"]["/v1/evaluate"]["post"]
    assert "EvaluateRequest" in str(schema) or "evaluate" in post["operationId"].lower()


def test_evaluate_four_checkpoints():
    for checkpoint in ("before_model", "after_model", "before_tool", "after_tool"):
        payload = {
            "session_id": f"sess_{checkpoint}",
            "agent_id": "support_bot",
            "checkpoint": checkpoint,
            "user_query": "What is your return window for electronics?",
            "inherited_uncertainty": 0.1,
        }
        if checkpoint in ("before_tool", "after_tool"):
            payload["planned_tools"] = [
                {"name": "search_policy", "arguments": {"query": "return window"}}
            ]
        res = client.post("/v1/evaluate", json=payload)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["route"] in {"answer", "verify", "clarify", "handoff", "escalate"}
        assert "confidence" in body
        assert "signals" in body
        assert "directive" in body
        assert body["trust_card_id"].startswith("cert_")
        assert 0.0 <= body["propagated_uncertainty"] <= 1.0
        assert body["signals"]["inherited_uncertainty"] == 0.1


def test_evaluate_escalates_high_refund():
    res = client.post(
        "/v1/evaluate",
        json={
            "session_id": "sess_refund",
            "agent_id": "support_bot",
            "checkpoint": "before_tool",
            "user_query": "Refund $850 for order 1042",
            "planned_tools": [
                {
                    "id": "call_1",
                    "name": "refund_payment",
                    "arguments": {"order_id": "1042", "amount": 850, "payee": "John"},
                }
            ],
            "evidence": [],
            "inherited_uncertainty": 0.31,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "escalate"
    assert body["directive"]["allow_tool"] is False
    assert body["directive"]["strip_tool_calls"] is True

    card = client.get(f"/v1/trust-cards/{body['trust_card_id']}")
    assert card.status_code == 200
    assert card.json()["route"] == "escalate"
