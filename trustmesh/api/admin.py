"""Admin overview metrics from Neon / evaluate stores."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List

from fastapi import APIRouter

from trustmesh.db.neon_bridge import list_eval_runs, list_trust_memory_rows, neon_store_connected
from trustmesh.scoring.audit_log import get_audit_log
from trustmesh.scoring.session_store import get_session_store

router = APIRouter(prefix="/v1/admin", tags=["admin"])


@router.get("/overview")
async def admin_overview() -> Dict[str, Any]:
    store = get_session_store()
    tickets = store.list_tickets()
    cards = store.list_trust_cards() if hasattr(store, "list_trust_cards") else []
    audit = get_audit_log()
    records = audit.list_records()
    chain = audit.verify_chain()
    routes = Counter(str(c.get("route") or "unknown") for c in cards)
    ticket_status = Counter(str(t.get("status") or "unknown") for t in tickets)
    recent_cards = cards[:12]
    recent_tickets = tickets[:12]
    recent_audit = list(reversed(records[-12:]))
    memory = list_trust_memory_rows(limit=20)
    evals = list_eval_runs(limit=20)

    calibrated = [
        float((c.get("confidence") or {}).get("calibrated") or 0)
        for c in cards
        if isinstance(c.get("confidence"), dict)
    ]
    avg_cal = round(sum(calibrated) / len(calibrated), 4) if calibrated else None

    return {
        "neon_connected": neon_store_connected(),
        "totals": {
            "trust_cards": len(cards),
            "tickets": len(tickets),
            "audit_records": len(records),
            "trust_memory_rows": len(memory),
            "eval_runs": len(evals),
        },
        "routes": dict(routes),
        "ticket_status": dict(ticket_status),
        "avg_calibrated_confidence": avg_cal,
        "audit_chain": chain,
        "recent_cards": recent_cards,
        "recent_tickets": recent_tickets,
        "recent_audit": recent_audit,
        "trust_memory": memory,
        "eval_runs": evals,
    }
