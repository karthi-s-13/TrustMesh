"""Optional enrichment of costly signals — called only when TRUSTMESH_INSPIRED=1."""

from __future__ import annotations

import os
from typing import List, Optional, Tuple

from trustmesh.inspired.consensus import consensus_confidence
from trustmesh.inspired.discrete_se import discrete_semantic_entropy
from trustmesh.inspired.margin_risk import score_margin_risk
from trustmesh.inspired.reflection import heuristic_critique
from trustmesh.inspired.selfcheck_ngram import selfcheck_ngram_score


def inspired_enabled() -> bool:
    return os.environ.get("TRUSTMESH_INSPIRED", "").strip().lower() in {"1", "true", "yes"}


def enrich_signals(
    *,
    draft: str,
    samples: Optional[List[str]] = None,
    consistency: float = 1.0,
    evidence_bidir: float = 1.0,
    contradiction: float = 0.0,
    ambiguity: float = 0.0,
) -> Tuple[float, float, float, float, List[str]]:
    """Return updated (consistency, evidence_bidir, contradiction, ambiguity, reasons)."""
    reasons: List[str] = []
    variants = list(samples or [])
    if draft and draft not in variants:
        variants = [draft, *variants]

    if len(variants) >= 2:
        se, norm, cons, _ = discrete_semantic_entropy(variants)
        consistency = min(consistency, cons)
        if norm >= 0.45:
            reasons.append(f"inspired/discrete_se: normalized_entropy={norm:.2f}")
        conf, _, rate = consensus_confidence(variants)
        if rate < 0.6:
            reasons.append(f"inspired/consensus: agreement_rate={rate:.2f}")
            consistency = min(consistency, rate)
        sc = selfcheck_ngram_score(draft, [s for s in variants if s != draft])
        if sc >= 0.4:
            contradiction = max(contradiction, sc)
            reasons.append(f"inspired/selfcheck_ngram: inconsistency={sc:.2f}")

    margin = score_margin_risk(
        draft,
        confidence=min(consistency, evidence_bidir),
        scores={"ok": min(consistency, evidence_bidir), "bad": contradiction},
    )
    if margin.decision == "needs_human_review":
        reasons.append(
            "inspired/margin_risk: "
            + ", ".join(margin.risk_signals)
            + f" (risk_score={margin.risk_score})"
        )
        ambiguity = max(ambiguity, margin.ambiguity_boost)

    critique = heuristic_critique(draft)
    if critique:
        reasons.append("inspired/reflection: " + critique.split(":", 1)[-1].strip()[:120])
        contradiction = max(contradiction, 0.55)

    return consistency, evidence_bidir, contradiction, ambiguity, reasons
