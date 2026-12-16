"""SQLite-backed persistence for evidence, Trust Cards, tickets, priors (PoC)."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from trustmesh.contracts.evaluate import EvaluateRequest, EvaluateResponse, EvidenceItem, PlannedTool


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SqliteSessionStore:
    def __init__(self, path: str | Path = "data/trustmesh.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS evidence (
                  session_id TEXT NOT NULL,
                  tool TEXT NOT NULL,
                  arguments_json TEXT NOT NULL,
                  result_json TEXT,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS trust_cards (
                  trust_card_id TEXT PRIMARY KEY,
                  payload_json TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tickets (
                  ticket_id TEXT PRIMARY KEY,
                  payload_json TEXT NOT NULL,
                  status TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS priors (
                  agent_id TEXT PRIMARY KEY,
                  success REAL NOT NULL,
                  total REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit (
                  seq_num INTEGER PRIMARY KEY AUTOINCREMENT,
                  session_id TEXT NOT NULL,
                  payload_json TEXT NOT NULL,
                  record_hash TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                """
            )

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
                "SELECT tool, arguments_json, result_json FROM evidence WHERE session_id=? ORDER BY rowid",
                (session_id,),
            ).fetchall()
        out: List[EvidenceItem] = []
        for r in rows:
            out.append(
                EvidenceItem(
                    tool=r["tool"],
                    arguments=json.loads(r["arguments_json"] or "{}"),
                    result=json.loads(r["result_json"]) if r["result_json"] else None,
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
                    "INSERT INTO evidence(session_id, tool, arguments_json, result_json, created_at) VALUES (?,?,?,?,?)",
                    (
                        session_id,
                        item.tool,
                        json.dumps(item.arguments or {}, default=str),
                        json.dumps(item.result, default=str),
                        _utc_now(),
                    ),
                )
                existing.add(key)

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
                "INSERT OR REPLACE INTO trust_cards(trust_card_id, payload_json, created_at) VALUES (?,?,?)",
                (trust_card_id, json.dumps(payload, default=str), payload["created_at"]),
            )

    def get_trust_card(self, trust_card_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM trust_cards WHERE trust_card_id=?",
                (trust_card_id,),
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def list_trust_cards(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT payload_json FROM trust_cards ORDER BY created_at DESC").fetchall()
        cards = [json.loads(r["payload_json"]) for r in rows]
        if session_id:
            cards = [c for c in cards if c.get("session_id") == session_id]
        return cards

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
                "INSERT INTO tickets(ticket_id, payload_json, status, created_at) VALUES (?,?,?,?)",
                (ticket_id, json.dumps(payload, default=str), "PENDING", payload["created_at"]),
            )
        return ticket_id

    def list_tickets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT payload_json FROM tickets WHERE status=? ORDER BY created_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM tickets ORDER BY created_at DESC"
                ).fetchall()
        return [json.loads(r["payload_json"]) for r in rows]

    def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM tickets WHERE ticket_id=?",
                (ticket_id,),
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def attach_trust_card(self, ticket_id: str, trust_card_id: str) -> None:
        ticket = self.get_ticket(ticket_id)
        if not ticket:
            return
        ticket["trust_card_id"] = trust_card_id
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE tickets SET payload_json=? WHERE ticket_id=?",
                (json.dumps(ticket, default=str), ticket_id),
            )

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
                "UPDATE tickets SET payload_json=?, status=? WHERE ticket_id=?",
                (json.dumps(ticket, default=str), decision, ticket_id),
            )
        return ticket

    def get_trust_prior(self, agent_id: str) -> float:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT success, total FROM priors WHERE agent_id=?",
                (agent_id,),
            ).fetchone()
        if not row:
            return 0.5
        total = max(1.0, float(row["total"]))
        return round(max(0.05, min(0.95, float(row["success"]) / total)), 4)

    def record_outcome(self, agent_id: str, *, route: str, allowed: bool) -> None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT success, total FROM priors WHERE agent_id=?",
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
                "INSERT OR REPLACE INTO priors(agent_id, success, total) VALUES (?,?,?)",
                (agent_id, success, total),
            )

    @staticmethod
    def new_card_id() -> str:
        return f"cert_{uuid.uuid4().hex[:8]}"

    def allocate_audit_seq(self, session_id: str, created_at: str) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO audit(session_id, payload_json, record_hash, created_at) VALUES (?,?,?,?)",
                (session_id or "", "{}", "", created_at or _utc_now()),
            )
            return int(cur.lastrowid)

    def save_audit(self, body: Dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE audit SET session_id=?, payload_json=?, record_hash=?, created_at=? WHERE seq_num=?",
                (
                    body.get("session_id") or "",
                    json.dumps(body, default=str),
                    body.get("record_hash") or "",
                    body.get("created_at") or _utc_now(),
                    int(body["seq_num"]),
                ),
            )

    def list_audit(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT payload_json FROM audit WHERE session_id=? ORDER BY seq_num",
                    (session_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM audit ORDER BY seq_num"
                ).fetchall()
        return [json.loads(r["payload_json"]) for r in rows if r["payload_json"] and r["payload_json"] != "{}"]

    def last_audit_hash(self) -> str:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT record_hash FROM audit WHERE record_hash != '' ORDER BY seq_num DESC LIMIT 1"
            ).fetchone()
        return row["record_hash"] if row else "0" * 64
