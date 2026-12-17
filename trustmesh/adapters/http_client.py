"""HTTP client for the Confidence Evaluation Service (Agent Integration Hook)."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Union

import httpx

from trustmesh.contracts.enums import Checkpoint
from trustmesh.contracts.evaluate import (
    EvaluateRequest,
    EvaluateResponse,
    EvidenceItem,
    PlannedTool,
)


class EvaluateClient:
    def __init__(
        self,
        base_url: str = "http://localhost:8080",
        *,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        key = (api_key or os.environ.get("TRUSTMESH_API_KEY") or "").strip()
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            transport=transport,
            headers=headers,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "EvaluateClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def evaluate(self, req: Union[EvaluateRequest, Dict[str, Any]]) -> EvaluateResponse:
        payload = req.model_dump() if isinstance(req, EvaluateRequest) else req
        if hasattr(payload.get("checkpoint"), "value"):
            payload["checkpoint"] = payload["checkpoint"].value
        resp = self._client.post("/v1/evaluate", json=payload)
        resp.raise_for_status()
        return EvaluateResponse.model_validate(resp.json())

    def before_model(
        self,
        *,
        session_id: str,
        user_query: str,
        agent_id: str = "support_bot",
        inherited_uncertainty: float = 0.0,
        messages: Optional[List[Dict[str, Any]]] = None,
    ) -> EvaluateResponse:
        return self.evaluate(
            EvaluateRequest(
                session_id=session_id,
                agent_id=agent_id,
                checkpoint=Checkpoint.BEFORE_MODEL,
                user_query=user_query,
                messages=messages or [],
                inherited_uncertainty=inherited_uncertainty,
            )
        )

    def after_model(
        self,
        *,
        session_id: str,
        user_query: str,
        draft_answer: Optional[str],
        planned_tools: List[PlannedTool],
        evidence: List[EvidenceItem],
        agent_id: str = "support_bot",
        inherited_uncertainty: float = 0.0,
        messages: Optional[List[Dict[str, Any]]] = None,
    ) -> EvaluateResponse:
        return self.evaluate(
            EvaluateRequest(
                session_id=session_id,
                agent_id=agent_id,
                checkpoint=Checkpoint.AFTER_MODEL,
                user_query=user_query,
                draft_answer=draft_answer,
                planned_tools=planned_tools,
                evidence=evidence,
                messages=messages or [],
                inherited_uncertainty=inherited_uncertainty,
            )
        )

    def before_tool(
        self,
        *,
        session_id: str,
        user_query: str,
        tool: PlannedTool,
        evidence: List[EvidenceItem],
        agent_id: str = "support_bot",
        inherited_uncertainty: float = 0.0,
    ) -> EvaluateResponse:
        return self.evaluate(
            EvaluateRequest(
                session_id=session_id,
                agent_id=agent_id,
                checkpoint=Checkpoint.BEFORE_TOOL,
                user_query=user_query,
                planned_tools=[tool],
                evidence=evidence,
                inherited_uncertainty=inherited_uncertainty,
            )
        )

    def after_tool(
        self,
        *,
        session_id: str,
        user_query: str,
        tool: PlannedTool,
        evidence: List[EvidenceItem],
        agent_id: str = "support_bot",
        inherited_uncertainty: float = 0.0,
    ) -> EvaluateResponse:
        return self.evaluate(
            EvaluateRequest(
                session_id=session_id,
                agent_id=agent_id,
                checkpoint=Checkpoint.AFTER_TOOL,
                user_query=user_query,
                planned_tools=[tool],
                evidence=evidence,
                inherited_uncertainty=inherited_uncertainty,
            )
        )
