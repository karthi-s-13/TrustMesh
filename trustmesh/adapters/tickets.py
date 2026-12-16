"""Async Human-in-the-Loop ticket endpoints (GET /tickets, POST /tickets/{id}/resolve)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from demo_agents.mock_fintech_tools import TOOL_RISK_TIERS, execute_fintech_tool
from trustmesh.config import get_settings
from trustmesh.db.supabase_client import TrustMeshStore, get_store
from trustmesh.engines.audit import AuditEngine
from trustmesh.models import (
    ConfidenceBreakdown,
    Decision,
    RiskTier,
    SignalVector,
    TicketResolveRequest,
)

router = APIRouter(tags=["HITL Escalation Tickets"])


@router.get("/tickets")
async def list_tickets(
    status: Optional[str] = None,
    store: TrustMeshStore = Depends(get_store),
) -> List[Dict[str, Any]]:
    """List escalation tickets for the React Human Approval Queue."""
    return store.list_tickets(status=status)


@router.post("/tickets/{ticket_id}/resolve")
async def resolve_ticket(
    ticket_id: str,
    req: TicketResolveRequest,
    store: TrustMeshStore = Depends(get_store),
) -> Dict[str, Any]:
    """Approve & execute or reject a held tool action, updating Trust Memory + Audit Log."""
    ticket = store.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
    if ticket["status"] != "PENDING":
        raise HTTPException(
            status_code=409,
            detail=f"Ticket {ticket_id} already resolved with status={ticket['status']}",
        )

    settings = get_settings()
    tool_name = ticket["tool_name"]
    arguments = ticket["arguments_json"]
    agent_id = ticket["agent_id"]
    session_id = ticket["session_id"]
    risk_tier = TOOL_RISK_TIERS.get(tool_name, RiskTier.HIGH)

    execution_result: Any = None
    if req.decision == "APPROVED":
        execution_result = execute_fintech_tool(tool_name, arguments)
        trust_row = store.update_trust_memory(
            agent_id=agent_id,
            tool_name=tool_name,
            success=1.0,
            evaluator_confidence=1.0,
            reflexion_note=req.reviewer_note or None,
        )
        audit_decision = Decision.ALLOW
        conf_score = 0.95
        action_note = f"Human reviewer {req.reviewer_id} approved and executed {tool_name}."
    else:
        trust_row = store.update_trust_memory(
            agent_id=agent_id,
            tool_name=tool_name,
            success=0.0,
            evaluator_confidence=1.0,
            reflexion_note=req.reviewer_note or f"Human rejected {tool_name}({arguments})",
        )
        audit_decision = Decision.ESCALATE_HUMAN
        conf_score = 0.15
        action_note = f"Human reviewer {req.reviewer_id} rejected {tool_name}."

    updated_ticket = store.resolve_ticket(
        ticket_id=ticket_id,
        status=req.decision,
        reviewer_id=req.reviewer_id,
        reviewer_note=req.reviewer_note,
        execution_result=execution_result,
    )

    audit = AuditEngine(store)
    card = audit.record_decision(
        session_id=session_id,
        agent_id=agent_id,
        decision=audit_decision,
        risk_tier=risk_tier,
        confidence=ConfidenceBreakdown(
            raw=conf_score,
            calibrated=conf_score,
            threshold_tau=settings.tau_allow_init,
            calibration_method="human_resolution",
        ),
        signals=SignalVector(trust_prior=store.get_trust_prior(agent_id, tool_name)),
        why_unsure=ticket.get("why_unsure") or [],
        verification_actions=[action_note],
        ticket_id=ticket_id,
        raw_payload={"ticket_id": ticket_id, "resolution": req.model_dump(), "result": execution_result},
    )

    return {
        "ticket": updated_ticket,
        "trust_memory": trust_row,
        "trust_card": card.model_dump(),
    }
