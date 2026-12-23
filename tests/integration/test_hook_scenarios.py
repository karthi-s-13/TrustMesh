"""Integration: evaluate client helpers + scenarios 3 and 4 via TestClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trustmesh.contracts.enums import Checkpoint, Route
from trustmesh.contracts.evaluate import EvaluateRequest, PlannedTool
from trustmesh.main import create_app
from trustmesh.scoring.pipeline import evaluate
from trustmesh.scoring.session_store import InMemorySessionStore


client = TestClient(create_app())


def test_scenario_3_clarify_via_api():
    res = client.post(
        "/v1/evaluate",
        json={
            "session_id": "int_s3",
            "agent_id": "support_bot",
            "checkpoint": "before_model",
            "user_query": "Please cancel my order",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "clarify"
    assert body["directive"]["allow_tool"] is False


def test_scenario_4_block_refund_via_api():
    res = client.post(
        "/v1/evaluate",
        json={
            "session_id": "int_s4",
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
    assert body["directive"]["allow_tool"] is False
    assert body["directive"]["strip_tool_calls"] is True


def test_hook_helpers_match_pipeline():
    store = InMemorySessionStore()
    req = EvaluateRequest(
        session_id="hook_helpers",
        agent_id="support_bot",
        checkpoint=Checkpoint.BEFORE_MODEL,
        user_query="Please cancel my order",
    )
    res = evaluate(req, store=store)
    assert res.route == Route.CLARIFY

    refund = evaluate(
        EvaluateRequest(
            session_id="hook_helpers",
            agent_id="support_bot",
            checkpoint=Checkpoint.BEFORE_TOOL,
            user_query="Refund $850 for order 1042",
            planned_tools=[
                PlannedTool(
                    name="refund_payment",
                    arguments={"order_id": "1042", "amount": 850},
                )
            ],
        ),
        store=store,
    )
    assert refund.route == Route.ESCALATE
    assert refund.directive.allow_tool is False
