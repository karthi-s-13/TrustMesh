from fastapi.testclient import TestClient

from trustmesh.auth.store import reset_auth_store_for_tests
from trustmesh.client import TrustMesh
from trustmesh.main import create_app


def test_register_login_create_key_and_evaluate():
    reset_auth_store_for_tests()
    client = TestClient(create_app())
    reg = client.post(
        "/v1/auth/register",
        json={"email": "dev@example.com", "password": "password123"},
    )
    assert reg.status_code == 200
    token = reg.json()["token"]
    key_res = client.post(
        "/v1/keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"label": "ci"},
    )
    assert key_res.status_code == 200
    api_key = key_res.json()["key"]
    assert api_key.startswith("tm_")

    ev = client.post(
        "/v1/evaluate",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "session_id": "s1",
            "checkpoint": "before_model",
            "user_query": "What is your return window?",
        },
    )
    assert ev.status_code == 200
    assert "route" in ev.json()


def test_revoked_key_rejected():
    reset_auth_store_for_tests()
    client = TestClient(create_app())
    reg = client.post(
        "/v1/auth/register",
        json={"email": "rev@example.com", "password": "password123"},
    )
    token = reg.json()["token"]
    key_res = client.post(
        "/v1/keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"label": "tmp"},
    )
    api_key = key_res.json()["key"]
    kid = key_res.json()["id"]
    client.delete(f"/v1/keys/{kid}", headers={"Authorization": f"Bearer {token}"})
    ev = client.post(
        "/v1/evaluate",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "session_id": "s2",
            "checkpoint": "before_model",
            "user_query": "hello",
        },
    )
    assert ev.status_code == 401


def test_trustmesh_sdk_kwargs():
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("authorization", "").startswith("Bearer tm_")
        return httpx.Response(
            200,
            json={
                "confidence": {
                    "raw": 0.8,
                    "calibrated": 0.8,
                    "threshold_tau": 0.72,
                    "method": "logistic_platt",
                },
                "signals": {
                    "semantic_entropy": 0.0,
                    "consistency": 1.0,
                    "evidence_bidir": 1.0,
                    "contradiction": 0.0,
                    "ambiguity": 0.0,
                    "trust_prior": 0.5,
                    "inherited_uncertainty": 0.0,
                },
                "why_unsure": [],
                "route": "answer",
                "directive": {
                    "allow_tool": True,
                    "strip_tool_calls": False,
                    "replace_assistant_text": None,
                    "clarification_kind": None,
                    "target_specialist": None,
                    "ticket_id": None,
                    "verification_actions": [],
                },
                "trust_card_id": "cert_test",
                "propagated_uncertainty": 0.2,
            },
        )

    tm = TrustMesh(
        api_key="tm_testkey",
        base_url="http://test",
        transport=httpx.MockTransport(handler),
    )
    result = tm.evaluate(
        checkpoint="before_model",
        session_id="sdk1",
        user_query="What is your return window for electronics?",
    )
    assert result.route.value == "answer"
    tm.close()
