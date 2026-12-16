"""Per-evaluate audit trail with secret redaction (spec §9.2 / §10)."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from trustmesh.engines.audit import redact_secrets
from trustmesh.contracts.evaluate import EvaluateRequest, EvaluateResponse


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[Dict[str, Any]] = []
        self._prev_hash = "0" * 64

    def _store(self):
        try:
            from trustmesh.config import get_settings
            from trustmesh.scoring.session_store import get_session_store

            if get_settings().use_in_memory_store:
                return None
            store = get_session_store()
            if hasattr(store, "allocate_audit_seq"):
                return store
        except Exception:
            return None
        return None

    def record(
        self,
        *,
        req: EvaluateRequest,
        response: EvaluateResponse,
        extra_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        payload = redact_secrets(
            {
                "request": req.model_dump(mode="json"),
                "response": response.model_dump(mode="json"),
                **(extra_payload or {}),
            }
        )
        store = self._store()
        created = _utc_now()
        with self._lock:
            if store is not None:
                prev = store.last_audit_hash()
                seq = store.allocate_audit_seq(req.session_id, created)
            else:
                prev = self._prev_hash
                seq = len(self._records) + 1
            body = {
                "seq_num": seq,
                "session_id": req.session_id,
                "agent_id": req.agent_id,
                "checkpoint": req.checkpoint.value,
                "route": response.route.value,
                "trust_card_id": response.trust_card_id,
                "calibrated_confidence": response.confidence.calibrated,
                "signals": response.signals.model_dump(),
                "why_unsure": response.why_unsure,
                "redacted_payload": payload,
                "redacted_payload_hash": _sha256(_canonical(payload)),
                "prev_hash": prev,
                "created_at": created,
            }
            record_hash = _sha256(_canonical(body))
            body["record_hash"] = record_hash
            if store is not None:
                store.save_audit(body)
            else:
                self._prev_hash = record_hash
                self._records.append(body)
            return dict(body)

    def list_records(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        store = self._store()
        if store is not None:
            return store.list_audit(session_id=session_id)
        with self._lock:
            rows = [dict(r) for r in self._records]
        if session_id:
            rows = [r for r in rows if r.get("session_id") == session_id]
        return rows

    def verify_chain(self) -> Dict[str, Any]:
        rows = self.list_records()
        prev = "0" * 64
        for row in rows:
            if row.get("prev_hash") != prev:
                return {"valid": False, "failed_seq": row.get("seq_num"), "message": "prev_hash mismatch"}
            check = {k: v for k, v in row.items() if k != "record_hash"}
            expected = _sha256(_canonical(check))
            if expected != row.get("record_hash"):
                return {"valid": False, "failed_seq": row.get("seq_num"), "message": "record_hash mismatch"}
            prev = row["record_hash"]
        return {"valid": True, "record_count": len(rows), "message": "ok"}


_AUDIT = AuditLog()


def get_audit_log() -> AuditLog:
    return _AUDIT
