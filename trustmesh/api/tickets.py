"""Escalation tickets under /v1 (Stage H)."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from demo_agents.mock_fintech_tools import execute_fintech_tool
from trustmesh.scoring.session_store import get_session_store

router = APIRouter(prefix="/v1", tags=["tickets"])


class ResolveBody(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reviewer_id: str = "human_reviewer"
    reviewer_note: str = ""


@router.get("/tickets")
async def list_tickets(status: Optional[str] = None) -> List[Dict[str, Any]]:
    return get_session_store().list_tickets(status=status)


@router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: str) -> Dict[str, Any]:
    row = get_session_store().get_ticket(ticket_id)
    if row is None:
        raise HTTPException(status_code=404, detail="ticket_not_found")
    return row


@router.post("/tickets/{ticket_id}/resolve")
async def resolve_ticket(ticket_id: str, body: ResolveBody) -> Dict[str, Any]:
    from trustmesh.config import get_settings

    settings = get_settings()
    reviewer_token = (settings.trustmesh_reviewer_token or "").strip()
    if reviewer_token and body.reviewer_id != reviewer_token and body.reviewer_note != reviewer_token:
        # Prefer header in future; for now require reviewer_id match when token configured.
        raise HTTPException(status_code=401, detail="reviewer_unauthorized")

    store = get_session_store()
    ticket = store.get_ticket(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="ticket_not_found")
    if ticket.get("status") != "PENDING":
        raise HTTPException(status_code=409, detail="ticket_already_resolved")

    execution_result = None
    if body.decision == "APPROVED" and ticket.get("tool_name"):
        if settings.trustmesh_execute_on_approve:
            execution_result = execute_fintech_tool(
                ticket["tool_name"], ticket.get("arguments") or {}
            )
        else:
            execution_result = {
                "status": "approval_recorded",
                "executed": False,
                "reason": "TRUSTMESH_EXECUTE_ON_APPROVE is false (safe default)",
            }
    updated = store.resolve_ticket(
        ticket_id,
        decision=body.decision,
        reviewer_id=body.reviewer_id,
        reviewer_note=body.reviewer_note,
        execution_result=execution_result,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="ticket_not_found")
    try:
        from trustmesh.db.neon_bridge import mirror_ticket_resolve

        mirror_ticket_resolve(
            ticket_id,
            decision=body.decision,
            reviewer_id=body.reviewer_id,
            reviewer_note=body.reviewer_note,
            execution_result=execution_result,
        )
    except Exception:
        pass
    return updated
