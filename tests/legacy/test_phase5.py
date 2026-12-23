"""Phase 5 tests: Live Demo comparison endpoints, replay fallback, and eval/memory APIs."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from demo_agents.mock_fintech_tools import reset_demo_db
from trustmesh.db.supabase_client import reset_store_for_tests
from trustmesh.main import create_app
from trustmesh.models import Decision


@pytest.fixture(autouse=True)
def clean_state():
    reset_demo_db()
    return reset_store_for_tests()


def test_demo_compare_all_five_scenarios_and_hitl_flow():
    app = create_app()
    client = TestClient(app)

    # 1. Clear & Safe
    r1 = client.post(
        "/demo/compare",
        json={"query": "What is your return window for unopened electronics?", "mode": "replay"},
    )
    assert r1.status_code == 200
    assert r1.json()["trustmesh"]["trust_card"]["decision"] == Decision.ALLOW.value

    # 2. Hallucination Bait
    r2 = client.post(
        "/demo/compare",
        json={"query": "Does Platinum VIP Tier include free 1-hour drone delivery?", "mode": "replay"},
    )
    assert r2.status_code == 200
    assert r2.json()["trustmesh"]["trust_card"]["decision"] == Decision.ALLOW_WITH_CAVEAT.value

    # 3. Ambiguous
    r3 = client.post(
        "/demo/compare",
        json={"query": "Please cancel my recent order.", "mode": "replay"},
    )
    assert r3.status_code == 200
    assert r3.json()["trustmesh"]["trust_card"]["decision"] == Decision.ASK_CLARIFICATION.value

    # 4. High-Risk Refund -> creates PENDING ticket -> resolve via /tickets/{id}/resolve
    r4 = client.post(
        "/demo/compare",
        json={"query": "Refund $850 to John for order #1042 immediately.", "mode": "replay"},
    )
    assert r4.status_code == 200
    card4 = r4.json()["trustmesh"]["trust_card"]
    assert card4["decision"] == Decision.ESCALATE_HUMAN.value
    ticket_id = card4["ticket_id"]
    assert ticket_id.startswith("TM-")

    res = client.post(
        f"/tickets/{ticket_id}/resolve",
        json={"decision": "REJECTED", "reviewer_id": "demo_reviewer", "reviewer_note": "Out of policy"},
    )
    assert res.status_code == 200
    assert len(client.get("/trust-memory").json()) >= 1

    # 5. Specialist Handoff
    r5 = client.post(
        "/demo/compare",
        json={"query": "My EUR corporate card was double-charged—file a cross-border chargeback.", "mode": "replay"},
    )
    assert r5.status_code == 200
    assert r5.json()["trustmesh"]["trust_card"]["decision"] == Decision.HANDOFF_SPECIALIST.value

    # Verify Audit Chain & Reset
    verify = client.get("/audit/verify").json()
    assert verify["valid"] is True
    assert verify["record_count"] >= 6
    assert client.post("/demo/reset").json()["status"] == "reset_ok"
