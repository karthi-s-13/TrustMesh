"""Run listing for the judge demo viewer (from trust cards + fixture-friendly shape)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header

from trustmesh.scoring.session_store import get_session_store

router = APIRouter(prefix="/v1", tags=["runs"])


@router.get("/runs")
async def list_runs(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _ = authorization  # optional until portal always sends session token
    store = get_session_store()
    cards = []
    if hasattr(store, "list_trust_cards"):
        cards = store.list_trust_cards()
    elif hasattr(store, "_cards"):
        cards = list(getattr(store, "_cards").values())

    by_session: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for card in cards:
        by_session[str(card.get("session_id") or "unknown")].append(card)

    runs = []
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
            }
        )
    runs.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    return {"runs": runs}


@router.get("/runs/{session_id}")
async def get_run(session_id: str, authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _ = authorization
    store = get_session_store()
    cards = []
    if hasattr(store, "list_trust_cards"):
        cards = [c for c in store.list_trust_cards() if c.get("session_id") == session_id]
    elif hasattr(store, "_cards"):
        cards = [c for c in getattr(store, "_cards").values() if c.get("session_id") == session_id]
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
        "steps": steps,
    }
