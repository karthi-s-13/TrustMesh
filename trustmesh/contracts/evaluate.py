"""Pydantic contracts for POST /v1/evaluate (spec §6.1)."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from trustmesh.contracts.enums import Checkpoint, Route


class PlannedTool(BaseModel):
    id: Optional[str] = None
    name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class EvidenceItem(BaseModel):
    tool: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    result: Any = None


class EvaluateRequest(BaseModel):
    session_id: str
    agent_id: str = "default_agent"
    checkpoint: Checkpoint
    user_query: str = ""
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    draft_answer: Optional[str] = None
    planned_tools: List[PlannedTool] = Field(default_factory=list)
    evidence: List[EvidenceItem] = Field(default_factory=list)
    inherited_uncertainty: float = Field(default=0.0, ge=0.0, le=1.0)
    risk_hints: Dict[str, Any] = Field(default_factory=dict)


class ConfidenceBlock(BaseModel):
    raw: float = Field(..., ge=0.0, le=1.0)
    calibrated: float = Field(..., ge=0.0, le=1.0)
    threshold_tau: float = Field(..., ge=0.0, le=1.0)
    method: str = "logistic_platt"


class SignalBlock(BaseModel):
    semantic_entropy: float = 0.0
    consistency: float = 1.0
    evidence_bidir: float = 1.0
    contradiction: float = 0.0
    ambiguity: float = 0.0
    trust_prior: float = 0.5
    inherited_uncertainty: float = 0.0


class Directive(BaseModel):
    allow_tool: bool = True
    strip_tool_calls: bool = False
    replace_assistant_text: Optional[str] = None
    clarification_kind: Optional[Literal["disambiguate", "confirm"]] = None
    target_specialist: Optional[str] = None
    ticket_id: Optional[str] = None
    verification_actions: List[str] = Field(default_factory=list)


class EvaluateResponse(BaseModel):
    confidence: ConfidenceBlock
    signals: SignalBlock
    why_unsure: List[str] = Field(default_factory=list)
    route: Route
    directive: Directive
    trust_card_id: str
    propagated_uncertainty: float = Field(..., ge=0.0, le=1.0)
