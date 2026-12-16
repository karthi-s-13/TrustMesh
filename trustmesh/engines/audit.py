"""Tamper-evident SHA-256 hash-chained Audit Engine with strict secret redaction."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from trustmesh.db.supabase_client import TrustMeshStore
from trustmesh.models import (
    AuditMetadata,
    ConfidenceBreakdown,
    Decision,
    RiskTier,
    SignalVector,
    TrustCard,
    utc_now_iso,
)

SENSITIVE_KEYS = {
    "authorization",
    "x-api-key",
    "api-key",
    "api_key",
    "apikey",
    "secret",
    "password",
    "access_token",
    "gemini_api_key",
    "groq_api_key",
}
BEARER_PATTERN = re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]+", re.IGNORECASE)


def canonical_json(data: Any) -> str:
    """Serialize data deterministically (RFC-8785 style sorted compact JSON)."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_hex(value: str) -> str:
    """Return lowercase SHA-256 hex digest."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def redact_secrets(obj: Any) -> Any:
    """Recursively scrub API keys, auth headers, and Bearer tokens before audit hashing."""
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if str(k).lower() in SENSITIVE_KEYS:
                cleaned[k] = "REDACTED"
            else:
                cleaned[k] = redact_secrets(v)
        return cleaned
    if isinstance(obj, list):
        return [redact_secrets(item) for item in obj]
    if isinstance(obj, str):
        return BEARER_PATTERN.sub("Bearer REDACTED", obj)
    return obj


def _hash_body_for_chain(record: Dict[str, Any]) -> Dict[str, Any]:
    """Extract canonical record fields included in the SHA-256 chain link."""
    return {
        "seq_num": record["seq_num"],
        "session_id": record["session_id"],
        "agent_id": record["agent_id"],
        "policy_id": record["policy_id"],
        "decision": record["decision"],
        "risk_tier": record["risk_tier"],
        "calibrated_confidence": record["calibrated_confidence"],
        "signals_json": record["signals_json"],
        "why_unsure": record["why_unsure"],
        "verification_actions": record["verification_actions"],
        "provider_used": record["provider_used"],
        "redacted_payload_hash": record["redacted_payload_hash"],
        "created_at": record["created_at"],
    }


def verify_audit_chain(records: List[Dict[str, Any]]) -> Tuple[bool, Optional[int], str]:
    """Verify sequential SHA-256 hash chain integrity across all audit certificates."""
    expected_prev = "0" * 64
    for rec in sorted(records, key=lambda r: int(r["seq_num"])):
        if rec["prev_hash"] != expected_prev:
            return False, int(rec["seq_num"]), f"prev_hash mismatch at seq_num={rec['seq_num']}"
        recomputed = sha256_hex(f"{expected_prev}{canonical_json(_hash_body_for_chain(rec))}")
        if rec["record_hash"] != recomputed:
            return False, int(rec["seq_num"]), f"record_hash tampered at seq_num={rec['seq_num']}"
        expected_prev = rec["record_hash"]
    return True, None, f"VALID ({len(records)} records verified)"


class AuditEngine:
    """Builds Proof-Carrying Decision Certificates and persists them to the hash chain."""

    def __init__(self, store: TrustMeshStore) -> None:
        self._store = store

    def record_decision(
        self,
        *,
        session_id: str,
        agent_id: str,
        decision: Decision,
        risk_tier: RiskTier,
        confidence: ConfidenceBreakdown,
        signals: SignalVector,
        why_unsure: List[str],
        verification_actions: List[str],
        raw_payload: Any,
        provider_used: str = "trustmesh/policy",
        policy_id: str = "fintech_v1",
        clarification_kind: Optional[str] = None,
        target_specialist: Optional[str] = None,
        ticket_id: Optional[str] = None,
    ) -> TrustCard:
        """Redact secrets, hash payload, append hash-chained record, and return TrustCard."""
        seq_num, prev_hash = self._store.get_last_audit_hash()
        redacted = redact_secrets(raw_payload)
        redacted_payload_hash = sha256_hex(canonical_json(redacted))

        record: Dict[str, Any] = {
            "id": str(uuid.uuid4()),
            "seq_num": seq_num,
            "session_id": session_id,
            "agent_id": agent_id,
            "policy_id": policy_id,
            "decision": decision.value,
            "risk_tier": risk_tier.value,
            "calibrated_confidence": round(confidence.calibrated, 4),
            "signals_json": signals.model_dump(),
            "why_unsure": why_unsure,
            "verification_actions": verification_actions,
            "provider_used": provider_used,
            "redacted_payload_hash": redacted_payload_hash,
            "prev_hash": prev_hash,
            "created_at": utc_now_iso(),
        }
        record["record_hash"] = sha256_hex(
            f"{prev_hash}{canonical_json(_hash_body_for_chain(record))}"
        )
        saved = self._store.append_audit_record(record)

        return TrustCard(
            certificate_id=f"cert_{str(saved['id'])[:8]}",
            session_id=session_id,
            decision=decision,
            risk_tier=risk_tier,
            confidence=confidence,
            signals=signals,
            why_unsure=why_unsure,
            verification_actions=verification_actions,
            clarification_kind=clarification_kind,  # type: ignore[arg-type]
            target_specialist=target_specialist,
            ticket_id=ticket_id,
            audit=AuditMetadata(
                prev_hash=prev_hash,
                record_hash=record["record_hash"],
                provider_used=provider_used,
            ),
        )
