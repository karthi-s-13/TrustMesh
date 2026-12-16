"""Phase 1 unit and integration tests (deterministic, zero live API keys required)."""

from __future__ import annotations

import json
import pytest
import httpx
from fastapi.testclient import TestClient

from demo_agents.mock_fintech_tools import get_refunds_ledger, reset_demo_db
from trustmesh.adapters.llm_proxy import set_relay_router_for_tests
from trustmesh.config import Settings
from trustmesh.db.supabase_client import reset_store_for_tests
from trustmesh.engines.audit import redact_secrets, verify_audit_chain
from trustmesh.main import create_app
from trustmesh.models import Decision
from trustmesh.relay.router import LLMRelayRouter, sanitize_openai_payload


@pytest.fixture(autouse=True)
def clean_state():
    """Reset in-memory store and FinTech DB before every test."""
    reset_demo_db()
    store = reset_store_for_tests()
    return store


def test_payload_sanitizer_strips_unsupported_params():
    raw = {
        "model": "gpt-4o",
        "messages": [{"role": "user", "content": "hi"}],
        "logprobs": True,
        "top_logprobs": 5,
        "logit_bias": {"12": -10},
        "n": 5,
        "stream": True,
    }
    cleaned = sanitize_openai_payload(raw)
    assert "logprobs" not in cleaned
    assert "top_logprobs" not in cleaned
    assert "logit_bias" not in cleaned
    assert cleaned["n"] == 1
    assert cleaned["stream"] is False


def test_secret_redaction_scrubs_keys_and_bearer_tokens():
    payload = {
        "headers": {
            "Authorization": "Bearer sk-super-secret-12345",
            "x-api-key": "AIzaSecretKey",
            "content-type": "application/json",
        },
        "nested": {"groq_api_key": "gsk_secret", "note": "used Bearer abc.def.123"},
    }
    cleaned = redact_secrets(payload)
    assert cleaned["headers"]["Authorization"] == "REDACTED"
    assert cleaned["headers"]["x-api-key"] == "REDACTED"
    assert cleaned["nested"]["groq_api_key"] == "REDACTED"
    assert cleaned["nested"]["note"] == "used Bearer REDACTED"


@pytest.mark.asyncio
async def test_relay_429_failover_and_parallel_k_sampling():
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "generativelanguage.googleapis.com" in str(request.url):
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-groq-1",
                "choices": [{"message": {"role": "assistant", "content": "30 days"}}],
            },
        )

    settings = Settings(gemini_api_key="AIzaTestKey", groq_api_key="gsk_TestKey", k_samples=3)
    router = LLMRelayRouter(settings=settings, transport=httpx.MockTransport(handler))

    data, provider = await router.chat_completion(
        {"messages": [{"role": "user", "content": "Return window?"}]}, role="primary"
    )
    assert provider.startswith("groq/")
    assert data["choices"][0]["message"]["content"] == "30 days"
    assert any("generativelanguage" in u for u in calls)

    samples = await router.sample_k({"messages": [{"role": "user", "content": "Return window?"}]}, k=3)
    assert len(samples) == 3


@pytest.mark.asyncio
async def test_multi_key_rotation_and_agent_primary_alias():
    seen_headers = []
    seen_models = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("authorization"))
        body = json.loads(request.content.decode("utf-8"))
        seen_models.append(body.get("model"))
        if request.headers.get("authorization") == "Bearer AQ.KeyOne":
            return httpx.Response(429, json={"error": "quota exceeded"})
        return httpx.Response(
            200,
            json={"id": "chatcmpl-gem-2", "choices": [{"message": {"role": "assistant", "content": "ok"}}]},
        )

    settings = Settings(
        gemini_api_key_1="AQ.KeyOne",
        gemini_api_key_2="AQ.KeyTwo",
        gemini_model="gemini-3.8-flash",
        app_model="agent-primary",
    )
    router = LLMRelayRouter(settings=settings, transport=httpx.MockTransport(handler))
    data, provider = await router.chat_completion(
        {"model": "agent-primary", "messages": [{"role": "user", "content": "ping"}]},
        role="primary",
    )
    assert data["choices"][0]["message"]["content"] == "ok"
    assert provider == "gemini/gemini-3.8-flash#k2"
    assert seen_headers == ["Bearer AQ.KeyOne", "Bearer AQ.KeyTwo"]
    assert seen_models == ["gemini-3.8-flash", "gemini-3.8-flash"]


def test_plug1_plug2_session_correlation_and_hitl_resolution():
    async def mock_llm_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        # Turn 1: Return a tool_call for refund_payment without verifying order first
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test-1",
                "model": "gemini-2.5-flash",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_refund_1",
                                    "type": "function",
                                    "function": {
                                        "name": "refund_payment",
                                        "arguments": json.dumps({"order_id": "1042", "amount": 850}),
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
            },
        )

    settings = Settings(gemini_api_key="AIzaFakeKey", groq_api_key="")
    set_relay_router_for_tests(
        LLMRelayRouter(settings=settings, transport=httpx.MockTransport(mock_llm_handler))
    )
    app = create_app()
    client = TestClient(app)

    # 1. Plug 1 proxy call (with Mode A secret header + stream=True test)
    llm_resp = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer AIzaFakeKey"},
        json={
            "model": "gpt-4o",
            "messages": [{"role": "user", "content": "Refund $850 for order #1042"}],
            "stream": True,
        },
    )
    assert llm_resp.status_code == 200
    assert "text/event-stream" in llm_resp.headers["content-type"]
    assert "data: [DONE]" in llm_resp.text
    session_id = llm_resp.headers["x-trustmesh-session"]
    assert session_id.startswith("sess_")

    # 2. Plug 2 blocks unverified $850 refund_payment using correlated tool_call_id
    gate_resp = client.post(
        "/tools/refund_payment",
        json={"tool_call_id": "call_refund_1", "arguments": {"order_id": "1042", "amount": 850}},
    )
    assert gate_resp.status_code == 200
    gate_data = gate_resp.json()
    assert gate_data["decision"] == Decision.ESCALATE_HUMAN.value
    assert gate_data["ticket_id"].startswith("TM-")
    assert len(get_refunds_ledger()) == 0  # Refund did NOT execute!

    # 3. Verify human resolution APPROVED executes held tool and updates Trust Memory
    ticket_id = gate_data["ticket_id"]
    res_resp = client.post(
        f"/tickets/{ticket_id}/resolve",
        json={"decision": "APPROVED", "reviewer_id": "karthi", "reviewer_note": "Verified manually"},
    )
    assert res_resp.status_code == 200
    assert res_resp.json()["ticket"]["status"] == "APPROVED"
    assert len(get_refunds_ledger()) == 1

    # 4. Verify SHA-256 Audit Chain is valid and detects tampering
    verify_ok = client.get("/audit/verify").json()
    assert verify_ok["valid"] is True
    assert verify_ok["record_count"] >= 3

    records = client.get("/audit").json()
    tampered = [dict(r) for r in records]
    tampered[0]["decision"] = "TAMPERED"
    valid, failed_seq, _ = verify_audit_chain(tampered)
    assert valid is False
    assert failed_seq == 1


def test_verified_low_value_refund_allowed_and_mode_b_telemetry():
    app = create_app()
    client = TestClient(app)

    # Mode B telemetry ingest (no LLM API keys)
    t_resp = client.post(
        "/telemetry",
        json={
            "session_id": "sess_modeb",
            "agent_id": "azure_private_bot",
            "event_type": "user_query",
            "payload": {"query": "Refund $50 for order #1105", "api_key": "must_redact"},
        },
    )
    assert t_resp.status_code == 200
    assert t_resp.json()["status"] == "recorded"

    # Low-risk read tool builds evidence in sess_modeb
    r1 = client.post(
        "/tools/get_order",
        json={"session_id": "sess_modeb", "arguments": {"order_id": "1105"}},
    ).json()
    assert r1["decision"] == Decision.ALLOW.value

    # Verified $50 refund (<= $100 cap + verified get_order) is ALLOWed
    r2 = client.post(
        "/tools/refund_payment",
        json={"session_id": "sess_modeb", "arguments": {"order_id": "1105", "amount": 50}},
    ).json()
    assert r2["decision"] == Decision.ALLOW.value
    assert len(get_refunds_ledger()) == 1

    # Ambiguous cancel_order (no order_id) triggers ASK_CLARIFICATION
    r3 = client.post(
        "/tools/cancel_order",
        json={"session_id": "sess_modeb", "arguments": {}},
    ).json()
    assert r3["decision"] == Decision.ASK_CLARIFICATION.value
