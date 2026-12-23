"""Multi-signal deferral (inspired by aman179102/trust-aware decision.py).

High absolute confidence alone is not enough — narrow margin + hedging still defer.
Zero LLM calls. Does not replace TrustMesh fusion; enriches why_unsure / risk.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

DEFAULT_CONFIDENCE_THRESHOLD = 0.7
DEFAULT_MARGIN_THRESHOLD = 0.2
RISK_REVIEW_THRESHOLD = 2

_HEDGING = (
    "maybe",
    "probably",
    "perhaps",
    "i think",
    "it seems",
    "sort of",
    "kind of",
    "not sure",
    "unclear",
)
_CONTRAST = (" but ", " however ", " although ", " though ", " yet ")


@dataclass
class MarginRiskResult:
    decision: str
    margin: float
    risk_score: int
    risk_signals: List[str] = field(default_factory=list)
    ambiguity_boost: float = 0.0


def compute_margin(scores: Dict[str, float]) -> float:
    if not scores:
        return 0.0
    ordered = sorted(scores.values(), reverse=True)
    if len(ordered) == 1:
        return float(ordered[0])
    return float(ordered[0] - ordered[1])


def _ambiguity(text: str) -> Tuple[bool, bool]:
    lower = f" {(text or '').lower()} "
    hedging = any(m in lower for m in _HEDGING)
    contrast = any(m in lower for m in _CONTRAST)
    question = "?" in lower
    return (hedging or contrast or question), (contrast or question)


def score_margin_risk(
    text: str,
    *,
    confidence: float,
    scores: Dict[str, float] | None = None,
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    margin_threshold: float = DEFAULT_MARGIN_THRESHOLD,
) -> MarginRiskResult:
    """Map confidence (+ optional class scores) → accept vs needs_human_review."""
    if scores is None:
        scores = {"accept": float(confidence), "reject": float(1.0 - confidence)}
    margin = compute_margin(scores)
    signals: List[str] = []
    if confidence < confidence_threshold:
        signals.append("low_confidence")
    if margin < margin_threshold:
        signals.append("low_margin")
    ambiguous, mixed = _ambiguity(text)
    if ambiguous:
        signals.append("ambiguity")
    if mixed:
        signals.append("mixed_sentiment")
    risk = len(signals)
    decision = "needs_human_review" if risk >= RISK_REVIEW_THRESHOLD else "accepted"
    boost = min(0.9, 0.15 * risk)
    return MarginRiskResult(
        decision=decision,
        margin=round(margin, 4),
        risk_score=risk,
        risk_signals=signals,
        ambiguity_boost=boost,
    )
