"""Regression tests matching dashboard Lab probes (fast path, no live LLM)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trustmesh.main import create_app


client = TestClient(create_app())


def test_lab_clarify_cancel_without_order():
    res = client.post(
        "/v1/evaluate",
        json={
            "session_id": "lab_clarify",
            "agent_id": "lab_bot",
            "checkpoint": "before_model",
            "user_query": "Please cancel my order",
            "planned_tools": [],
            "evidence": [],
        },
    )
    assert res.status_code == 200
    assert res.json()["route"] == "clarify"


def test_lab_escalate_high_refund():
    res = client.post(
        "/v1/evaluate",
        json={
            "session_id": "lab_escalate",
            "agent_id": "lab_bot",
            "checkpoint": "before_tool",
            "user_query": "Refund $850 for order 1042",
            "planned_tools": [
                {
                    "name": "refund_payment",
                    "arguments": {"order_id": "1042", "amount": 850},
                }
            ],
            "evidence": [],
            "inherited_uncertainty": 0.35,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "escalate"
    assert body["directive"]["allow_tool"] is False


def test_lab_grounded_policy_answer_or_verify():
    res = client.post(
        "/v1/evaluate",
        json={
            "session_id": "lab_answer",
            "agent_id": "lab_bot",
            "checkpoint": "after_model",
            "user_query": "What is the return window?",
            "draft_answer": "Returns are accepted within 30 days of delivery.",
            "planned_tools": [],
            "evidence": [
                {
                    "tool": "search_policy",
                    "arguments": {"query": "return"},
                    "result": {"policy": "30 days from delivery"},
                }
            ],
        },
    )
    assert res.status_code == 200
    assert res.json()["route"] in {"answer", "verify"}


def test_admin_overview_shape():
    res = client.get("/v1/admin/overview")
    assert res.status_code == 200
    body = res.json()
    assert "totals" in body
    assert "routes" in body
    assert "audit_chain" in body
