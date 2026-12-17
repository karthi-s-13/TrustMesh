"""In-memory session evidence, Trust Cards, and escalation tickets (PoC)."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from trustmesh.contracts.evaluate import EvaluateRequest, EvaluateResponse, EvidenceItem, PlannedTool


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class InMemorySessionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._evidence: Dict[str, List[EvidenceItem]] = {}
        self._cards: Dict[str, Dict[str, Any]] = {}
        self._tickets: Dict[str, Dict[str, Any]] = {}
        self._priors: Dict[str, Dict[str, float]] = {}

    def merge_request_evidence(self, req: EvaluateRequest) -> EvaluateRequest:
        with self._lock:
            prior = list(self._evidence.get(req.session_id, []))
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

    def remember_evidence(self, session_id: str, items: List[EvidenceItem]) -> None:
        if not items:
            return
        with self._lock:
            bucket = self._evidence.setdefault(session_id, [])
            existing = {(e.tool, str(sorted((e.arguments or {}).items()))) for e in bucket}
            for item in items:
                key = (item.tool, str(sorted((item.arguments or {}).items())))
                if key not in existing:
                    bucket.append(item)
                    existing.add(key)

    def remember_after_tool(self, req: EvaluateRequest) -> None:
        if not req.planned_tools:
            return
        tool = req.planned_tools[0]
        result = None
        if req.evidence:
            result = req.evidence[-1].result
        item = EvidenceItem(tool=tool.name, arguments=tool.arguments, result=result)
        self.remember_evidence(req.session_id, [item])

    def save_trust_card(
        self,
        *,
        trust_card_id: str,
        req: EvaluateRequest,
        response: EvaluateResponse,
    ) -> None:
        with self._lock:
            self._cards[trust_card_id] = {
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

    def get_trust_card(self, trust_card_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            card = self._cards.get(trust_card_id)
            return dict(card) if card else None

    def list_trust_cards(self, session_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            cards = list(self._cards.values())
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
        with self._lock:
            self._tickets[ticket_id] = {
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
        return ticket_id

    def list_tickets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            rows = [dict(v) for v in self._tickets.values()]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return rows

    def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._tickets.get(ticket_id)
            return dict(row) if row else None

    def attach_trust_card(self, ticket_id: str, trust_card_id: str) -> None:
        with self._lock:
            row = self._tickets.get(ticket_id)
            if row is not None:
                row["trust_card_id"] = trust_card_id

    def resolve_ticket(
        self,
        ticket_id: str,
        *,
        decision: str,
        reviewer_id: str,
        reviewer_note: str = "",
        execution_result: Any = None,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._tickets.get(ticket_id)
            if row is None:
                return None
            if row["status"] != "PENDING":
                return dict(row)
            row["status"] = decision
            row["decision"] = decision
            row["reviewer_id"] = reviewer_id
            row["reviewer_note"] = reviewer_note
            row["execution_result"] = execution_result
            row["resolved_at"] = _utc_now()
            return dict(row)

    def get_trust_prior(self, agent_id: str) -> float:
        with self._lock:
            row = self._priors.get(agent_id) or {"success": 1.0, "total": 2.0}
        total = max(1.0, float(row.get("total", 2.0)))
        success = float(row.get("success", 1.0))
        return round(max(0.05, min(0.95, success / total)), 4)

    def record_outcome(self, agent_id: str, *, route: str, allowed: bool) -> None:
        with self._lock:
            row = self._priors.setdefault(agent_id, {"success": 1.0, "total": 2.0})
            row["total"] += 1.0
            if allowed and route == "answer":
                row["success"] += 1.0
            elif route in {"escalate", "clarify"} and not allowed:
                row["success"] += 0.25

    @staticmethod
    def new_card_id() -> str:
        return f"cert_{uuid.uuid4().hex[:8]}"


_STORE = None
_STORE_BACKEND = "unset"
_STORE_ERROR: str | None = None


def get_session_store_backend() -> str:
    get_session_store()
    return _STORE_BACKEND


def get_session_store_error() -> str | None:
    get_session_store()
    return _STORE_ERROR


def get_session_store():
    global _STORE, _STORE_BACKEND, _STORE_ERROR
    if _STORE is not None:
        return _STORE
    from trustmesh.config import get_settings

    settings = get_settings()
    _STORE_ERROR = None
    if settings.use_in_memory_store:
        _STORE = InMemorySessionStore()
        _STORE_BACKEND = "memory"
        return _STORE

    if settings.database_url:
        try:
            from trustmesh.scoring.postgres_store import PostgresSessionStore

            _STORE = PostgresSessionStore(settings.database_url)
            _STORE_BACKEND = "postgres"
            return _STORE
        except Exception as exc:
            _STORE_ERROR = f"{exc.__class__.__name__}: {exc}"
            print(
                f"[trustmesh] Postgres unavailable ({_STORE_ERROR}); falling back to SQLite.",
                flush=True,
            )

    from trustmesh.scoring.sqlite_store import SqliteSessionStore

    _STORE = SqliteSessionStore()
    _STORE_BACKEND = "sqlite"
    return _STORE


def reset_session_store_for_tests(store=None) -> None:
    global _STORE, _STORE_BACKEND, _STORE_ERROR
    _STORE = store if store is not None else InMemorySessionStore()
    _STORE_BACKEND = "memory" if store is None else type(_STORE).__name__
    _STORE_ERROR = None
