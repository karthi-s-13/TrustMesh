"""Stage H/I: tickets + action firewall."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trustmesh.main import create_app

client = TestClient(create_app())


def test_escalate_creates_ticket_and_resolve_rejects():
    res = client.post(
        "/v1/evaluate",
        json={
            "session_id": "tick1",
            "agent_id": "support_bot",
            "checkpoint": "before_tool",
            "user_query": "Refund $850 for order 1042",
            "planned_tools": [
                {
                    "name": "refund_payment",
                    "arguments": {"order_id": "1042", "amount": 850},
                }
            ],
            "evidence": [],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "escalate"
    ticket_id = body["directive"]["ticket_id"]
    assert ticket_id and ticket_id.startswith("TM-")

    listed = client.get("/v1/tickets")
    assert listed.status_code == 200
    assert any(t["ticket_id"] == ticket_id for t in listed.json())

    resolved = client.post(
        f"/v1/tickets/{ticket_id}/resolve",
        json={"decision": "REJECTED", "reviewer_id": "alice", "reviewer_note": "no"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "REJECTED"


def test_action_firewall_blocks_unverified_refund():
    res = client.post(
        "/v1/actions/execute",
        json={
            "session_id": "fw1",
            "user_query": "Refund $850 for order 1042",
            "tool_name": "refund_payment",
            "arguments": {"order_id": "1042", "amount": 850},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["allowed"] is False
    assert body["route"] == "escalate"
    assert body["decision_check"] == "reject"


def test_action_firewall_allows_small_refund_with_session_evidence():
    client.post(
        "/v1/evaluate",
        json={
            "session_id": "fw2",
            "checkpoint": "after_tool",
            "user_query": "lookup",
            "planned_tools": [{"name": "get_order", "arguments": {"order_id": "1042"}}],
            "evidence": [
                {
                    "tool": "get_order",
                    "arguments": {"order_id": "1042"},
                    "result": {"order_id": "1042", "status": "delivered"},
                }
            ],
        },
    )
    res = client.post(
        "/v1/actions/execute",
        json={
            "session_id": "fw2",
            "user_query": "Refund $40 for order 1042",
            "tool_name": "refund_payment",
            "arguments": {"order_id": "1042", "amount": 40},
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["allowed"] is True
    assert body["result"] is not None
