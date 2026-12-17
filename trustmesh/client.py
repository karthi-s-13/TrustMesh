"""OpenAI-style TrustMesh client: TrustMesh(api_key=...).evaluate(...)."""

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


class TrustMesh:
    """Python SDK entrypoint (shaped like OpenAI's client)."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.api_key = (api_key or os.environ.get("TRUSTMESH_API_KEY") or "").strip()
        self.base_url = (
            base_url or os.environ.get("TRUSTMESH_URL") or "http://127.0.0.1:8080"
        ).rstrip("/")
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            transport=transport,
            headers=headers,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "TrustMesh":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def evaluate(
        self,
        *args: Any,
        checkpoint: Optional[Union[str, Checkpoint]] = None,
        session_id: Optional[str] = None,
        agent_id: str = "support_bot",
        user_query: str = "",
        messages: Optional[List[Dict[str, Any]]] = None,
        draft_answer: Optional[str] = None,
        planned_tools: Optional[List[Any]] = None,
        evidence: Optional[List[Any]] = None,
        inherited_uncertainty: float = 0.0,
        risk_hints: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> EvaluateResponse:
        """POST /v1/evaluate. Accepts EvaluateRequest, dict, or keyword fields."""
        if args:
            first = args[0]
            if isinstance(first, EvaluateRequest):
                return self._post(first.model_dump())
            if isinstance(first, dict):
                return self._post(first)

        tools = _coerce_tools(planned_tools or kwargs.get("planned_tools") or [])
        ev = _coerce_evidence(evidence or kwargs.get("evidence") or [])
        cp = checkpoint or kwargs.get("checkpoint") or "after_model"
        if isinstance(cp, Checkpoint):
            cp_val = cp.value
        else:
            cp_val = str(cp)

        payload = {
            "session_id": session_id or kwargs.get("session_id") or "sess_default",
            "agent_id": agent_id,
            "checkpoint": cp_val,
            "user_query": user_query,
            "messages": messages or [],
            "draft_answer": draft_answer,
            "planned_tools": [t.model_dump() if hasattr(t, "model_dump") else t for t in tools],
            "evidence": [e.model_dump() if hasattr(e, "model_dump") else e for e in ev],
            "inherited_uncertainty": inherited_uncertainty,
            "risk_hints": risk_hints or {},
        }
        return self._post(payload)

    def before_model(self, **kwargs: Any) -> EvaluateResponse:
        kwargs["checkpoint"] = "before_model"
        return self.evaluate(**kwargs)

    def after_model(self, **kwargs: Any) -> EvaluateResponse:
        kwargs["checkpoint"] = "after_model"
        return self.evaluate(**kwargs)

    def before_tool(self, **kwargs: Any) -> EvaluateResponse:
        kwargs["checkpoint"] = "before_tool"
        if "tool" in kwargs and "planned_tools" not in kwargs:
            tool = kwargs.pop("tool")
            kwargs["planned_tools"] = [tool]
        return self.evaluate(**kwargs)

    def after_tool(self, **kwargs: Any) -> EvaluateResponse:
        kwargs["checkpoint"] = "after_tool"
        if "tool" in kwargs and "planned_tools" not in kwargs:
            tool = kwargs.pop("tool")
            kwargs["planned_tools"] = [tool]
        return self.evaluate(**kwargs)

    def _post(self, payload: Dict[str, Any]) -> EvaluateResponse:
        if hasattr(payload.get("checkpoint"), "value"):
            payload["checkpoint"] = payload["checkpoint"].value
        resp = self._client.post("/v1/evaluate", json=payload)
        resp.raise_for_status()
        return EvaluateResponse.model_validate(resp.json())


def _coerce_tools(items: List[Any]) -> List[Any]:
    out = []
    for item in items:
        if isinstance(item, PlannedTool):
            out.append(item)
        elif isinstance(item, dict):
            out.append(
                PlannedTool(
                    id=str(item.get("id") or "call"),
                    name=str(item.get("name") or ""),
                    arguments=dict(item.get("arguments") or {}),
                )
            )
        else:
            out.append(item)
    return out


def _coerce_evidence(items: List[Any]) -> List[Any]:
    out = []
    for item in items:
        if isinstance(item, EvidenceItem):
            out.append(item)
        elif isinstance(item, dict):
            out.append(
                EvidenceItem(
                    tool=str(item.get("tool") or ""),
                    arguments=dict(item.get("arguments") or {}),
                    result=item.get("result"),
                )
            )
        else:
            out.append(item)
    return out
