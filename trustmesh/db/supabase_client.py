"""Supabase Postgres client (direct pgBouncer / REST) with in-memory fallback."""

from __future__ import annotations

import hashlib
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from trustmesh.config import get_settings
from trustmesh.models import utc_now_iso

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore
    dict_row = None  # type: ignore
    Jsonb = None  # type: ignore

try:
    from supabase import Client, create_client
except ImportError:  # pragma: no cover
    Client = Any  # type: ignore
    create_client = None  # type: ignore


class TrustMeshStore:
    """Unified persistence layer for audit logs, trust memory, tickets, and session state."""

    def __init__(self, *, force_memory: bool = False) -> None:
        settings = get_settings()
        self._pg_conninfo: Optional[str] = None
        self._client: Optional[Client] = None

        if not force_memory and not settings.use_in_memory_store:
            conn_url = settings.database_url or settings.direct_url
            if conn_url and psycopg is not None:
                self._pg_conninfo = self._sanitize_pg_uri(conn_url)
            elif settings.supabase_url and settings.supabase_key and create_client is not None:
                self._client = create_client(settings.supabase_url, settings.supabase_key)

        # In-memory fallback stores (used when DB env vars are unset or in isolated unit tests)
        self._audit_records: List[Dict[str, Any]] = []
        self._trust_memory: Dict[str, Dict[str, Any]] = {}
        self._tickets: Dict[str, Dict[str, Any]] = {}

        # Ephemeral session & evidence correlation state (RAM)
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._tool_call_to_session: Dict[str, str] = {}

    @property
    def is_supabase_connected(self) -> bool:
        """Return True if backed by live Supabase Postgres or Supabase REST."""
        return self._pg_conninfo is not None or self._client is not None

    @staticmethod
    def _sanitize_pg_uri(uri: str) -> str:
        """Strip Prisma-only query parameters like pgbouncer=true before passing to psycopg."""
        parsed = urlparse(uri)
        if not parsed.query:
            return uri
        kept = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() != "pgbouncer"]
        return urlunparse(parsed._replace(query=urlencode(kept)))

    def _pg_connect(self):
        """Open a short-lived Postgres connection safe with Supabase pgBouncer transaction pooler."""
        return psycopg.connect(
            self._pg_conninfo,
            row_factory=dict_row,
            prepare_threshold=None,
            connect_timeout=8,
        )

    # ------------------------------------------------------------------
    # Cross-Plug Session & Evidence Correlation
    # ------------------------------------------------------------------
    @staticmethod
    def derive_session_id(messages: List[Dict[str, Any]], explicit_session: Optional[str] = None) -> str:
        """Derive a stable session_id from explicit header or (system + first user message)."""
        if explicit_session:
            return explicit_session
        sys_text = ""
        user_text = ""
        for msg in messages:
            role = msg.get("role")
            content = str(msg.get("content") or "")
            if role == "system" and not sys_text:
                sys_text = content
            elif role == "user" and not user_text:
                user_text = content
                break
        digest = hashlib.sha256(f"{sys_text}||{user_text}".encode("utf-8")).hexdigest()[:16]
        return f"sess_{digest}"

    def get_session(self, session_id: str) -> Dict[str, Any]:
        """Get or initialize ephemeral session evidence & trace state."""
        return self._sessions.setdefault(
            session_id,
            {
                "session_id": session_id,
                "evidence": [],
                "traces": [],
                "verify_steps": 0,
            },
        )

    def add_evidence(self, session_id: str, tool_name: str, arguments: Dict[str, Any], result: Any) -> None:
        """Record a verified tool output into the session's Evidence Store."""
        sess = self.get_session(session_id)
        sess["evidence"].append(
            {
                "tool": tool_name,
                "arguments": arguments,
                "result": result,
                "timestamp": utc_now_iso(),
            }
        )

    def add_trace(self, session_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        """Record a sanitized telemetry trace into the session."""
        sess = self.get_session(session_id)
        sess["traces"].append(
            {"event_type": event_type, "payload": payload, "timestamp": utc_now_iso()}
        )

    def register_tool_calls(self, session_id: str, tool_call_ids: List[str]) -> None:
        """Bind tool_call_ids to a session for later evidence correlation."""
        for call_id in tool_call_ids:
            if call_id:
                self._tool_call_to_session[call_id] = session_id

    def resolve_session_for_tool(
        self,
        explicit_session: Optional[str] = None,
        tool_call_id: Optional[str] = None,
    ) -> str:
        """Resolve session_id via explicit value, tool_call_id map, or fallback default."""
        if explicit_session:
            return explicit_session
        if tool_call_id and tool_call_id in self._tool_call_to_session:
            return self._tool_call_to_session[tool_call_id]
        if len(self._sessions) == 1:
            return next(iter(self._sessions.keys()))
        return f"sess_{uuid.uuid4().hex[:12]}"

    # ------------------------------------------------------------------
    # Audit Certificates
    # ------------------------------------------------------------------
    def list_audit_records(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return audit certificates ordered by seq_num ascending."""
        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                if session_id:
                    cur.execute(
                        "select * from public.audit_certificates where session_id = %s order by seq_num asc",
                        (session_id,),
                    )
                else:
                    cur.execute("select * from public.audit_certificates order by seq_num asc")
                rows = cur.fetchall()
                for row in rows:
                    if row.get("created_at") is not None:
                        row["created_at"] = (
                            row["created_at"].isoformat()
                            if hasattr(row["created_at"], "isoformat")
                            else str(row["created_at"])
                        )
                    row["id"] = str(row["id"])
                return list(rows)

        if self._client is not None:
            query = self._client.table("audit_certificates").select("*").order("seq_num")
            if session_id:
                query = query.eq("session_id", session_id)
            return list(query.execute().data or [])

        records = self._audit_records
        if session_id:
            records = [r for r in records if r["session_id"] == session_id]
        return sorted(records, key=lambda r: r["seq_num"])

    def get_last_audit_hash(self) -> tuple[int, str]:
        """Return (next_seq_num, prev_record_hash) for hash chaining."""
        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "select seq_num, record_hash from public.audit_certificates order by seq_num desc limit 1"
                )
                row = cur.fetchone()
                if not row:
                    return 1, "0" * 64
                return int(row["seq_num"]) + 1, str(row["record_hash"])

        records = self.list_audit_records()
        if not records:
            return 1, "0" * 64
        last = records[-1]
        return int(last["seq_num"]) + 1, str(last["record_hash"])

    def append_audit_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a hash-chained audit certificate."""
        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    insert into public.audit_certificates (
                        id, seq_num, session_id, agent_id, policy_id, decision, risk_tier,
                        calibrated_confidence, signals_json, why_unsure, verification_actions,
                        provider_used, redacted_payload_hash, prev_hash, record_hash, created_at
                    ) values (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        record["id"],
                        record["seq_num"],
                        record["session_id"],
                        record["agent_id"],
                        record["policy_id"],
                        record["decision"],
                        record["risk_tier"],
                        record["calibrated_confidence"],
                        Jsonb(record["signals_json"]),
                        Jsonb(record["why_unsure"]),
                        Jsonb(record["verification_actions"]),
                        record["provider_used"],
                        record["redacted_payload_hash"],
                        record["prev_hash"],
                        record["record_hash"],
                        record["created_at"],
                    ),
                )
                conn.commit()
                return record

        if self._client is not None:
            res = self._client.table("audit_certificates").insert(record).execute()
            return (res.data or [record])[0]
        self._audit_records.append(record)
        return record

    # ------------------------------------------------------------------
    # Trust Memory (Bayesian Beta + Reflexion)
    # ------------------------------------------------------------------
    def get_trust_prior(self, agent_id: str, tool_name: str, domain: str = "fintech") -> float:
        """Return Beta posterior mean rho = alpha / (alpha + beta)."""
        settings = get_settings()
        key = f"{agent_id}::{tool_name}::{domain}"

        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    select alpha, beta from public.trust_memory
                    where agent_id = %s and tool_name = %s and domain = %s
                    """,
                    (agent_id, tool_name, domain),
                )
                row = cur.fetchone()
                if row:
                    alpha, beta = float(row["alpha"]), float(row["beta"])
                    return round(alpha / (alpha + beta), 4)
                return round(
                    settings.beta_alpha_init / (settings.beta_alpha_init + settings.beta_beta_init), 4
                )

        if self._client is not None:
            res = (
                self._client.table("trust_memory")
                .select("*")
                .eq("agent_id", agent_id)
                .eq("tool_name", tool_name)
                .eq("domain", domain)
                .execute()
            )
            if res.data:
                row = res.data[0]
                alpha, beta = float(row["alpha"]), float(row["beta"])
                return round(alpha / (alpha + beta), 4)
            return round(
                settings.beta_alpha_init / (settings.beta_alpha_init + settings.beta_beta_init), 4
            )

        row = self._trust_memory.get(key)
        if not row:
            return round(
                settings.beta_alpha_init / (settings.beta_alpha_init + settings.beta_beta_init), 4
            )
        return round(row["alpha"] / (row["alpha"] + row["beta"]), 4)

    def update_trust_memory(
        self,
        agent_id: str,
        tool_name: str,
        success: float,
        domain: str = "fintech",
        evaluator_confidence: float = 1.0,
        reflexion_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update time-decaying Beta(alpha, beta) posterior with confidence gating."""
        settings = get_settings()
        lam = settings.trust_decay_lambda
        weight = max(0.0, min(1.0, abs(evaluator_confidence - 0.5) * 2.0))
        key = f"{agent_id}::{tool_name}::{domain}"

        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    select alpha, beta, reflexion_notes from public.trust_memory
                    where agent_id = %s and tool_name = %s and domain = %s
                    """,
                    (agent_id, tool_name, domain),
                )
                row = cur.fetchone()
                if row:
                    alpha = lam * float(row["alpha"]) + weight * success
                    beta = lam * float(row["beta"]) + weight * (1.0 - success)
                    notes = list(row.get("reflexion_notes") or [])
                else:
                    alpha = lam * settings.beta_alpha_init + weight * success
                    beta = lam * settings.beta_beta_init + weight * (1.0 - success)
                    notes = []
                if reflexion_note:
                    notes.append({"note": reflexion_note, "timestamp": utc_now_iso()})
                notes = notes[-10:]
                now = utc_now_iso()
                cur.execute(
                    """
                    insert into public.trust_memory
                        (agent_id, tool_name, domain, alpha, beta, decay_lambda, reflexion_notes, updated_at)
                    values (%s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (agent_id, tool_name, domain) do update set
                        alpha = excluded.alpha,
                        beta = excluded.beta,
                        decay_lambda = excluded.decay_lambda,
                        reflexion_notes = excluded.reflexion_notes,
                        updated_at = excluded.updated_at
                    """,
                    (agent_id, tool_name, domain, round(alpha, 4), round(beta, 4), lam, Jsonb(notes), now),
                )
                conn.commit()
                return {
                    "agent_id": agent_id,
                    "tool_name": tool_name,
                    "domain": domain,
                    "alpha": round(alpha, 4),
                    "beta": round(beta, 4),
                    "decay_lambda": lam,
                    "reflexion_notes": notes,
                    "updated_at": now,
                }

        if self._client is not None:
            res = (
                self._client.table("trust_memory")
                .select("*")
                .eq("agent_id", agent_id)
                .eq("tool_name", tool_name)
                .eq("domain", domain)
                .execute()
            )
            if res.data:
                row = res.data[0]
                alpha = lam * float(row["alpha"]) + weight * success
                beta = lam * float(row["beta"]) + weight * (1.0 - success)
                notes = list(row.get("reflexion_notes") or [])
            else:
                alpha = lam * settings.beta_alpha_init + weight * success
                beta = lam * settings.beta_beta_init + weight * (1.0 - success)
                notes = []
            if reflexion_note:
                notes.append({"note": reflexion_note, "timestamp": utc_now_iso()})
            payload = {
                "agent_id": agent_id,
                "tool_name": tool_name,
                "domain": domain,
                "alpha": round(alpha, 4),
                "beta": round(beta, 4),
                "decay_lambda": lam,
                "reflexion_notes": notes[-10:],
                "updated_at": utc_now_iso(),
            }
            self._client.table("trust_memory").upsert(
                payload, on_conflict="agent_id,tool_name,domain"
            ).execute()
            return payload

        row = self._trust_memory.get(
            key,
            {
                "agent_id": agent_id,
                "tool_name": tool_name,
                "domain": domain,
                "alpha": settings.beta_alpha_init,
                "beta": settings.beta_beta_init,
                "decay_lambda": lam,
                "reflexion_notes": [],
            },
        )
        row["alpha"] = round(lam * row["alpha"] + weight * success, 4)
        row["beta"] = round(lam * row["beta"] + weight * (1.0 - success), 4)
        if reflexion_note:
            row["reflexion_notes"].append({"note": reflexion_note, "timestamp": utc_now_iso()})
            row["reflexion_notes"] = row["reflexion_notes"][-10:]
        row["updated_at"] = utc_now_iso()
        self._trust_memory[key] = row
        return row

    # ------------------------------------------------------------------
    # Escalation Tickets (Async HITL)
    # ------------------------------------------------------------------
    def create_ticket(
        self,
        session_id: str,
        agent_id: str,
        tool_name: str,
        arguments: Dict[str, Any],
        confidence: float,
        why_unsure: List[str],
    ) -> Dict[str, Any]:
        """Create a PENDING human approval ticket."""
        ticket_id = f"TM-{uuid.uuid4().hex[:6].upper()}"
        ticket = {
            "id": ticket_id,
            "session_id": session_id,
            "agent_id": agent_id,
            "tool_name": tool_name,
            "arguments_json": arguments,
            "confidence": confidence,
            "why_unsure": why_unsure,
            "status": "PENDING",
            "reviewer_id": None,
            "reviewer_note": None,
            "execution_result": None,
            "created_at": utc_now_iso(),
            "resolved_at": None,
        }
        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    insert into public.escalation_tickets (
                        id, session_id, agent_id, tool_name, arguments_json,
                        confidence, why_unsure, status, created_at
                    ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        ticket["id"],
                        ticket["session_id"],
                        ticket["agent_id"],
                        ticket["tool_name"],
                        Jsonb(ticket["arguments_json"]),
                        ticket["confidence"],
                        Jsonb(ticket["why_unsure"]),
                        ticket["status"],
                        ticket["created_at"],
                    ),
                )
                conn.commit()
                return ticket

        if self._client is not None:
            res = self._client.table("escalation_tickets").insert(ticket).execute()
            return (res.data or [ticket])[0]
        self._tickets[ticket_id] = ticket
        return ticket

    def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        """Fetch an escalation ticket by ID."""
        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                cur.execute("select * from public.escalation_tickets where id = %s", (ticket_id,))
                row = cur.fetchone()
                return dict(row) if row else None

        if self._client is not None:
            res = self._client.table("escalation_tickets").select("*").eq("id", ticket_id).execute()
            return res.data[0] if res.data else None
        return self._tickets.get(ticket_id)

    def list_tickets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """List escalation tickets, optionally filtered by status."""
        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                if status:
                    cur.execute(
                        "select * from public.escalation_tickets where status = %s order by created_at desc",
                        (status,),
                    )
                else:
                    cur.execute("select * from public.escalation_tickets order by created_at desc")
                return [dict(r) for r in cur.fetchall()]

        if self._client is not None:
            query = self._client.table("escalation_tickets").select("*").order("created_at", desc=True)
            if status:
                query = query.eq("status", status)
            return list(query.execute().data or [])
        tickets = list(self._tickets.values())
        if status:
            tickets = [t for t in tickets if t["status"] == status]
        return sorted(tickets, key=lambda t: t["created_at"], reverse=True)

    def resolve_ticket(
        self,
        ticket_id: str,
        status: str,
        reviewer_id: str,
        reviewer_note: str,
        execution_result: Optional[Any] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update ticket status and resolution metadata."""
        updates = {
            "status": status,
            "reviewer_id": reviewer_id,
            "reviewer_note": reviewer_note,
            "execution_result": execution_result,
            "resolved_at": utc_now_iso(),
        }
        if self._pg_conninfo is not None:
            with self._pg_connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    update public.escalation_tickets
                    set status = %s,
                        reviewer_id = %s,
                        reviewer_note = %s,
                        execution_result = %s,
                        resolved_at = %s
                    where id = %s
                    returning *
                    """,
                    (
                        status,
                        reviewer_id,
                        reviewer_note,
                        Jsonb(execution_result) if execution_result is not None else None,
                        updates["resolved_at"],
                        ticket_id,
                    ),
                )
                row = cur.fetchone()
                conn.commit()
                return dict(row) if row else None

        if self._client is not None:
            res = (
                self._client.table("escalation_tickets")
                .update(updates)
                .eq("id", ticket_id)
                .execute()
            )
            return res.data[0] if res.data else None

        ticket = self._tickets.get(ticket_id)
        if not ticket:
            return None
        ticket.update(updates)
        return ticket


_store: Optional[TrustMeshStore] = None


def get_store() -> TrustMeshStore:
    """Return process-wide TrustMeshStore singleton."""
    global _store
    if _store is None:
        _store = TrustMeshStore()
    return _store


def reset_store_for_tests() -> TrustMeshStore:
    """Reset singleton to an isolated in-memory store for deterministic tests."""
    global _store
    _store = TrustMeshStore(force_memory=True)
    return _store
