"""Postgres-backed persistence for evidence, Trust Cards, tickets, priors, audit (Neon)."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from trustmesh.contracts.evaluate import EvaluateRequest, EvaluateResponse, EvidenceItem, PlannedTool

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore
    dict_row = None  # type: ignore


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tm_evidence (
  id BIGSERIAL PRIMARY KEY,
  session_id TEXT NOT NULL,
  tool TEXT NOT NULL,
  arguments_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  result_json JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tm_evidence_session ON tm_evidence (session_id);

CREATE TABLE IF NOT EXISTS tm_trust_cards (
  trust_card_id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  payload_json JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tm_trust_cards_session ON tm_trust_cards (session_id);

CREATE TABLE IF NOT EXISTS tm_tickets (
  ticket_id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  payload_json JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tm_tickets_status ON tm_tickets (status);

CREATE TABLE IF NOT EXISTS tm_priors (
  agent_id TEXT PRIMARY KEY,
  success DOUBLE PRECISION NOT NULL,
  total DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS tm_audit (
  seq_num BIGSERIAL PRIMARY KEY,
  session_id TEXT NOT NULL,
  payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  record_hash TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tm_audit_session ON tm_audit (session_id);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_pg_uri(uri: str) -> str:
    parsed = urlparse(uri)
    if not parsed.query:
        return uri
    kept = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() != "pgbouncer"]
    return urlunparse(parsed._replace(query=urlencode(kept)))


class PostgresSessionStore:
    def __init__(self, dsn: str) -> None:
        if psycopg is None:
            raise RuntimeError("psycopg is required for PostgresSessionStore")
        self._dsn = _sanitize_pg_uri(dsn)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self):
        return psycopg.connect(
            self._dsn,
            row_factory=dict_row,
            prepare_threshold=None,
            connect_timeout=5,
        )

    def _init_db(self) -> None:
        statements = [s.strip() for s in SCHEMA_SQL.split(";") if s.strip()]
        with self._lock, self._connect() as conn:
            for stmt in statements:
                conn.execute(stmt)
            conn.commit()

    def merge_request_evidence(self, req: EvaluateRequest) -> EvaluateRequest:
        prior = self._list_evidence(req.session_id)
        if not prior:
            return req
        combined = list(prior)
        existing = {(e.tool, str(sorted((e.arguments or {}).items()))) for e in prior}
        for item in req.evidence:
            key = (item.tool, str(sorted((item.arguments or {}).items())))
            if key not in existing:
                combined.append(item)
                existing.add(key)
        return req.model_copy(update={"evidence": combined})

    def _list_evidence(self, session_id: str) -> List[EvidenceItem]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT tool, arguments_json, result_json FROM tm_evidence WHERE session_id=%s ORDER BY id",
                (session_id,),
            ).fetchall()
        out: List[EvidenceItem] = []
        for r in rows:
            out.append(
                EvidenceItem(
                    tool=r["tool"],
                    arguments=r["arguments_json"] or {},
                    result=r["result_json"],
                )
            )
        return out

    def remember_evidence(self, session_id: str, items: List[EvidenceItem]) -> None:
        if not items:
            return
        existing = {(e.tool, str(sorted((e.arguments or {}).items()))) for e in self._list_evidence(session_id)}
        with self._lock, self._connect() as conn:
            for item in items:
                key = (item.tool, str(sorted((item.arguments or {}).items())))
                if key in existing:
                    continue
                conn.execute(
                    "INSERT INTO tm_evidence(session_id, tool, arguments_json, result_json) VALUES (%s,%s,%s::jsonb,%s::jsonb)",
                    (
                        session_id,
                        item.tool,
                        json.dumps(item.arguments or {}, default=str),
                        json.dumps(item.result, default=str) if item.result is not None else None,
                    ),
                )
                existing.add(key)
            conn.commit()

    def remember_after_tool(self, req: EvaluateRequest) -> None:
        if not req.planned_tools:
            return
        tool = req.planned_tools[0]
        result = req.evidence[-1].result if req.evidence else None
        self.remember_evidence(
            req.session_id,
            [EvidenceItem(tool=tool.name, arguments=tool.arguments, result=result)],
        )

    def save_trust_card(
        self,
        *,
        trust_card_id: str,
        req: EvaluateRequest,
        response: EvaluateResponse,
    ) -> None:
        payload = {
            "trust_card_id": trust_card_id,
            "session_id": req.session_id,
            "agent_id": req.agent_id,
            "checkpoint": req.checkpoint.value,
            "route": response.route.value,
            "confidence": response.confidence.model_dump(),
            "signals": response.signals.model_dump(),
            "why_unsure": response.why_unsure,
            "directive": response.directive.model_dump(),
            "propagated_uncertainty": response.propagated_uncertainty,
            "created_at": _utc_now(),
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tm_trust_cards(trust_card_id, session_id, payload_json)
                VALUES (%s,%s,%s::jsonb)
                ON CONFLICT (trust_card_id) DO UPDATE
                SET session_id=EXCLUDED.session_id, payload_json=EXCLUDED.payload_json
                """,
                (trust_card_id, req.session_id, json.dumps(payload, default=str)),
            )
            conn.commit()

    def get_trust_card(self, trust_card_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM tm_trust_cards WHERE trust_card_id=%s",
                (trust_card_id,),
            ).fetchone()
        return dict(row["payload_json"]) if row else None

    def list_trust_cards(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT payload_json FROM tm_trust_cards WHERE session_id=%s ORDER BY created_at DESC",
                    (session_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM tm_trust_cards ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r["payload_json"]) for r in rows]

    def create_ticket(
        self,
        *,
        session_id: str,
        agent_id: str,
        reason: str,
        tool: Optional[PlannedTool] = None,
        trust_card_id: Optional[str] = None,
        user_query: str = "",
    ) -> str:
        ticket_id = f"TM-{uuid.uuid4().hex[:6].upper()}"
        payload = {
            "ticket_id": ticket_id,
            "session_id": session_id,
            "agent_id": agent_id,
            "status": "PENDING",
            "reason": reason,
            "user_query": user_query,
            "tool_name": tool.name if tool else None,
            "arguments": tool.arguments if tool else {},
            "trust_card_id": trust_card_id,
            "created_at": _utc_now(),
            "resolved_at": None,
            "reviewer_id": None,
            "reviewer_note": None,
            "decision": None,
            "execution_result": None,
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO tm_tickets(ticket_id, status, payload_json) VALUES (%s,%s,%s::jsonb)",
                (ticket_id, "PENDING", json.dumps(payload, default=str)),
            )
            conn.commit()
        return ticket_id

    def list_tickets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT payload_json FROM tm_tickets WHERE status=%s ORDER BY created_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM tm_tickets ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r["payload_json"]) for r in rows]

    def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM tm_tickets WHERE ticket_id=%s",
                (ticket_id,),
            ).fetchone()
        return dict(row["payload_json"]) if row else None

    def attach_trust_card(self, ticket_id: str, trust_card_id: str) -> None:
        ticket = self.get_ticket(ticket_id)
        if not ticket:
            return
        ticket["trust_card_id"] = trust_card_id
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE tm_tickets SET payload_json=%s::jsonb WHERE ticket_id=%s",
                (json.dumps(ticket, default=str), ticket_id),
            )
            conn.commit()

    def resolve_ticket(
        self,
        ticket_id: str,
        *,
        decision: str,
        reviewer_id: str,
        reviewer_note: str = "",
        execution_result: Any = None,
    ) -> Optional[Dict[str, Any]]:
        ticket = self.get_ticket(ticket_id)
        if ticket is None:
            return None
        if ticket.get("status") != "PENDING":
            return ticket
        ticket["status"] = decision
        ticket["decision"] = decision
        ticket["reviewer_id"] = reviewer_id
        ticket["reviewer_note"] = reviewer_note
        ticket["execution_result"] = execution_result
        ticket["resolved_at"] = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE tm_tickets SET payload_json=%s::jsonb, status=%s WHERE ticket_id=%s",
                (json.dumps(ticket, default=str), decision, ticket_id),
            )
            conn.commit()
        return ticket

    def get_trust_prior(self, agent_id: str) -> float:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT success, total FROM tm_priors WHERE agent_id=%s",
                (agent_id,),
            ).fetchone()
        if not row:
            return 0.5
        total = max(1.0, float(row["total"]))
        return round(max(0.05, min(0.95, float(row["success"]) / total)), 4)

    def record_outcome(self, agent_id: str, *, route: str, allowed: bool) -> None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT success, total FROM tm_priors WHERE agent_id=%s",
                (agent_id,),
            ).fetchone()
            success = float(row["success"]) if row else 1.0
            total = float(row["total"]) if row else 2.0
            total += 1.0
            if allowed and route == "answer":
                success += 1.0
            elif route in {"escalate", "clarify"} and not allowed:
                success += 0.25
            conn.execute(
                """
                INSERT INTO tm_priors(agent_id, success, total) VALUES (%s,%s,%s)
                ON CONFLICT (agent_id) DO UPDATE SET success=EXCLUDED.success, total=EXCLUDED.total
                """,
                (agent_id, success, total),
            )
            conn.commit()

    @staticmethod
    def new_card_id() -> str:
        return f"cert_{uuid.uuid4().hex[:8]}"

    def allocate_audit_seq(self, session_id: str, created_at: str) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "INSERT INTO tm_audit(session_id, payload_json, record_hash, created_at) VALUES (%s,'{}'::jsonb,'',%s) RETURNING seq_num",
                (session_id or "", created_at or _utc_now()),
            ).fetchone()
            conn.commit()
            return int(row["seq_num"])

    def save_audit(self, body: Dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE tm_audit SET session_id=%s, payload_json=%s::jsonb, record_hash=%s, created_at=%s WHERE seq_num=%s",
                (
                    body.get("session_id") or "",
                    json.dumps(body, default=str),
                    body.get("record_hash") or "",
                    body.get("created_at") or _utc_now(),
                    int(body["seq_num"]),
                ),
            )
            conn.commit()

    def list_audit(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT payload_json FROM tm_audit WHERE session_id=%s AND record_hash != '' ORDER BY seq_num",
                    (session_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM tm_audit WHERE record_hash != '' ORDER BY seq_num"
                ).fetchall()
        return [dict(r["payload_json"]) for r in rows]

    def last_audit_hash(self) -> str:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT record_hash FROM tm_audit WHERE record_hash != '' ORDER BY seq_num DESC LIMIT 1"
            ).fetchone()
        return row["record_hash"] if row else "0" * 64
