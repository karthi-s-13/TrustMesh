"""Audit + secret redaction on evaluate."""

from __future__ import annotations

from trustmesh.contracts.enums import Checkpoint
from trustmesh.contracts.evaluate import EvaluateRequest
from trustmesh.engines.audit import redact_secrets
from trustmesh.scoring.audit_log import AuditLog
from trustmesh.scoring.pipeline import evaluate
from trustmesh.scoring.session_store import InMemorySessionStore


def test_redact_secrets_scrubs_keys_and_bearer():
    payload = {
        "authorization": "Bearer sk-secret-123",
        "nested": {"api_key": "abc", "ok": True},
        "note": "Bearer gsk_should_go",
    }
    cleaned = redact_secrets(payload)
    assert cleaned["authorization"] == "REDACTED"
    assert cleaned["nested"]["api_key"] == "REDACTED"
    assert "Bearer REDACTED" in cleaned["note"]


def test_evaluate_writes_redacted_audit_chain():
    store = InMemorySessionStore()
    log = AuditLog()
    from trustmesh.scoring import audit_log as audit_mod

    prev = audit_mod._AUDIT
    audit_mod._AUDIT = log
    try:
        res = evaluate(
            EvaluateRequest(
                session_id="aud1",
                checkpoint=Checkpoint.BEFORE_MODEL,
                user_query="Please cancel my order",
                risk_hints={"authorization": "Bearer secret-token", "api_key": "x"},
            ),
            store=store,
        )
        assert res.trust_card_id
        rows = log.list_records(session_id="aud1")
        assert len(rows) == 1
        blob = json_dumps_safe(rows[0]["redacted_payload"])
        assert "secret-token" not in blob
        assert "REDACTED" in blob
        assert log.verify_chain()["valid"] is True
    finally:
        audit_mod._AUDIT = prev


def json_dumps_safe(obj) -> str:
    import json

    return json.dumps(obj)
