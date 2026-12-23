"""Mirror evaluate-path events into Neon TrustMeshStore tables (legacy schema)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from trustmesh.contracts.evaluate import EvaluateRequest, EvaluateResponse, PlannedTool
from trustmesh.db.supabase_client import get_store
from trustmesh.engines.audit import canonical_json, sha256_hex


def neon_store_connected() -> bool:
    try:
        store = get_store()
        if not getattr(store, "_pg_conninfo", None):
            return False
        with store._pg_connect() as conn:
            conn.execute("select 1")
        return True
    except Exception:
        return False


def mirror_ticket(
    *,
    ticket_id: str,
    session_id: str,
    agent_id: str,
    reason: str,
    confidence: float,
    why_unsure: List[str],
    tool: Optional[PlannedTool] = None,
) -> None:
    store = get_store()
    if not store._pg_conninfo:
        return
    existing = store.get_ticket(ticket_id)
    if existing:
        return
    try:
        import psycopg
        from psycopg.types.json import Jsonb

        with store._pg_connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.escalation_tickets (
                    id, session_id, agent_id, tool_name, arguments_json,
                    confidence, why_unsure, status, created_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,'PENDING',now())
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    ticket_id,
                    session_id,
                    agent_id,
                    tool.name if tool else "evaluate",
                    Jsonb(tool.arguments if tool else {}),
                    float(confidence),
                    Jsonb(why_unsure or [reason]),
                ),
            )
            conn.commit()
    except Exception:
        return


def mirror_ticket_resolve(
    ticket_id: str,
    *,
    decision: str,
    reviewer_id: str,
    reviewer_note: str = "",
    execution_result: Any = None,
) -> None:
    store = get_store()
    if not store._pg_conninfo:
        return
    status = decision if decision in {"APPROVED", "REJECTED", "PENDING"} else "REJECTED"
    try:
        store.resolve_ticket(
            ticket_id,
            status=status,
            reviewer_id=reviewer_id,
            reviewer_note=reviewer_note,
            execution_result=execution_result,
        )
    except Exception:
        return


def mirror_trust_memory(
    *,
    agent_id: str,
    tool_name: str,
    route: str,
    allowed: bool,
    calibrated: float,
) -> None:
    store = get_store()
    if not store._pg_conninfo:
        return
    success = 1.0 if allowed and route == "answer" else (0.25 if route in {"escalate", "clarify"} else 0.5)
    try:
        store.update_trust_memory(
            agent_id=agent_id,
            tool_name=tool_name or "evaluate",
            success=success,
            evaluator_confidence=calibrated,
        )
    except Exception:
        return


def mirror_audit_certificate(req: EvaluateRequest, response: EvaluateResponse) -> None:
    store = get_store()
    if not store._pg_conninfo:
        return
    try:
        import uuid

        from trustmesh.engines.audit import redact_secrets
        from trustmesh.models import utc_now_iso

        payload = redact_secrets(
            {
                "request": req.model_dump(mode="json"),
                "response": response.model_dump(mode="json"),
            }
        )
        redacted_hash = sha256_hex(canonical_json(payload))
        seq, prev = store.get_last_audit_hash()
        body = {
            "id": str(uuid.uuid4()),
            "seq_num": seq,
            "session_id": req.session_id,
            "agent_id": req.agent_id,
            "policy_id": "fintech_v1",
            "decision": response.route.value,
            "risk_tier": "HIGH" if response.route.value == "escalate" else "LOW",
            "calibrated_confidence": float(response.confidence.calibrated),
            "signals_json": response.signals.model_dump(),
            "why_unsure": response.why_unsure,
            "verification_actions": response.directive.verification_actions,
            "provider_used": "trustmesh",
            "redacted_payload_hash": redacted_hash,
            "prev_hash": prev,
            "created_at": utc_now_iso(),
        }
        body["record_hash"] = sha256_hex(canonical_json({k: v for k, v in body.items()}))
        store.append_audit_record(body)
    except Exception:
        return


def list_trust_memory_rows(limit: int = 100) -> List[Dict[str, Any]]:
    store = get_store()
    if not store._pg_conninfo:
        return []
    with store._pg_connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT agent_id, tool_name, domain, alpha, beta, decay_lambda,
                   reflexion_notes, updated_at,
                   CASE WHEN (alpha + beta) > 0 THEN alpha / (alpha + beta) ELSE 0.5 END AS prior
            FROM public.trust_memory
            ORDER BY updated_at DESC
            LIMIT %s
            """,
            (limit,),
        )
        rows = cur.fetchall()
    out = []
    for row in rows:
        item = dict(row)
        if item.get("updated_at") is not None and hasattr(item["updated_at"], "isoformat"):
            item["updated_at"] = item["updated_at"].isoformat()
        out.append(item)
    return out


def list_eval_runs(limit: int = 50) -> List[Dict[str, Any]]:
    store = get_store()
    if not store._pg_conninfo:
        return []
    with store._pg_connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id::text, run_name, mode, metrics_json, per_case_results, created_at
            FROM public.eval_runs
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (limit,),
        )
        rows = cur.fetchall()
    out = []
    for row in rows:
        item = dict(row)
        if item.get("created_at") is not None and hasattr(item["created_at"], "isoformat"):
            item["created_at"] = item["created_at"].isoformat()
        out.append(item)
    return out
