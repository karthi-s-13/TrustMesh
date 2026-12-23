"""Shared Pydantic models used by scoring engines (legacy-compatible shapes)."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class Decision(str, Enum):
    """Canonical 6-state routing decision enum used across TrustMesh."""

    ALLOW = "ALLOW"
    ALLOW_WITH_CAVEAT = "ALLOW_WITH_CAVEAT"
    REQUIRE_VERIFICATION = "REQUIRE_VERIFICATION"
    ASK_CLARIFICATION = "ASK_CLARIFICATION"
    HANDOFF_SPECIALIST = "HANDOFF_SPECIALIST"
    ESCALATE_HUMAN = "ESCALATE_HUMAN"


class RiskTier(str, Enum):
    """Tool and action risk classification tiers."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ConfidenceBreakdown(BaseModel):
    """Calibrated confidence score and threshold metadata."""

    raw: float = Field(..., ge=0.0, le=1.0)
    calibrated: float = Field(..., ge=0.0, le=1.0)
    threshold_tau: float = Field(..., ge=0.0, le=1.0)
    calibration_method: str = "starter_logistic_v1"


class SignalVector(BaseModel):
    """Decomposed uncertainty, grounding, and trust-prior signals."""

    semantic_entropy: float = 0.0
    consistency: float = 1.0
    evidence_bidir: float = 1.0
    contradiction: float = 0.0
    ambiguity: float = 0.0
    trust_prior: float = 0.5


class AuditMetadata(BaseModel):
    """Hash-chain metadata attached to a TrustCard."""

    prev_hash: str
    record_hash: str
    provider_used: str


class TrustCard(BaseModel):
    """Explainable confidence & decision artifact emitted per TrustMesh gate."""

    certificate_id: str
    session_id: str
    decision: Decision
    risk_tier: RiskTier
    confidence: ConfidenceBreakdown
    signals: SignalVector
    why_unsure: List[str] = Field(default_factory=list)
    verification_actions: List[str] = Field(default_factory=list)
    clarification_kind: Optional[Literal["disambiguate", "confirm"]] = None
    target_specialist: Optional[str] = None
    ticket_id: Optional[str] = None
    audit: AuditMetadata


class ToolGateRequest(BaseModel):
    """Legacy tool-gate request shape retained for engine compatibility."""

    session_id: Optional[str] = None
    agent_id: str = "default_agent"
    tool_call_id: Optional[str] = None
    arguments: Dict[str, Any] = Field(default_factory=dict)


class ToolGateResponse(BaseModel):
    """Legacy tool-gate response shape retained for engine compatibility."""

    decision: Decision
    risk_tier: RiskTier
    confidence: float
    why_unsure: List[str] = Field(default_factory=list)
    ticket_id: Optional[str] = None
    result: Any = None
    trust_card: Optional[TrustCard] = None


class TelemetryEvent(BaseModel):
    """Legacy telemetry event shape (observer mode removed from the active API)."""

    session_id: str
    agent_id: str = "default_agent"
    event_type: Literal["user_query", "reasoning_summary", "draft_answer"]
    payload: Dict[str, Any] = Field(default_factory=dict)
    model_metadata: Dict[str, Any] = Field(default_factory=dict)


class TicketResolveRequest(BaseModel):
    """Human reviewer decision sent to POST /tickets/{ticket_id}/resolve."""

    decision: Literal["APPROVED", "REJECTED"]
    reviewer_id: str = "human_reviewer"
    reviewer_note: str = ""


class GatewayChatRequest(BaseModel):
    """Legacy gateway request shape (black-box gateway removed from the active API)."""

    session_id: Optional[str] = None
    agent_id: str = "external_blackbox_agent"
    agent_url: Optional[str] = None
    user_query: str


def utc_now_iso() -> str:
    """Return ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()
