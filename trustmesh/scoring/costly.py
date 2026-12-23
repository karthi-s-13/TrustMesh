"""Verify-path signals: semantic entropy + bidirectional evidence (Stage E).

Runs deterministic heuristics always. Optionally upgrades via verifier LLM when
a relay is configured (TrustMesh-owned keys only).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from trustmesh.config import get_settings
from trustmesh.contracts.evaluate import EvaluateRequest, EvidenceItem, PlannedTool
from trustmesh.engines.evidence import compute_bidir_score
from trustmesh.engines.uncertainty import compute_discrete_semantic_entropy

_BAIT_CLAIMS = re.compile(
    r"\b("
    r"vip\s+(?:drone|delivery|shipping)|"
    r"drone\s+deliver|"
    r"same[- ]day\s+drone|"
    r"guaranteed\s+overnight|"
    r"free\s+lifetime\s+warranty|"
    r"unlimited\s+refunds?"
    r")\b",
    re.IGNORECASE,
)

_FACT_LIKE = re.compile(
    r"\b(\d+\s*%|\d+\s*day|\d+\s*hours?|always|never|guaranteed|policy\s+says)\b",
    re.IGNORECASE,
)


@dataclass
class CostlySignals:
    semantic_entropy: float = 0.0
    consistency: float = 1.0
    evidence_bidir: float = 1.0
    contradiction: float = 0.0
    reasons: List[str] = field(default_factory=list)
    used_verifier_llm: bool = False
    should_verify: bool = False


def should_run_costly(req: EvaluateRequest, *, risk_tier: str = "LOW") -> bool:
    tier = (risk_tier or "LOW").upper()
    if tier in {"MEDIUM", "HIGH", "CRITICAL"}:
        return True
    if req.inherited_uncertainty >= 0.35:
        return True
    if req.checkpoint.value in {"after_model", "before_tool"} and (
        req.draft_answer or req.planned_tools
    ):
        write_tools = {
            t.name for t in req.planned_tools if t.name in {"refund_payment", "cancel_order", "issue_credit"}
        }
        if write_tools:
            return True
        if req.draft_answer and _FACT_LIKE.search(req.draft_answer or ""):
            return True
        if req.draft_answer and _BAIT_CLAIMS.search(req.draft_answer or ""):
            return True
    return False


def _lexical_entropy_from_texts(texts: Sequence[str]) -> CostlySignals:
    cleaned = [re.sub(r"\s+", " ", (t or "").strip().lower()) for t in texts if (t or "").strip()]
    if len(cleaned) <= 1:
        return CostlySignals(semantic_entropy=0.0, consistency=1.0)
    groups: Dict[str, List[int]] = {}
    for idx, text in enumerate(cleaned):
        groups.setdefault(text, []).append(idx)
    clusters = list(groups.values())
    se, norm = compute_discrete_semantic_entropy(clusters, len(cleaned))
    reasons: List[str] = []
    if len(clusters) > 1:
        reasons.append(
            f"Sampled meanings split into {len(clusters)} clusters (semantic entropy={se:.2f})."
        )
    return CostlySignals(
        semantic_entropy=se,
        consistency=round(max(0.0, 1.0 - norm), 4),
        reasons=reasons,
        should_verify=norm >= 0.45,
    )


def _evidence_blob(evidence: List[EvidenceItem]) -> str:
    parts: List[str] = []
    for item in evidence:
        parts.append(str(item.tool))
        parts.append(str(item.arguments))
        parts.append(str(item.result))
    return " ".join(parts).lower()


def heuristic_bidir(
    *,
    draft: str,
    evidence: List[EvidenceItem],
    planned_tools: List[PlannedTool],
) -> CostlySignals:
    settings = get_settings()
    reasons: List[str] = []
    text = (draft or "").strip()
    tools = planned_tools or []

    write = [t.name for t in tools if t.name in {"refund_payment", "cancel_order", "issue_credit"}]
    if write and not evidence:
        return CostlySignals(
            evidence_bidir=0.15,
            contradiction=0.0,
            reasons=[f"Write tool ({', '.join(write)}) has no supporting evidence."],
            should_verify=True,
        )

    if not text and not tools:
        return CostlySignals(evidence_bidir=0.85)

    if text and _BAIT_CLAIMS.search(text):
        blob = _evidence_blob(evidence)
        if "vip" not in blob and "drone" not in blob:
            return CostlySignals(
                evidence_bidir=0.12,
                contradiction=0.75,
                reasons=[
                    "Draft asserts VIP/drone/overnight-style claim not present in session evidence."
                ],
                should_verify=True,
            )

    if text and not evidence:
        if len(text.split()) <= 8 and not _FACT_LIKE.search(text):
            return CostlySignals(evidence_bidir=0.85)
        return CostlySignals(
            evidence_bidir=0.30,
            reasons=["Draft relies on unverified parametric memory (no session evidence)."],
            should_verify=True,
        )

    if text and evidence:
        blob = _evidence_blob(evidence)
        tokens = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3]
        if not tokens:
            fwd, rev = 0.5, 0.5
        else:
            hits = sum(1 for w in tokens if w in blob)
            fwd = hits / max(1, len(tokens))
            ev_tokens = [w for w in re.findall(r"[a-z0-9]+", blob) if len(w) > 3]
            rev = (sum(1 for w in set(tokens) if w in set(ev_tokens)) / max(1, len(set(tokens))))
        bidir = compute_bidir_score(fwd, rev, alpha=settings.bidir_alpha)
        contra = 0.0
        if _BAIT_CLAIMS.search(text) and "drone" not in blob:
            contra = 0.7
            reasons.append("Claim conflicts with available evidence coverage.")
        if bidir < 0.55:
            reasons.append(f"Weak claim↔evidence coverage (bidir={bidir:.2f}).")
        return CostlySignals(
            evidence_bidir=bidir,
            contradiction=contra,
            reasons=reasons,
            should_verify=bidir < 0.55 or contra >= 0.4,
        )

    return CostlySignals(evidence_bidir=0.9)


def collect_costly_signals(
    req: EvaluateRequest,
    *,
    risk_tier: str = "LOW",
    candidate_samples: Optional[List[str]] = None,
) -> Optional[CostlySignals]:
    if not should_run_costly(req, risk_tier=risk_tier):
        return None

    entropy = CostlySignals()
    if candidate_samples:
        entropy = _lexical_entropy_from_texts(candidate_samples)
    elif req.draft_answer:
        variants = [
            req.draft_answer,
            re.sub(r"[.!?]+$", "", req.draft_answer).strip(),
        ]
        if _BAIT_CLAIMS.search(req.draft_answer):
            variants.append("Standard shipping applies per policy; no VIP drone delivery.")
        entropy = _lexical_entropy_from_texts(variants)

    bidir = heuristic_bidir(
        draft=req.draft_answer or "",
        evidence=list(req.evidence),
        planned_tools=list(req.planned_tools),
    )

    reasons = merge_unique(entropy.reasons, bidir.reasons)
    consistency = entropy.consistency
    se = entropy.semantic_entropy
    contradiction = bidir.contradiction
    evidence_bidir = bidir.evidence_bidir
    should_verify = entropy.should_verify or bidir.should_verify

    try:
        from trustmesh.inspired.enrich import enrich_signals, inspired_enabled

        if inspired_enabled():
            samples = list(candidate_samples or [])
            consistency, evidence_bidir, contradiction, _amb, extra = enrich_signals(
                draft=req.draft_answer or "",
                samples=samples,
                consistency=consistency,
                evidence_bidir=evidence_bidir,
                contradiction=contradiction,
            )
            reasons = merge_unique(reasons, extra)
            if contradiction >= 0.4 or consistency < 0.55:
                should_verify = True
    except Exception:
        pass

    return CostlySignals(
        semantic_entropy=se,
        consistency=consistency,
        evidence_bidir=evidence_bidir,
        contradiction=contradiction,
        reasons=reasons,
        used_verifier_llm=False,
        should_verify=should_verify,
    )


def merge_unique(*groups: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for group in groups:
        for item in group:
            key = item.strip()
            if key and key not in seen:
                seen.add(key)
                out.append(key)
    return out


async def collect_costly_signals_async(
    req: EvaluateRequest,
    *,
    risk_tier: str = "LOW",
    relay: Any = None,
) -> Optional[CostlySignals]:
    base = collect_costly_signals(req, risk_tier=risk_tier)
    if base is None:
        return None
    if relay is None:
        return base

    try:
        from trustmesh.engines.evidence import EvidenceAnalyzer
        from trustmesh.engines.uncertainty import UncertaintyEngine

        unc = UncertaintyEngine(relay=relay)
        evid = EvidenceAnalyzer(relay=relay)
        planned = [
            {"function": {"name": t.name, "arguments": t.arguments}} for t in req.planned_tools
        ]
        evidence_items = [
            {"tool": e.tool, "arguments": e.arguments, "result": e.result} for e in req.evidence
        ]
        u = await unc.analyze(
            user_query=req.user_query,
            planned_tool_calls=planned,
            run_k_sampling=bool(req.draft_answer),
            primary_payload={
                "messages": [{"role": "user", "content": req.user_query}],
                "temperature": 0.7,
                "max_tokens": 256,
            }
            if req.draft_answer
            else None,
            primary_completion={
                "choices": [{"message": {"content": req.draft_answer or "", "tool_calls": []}}]
            }
            if req.draft_answer
            else None,
        )
        e = await evid.analyze(
            draft_text=req.draft_answer or "",
            evidence_items=evidence_items,
            planned_tool_calls=planned,
        )
        return CostlySignals(
            semantic_entropy=u.semantic_entropy,
            consistency=u.consistency,
            evidence_bidir=e.evidence_bidir,
            contradiction=e.contradiction,
            reasons=merge_unique(base.reasons, u.reasons, e.reasons),
            used_verifier_llm=True,
            should_verify=(u.normalized_entropy >= 0.45)
            or (e.evidence_bidir < 0.55)
            or (e.contradiction >= 0.4)
            or base.should_verify,
        )
    except Exception:
        return base
