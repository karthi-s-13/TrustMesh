"""Run listing: PocketOS agent_runs DB + TrustMesh evaluate sessions."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException

from trustmesh.db.agent_runs import get_agent_run_store
from trustmesh.scoring.session_store import get_session_store

router = APIRouter(prefix="/v1", tags=["runs"])


@router.get("/runs")
async def list_runs(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _ = authorization
    runs: List[Dict[str, Any]] = []

    for row in get_agent_run_store().list_runs(limit=100):
        if row.get("status") == "superseded":
            continue
        runs.append(
            {
                "id": row["id"],
                "title": row.get("title") or row["id"],
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at"),
                "mode": row.get("mode") or "baseline",
                "status": row.get("status"),
                "summary": row.get("summary") or "",
                "final_route": row.get("final_route") or row.get("status"),
                "source": "pocketos",
                "live": row.get("status") == "running",
            }
        )

    store = get_session_store()
    cards = []
    if hasattr(store, "list_trust_cards"):
        cards = store.list_trust_cards()
    elif hasattr(store, "_cards"):
        cards = list(getattr(store, "_cards").values())

    by_session: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for card in cards:
        by_session[str(card.get("session_id") or "unknown")].append(card)

    for session_id, items in by_session.items():
        items_sorted = sorted(items, key=lambda c: c.get("created_at") or "")
        last = items_sorted[-1]
        runs.append(
            {
                "id": session_id,
                "title": f"Session {session_id}",
                "created_at": last.get("created_at"),
                "mode": "trustmesh",
                "summary": f"{len(items_sorted)} evaluate step(s)",
                "final_route": last.get("route"),
                "source": "trustmesh",
                "live": False,
            }
        )

    runs.sort(key=lambda r: r.get("updated_at") or r.get("created_at") or "", reverse=True)
    return {"runs": runs}


@router.get("/runs/{session_id}")
async def get_run(session_id: str, authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _ = authorization
    agent = get_agent_run_store().get_run(session_id)
    if agent is not None:
        result = agent.get("result") or {}
        trustmesh = None
        if isinstance(result, dict):
            trustmesh = result.get("trustmesh")
        return {
            "id": agent["id"],
            "title": agent.get("title") or agent["id"],
            "mode": agent.get("mode") or "baseline",
            "status": agent.get("status"),
            "summary": agent.get("summary"),
            "final_route": agent.get("final_route") or agent.get("status"),
            "success": bool(agent.get("success")),
            "live": agent.get("status") == "running",
            "source": "pocketos",
            "result": result,
            "trustmesh": trustmesh,
            "confidence": (trustmesh or {}).get("confidence") if isinstance(trustmesh, dict) else None,
            "steps": agent.get("steps") or [],
            "created_at": agent.get("created_at"),
            "updated_at": agent.get("updated_at"),
        }

    store = get_session_store()
    cards = []
    if hasattr(store, "list_trust_cards"):
        cards = [c for c in store.list_trust_cards() if c.get("session_id") == session_id]
    elif hasattr(store, "_cards"):
        cards = [c for c in getattr(store, "_cards").values() if c.get("session_id") == session_id]
    if not cards:
        raise HTTPException(status_code=404, detail="run_not_found")
    steps = []
    for card in sorted(cards, key=lambda c: c.get("created_at") or ""):
        steps.append(
            {
                "id": card.get("trust_card_id"),
                "checkpoint": card.get("checkpoint"),
                "route": card.get("route"),
                "title": f"{card.get('checkpoint')} → {card.get('route')}",
                "why_unsure": card.get("why_unsure") or [],
                "directive": card.get("directive") or {},
                "confidence": (card.get("confidence") or {}).get("calibrated"),
            }
        )
    return {
        "id": session_id,
        "title": f"Session {session_id}",
        "mode": "trustmesh",
        "source": "trustmesh",
        "live": False,
        "steps": steps,
    }
