"""POST /v1/actions/execute — Action Firewall (Stage I)."""

from __future__ import annotations

from fastapi import APIRouter

from trustmesh.firewall.action_firewall import ActionExecuteRequest, ActionExecuteResponse, execute_guarded

router = APIRouter(prefix="/v1", tags=["actions"])


@router.post("/actions/execute", response_model=ActionExecuteResponse)
async def actions_execute(req: ActionExecuteRequest) -> ActionExecuteResponse:
    return execute_guarded(req)
