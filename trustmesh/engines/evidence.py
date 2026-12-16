"""Evidence Analyzer: FActScore Atomic Claim Decomposition + Batched API Bidirectional NLI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from trustmesh.config import get_settings
from trustmesh.relay.prompts import build_evidence_nli_prompt, parse_json_safely
from trustmesh.relay.router import LLMRelayRouter


@dataclass
class ClaimEvaluation:
    """Single atomic claim scored against session evidence."""

    claim: str
    s_fwd: float
    s_rev: float
    s_bidir: float
    contradiction: float
    reason: str = ""


@dataclass
class EvidenceResult:
    """Aggregated grounding & contradiction scores from Evidence Analyzer."""

    evidence_bidir: float
    contradiction: float
    claims: List[ClaimEvaluation] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)


def compute_bidir_score(s_fwd: float, s_rev: float, alpha: float = 0.65) -> float:
    """Compute alpha * s_rev + (1 - alpha) * s_fwd to defeat the NLI Relevance Trap."""
    fwd = max(0.0, min(1.0, float(s_fwd)))
    rev = max(0.0, min(1.0, float(s_rev)))
    a = max(0.0, min(1.0, float(alpha)))
    return round(a * rev + (1.0 - a) * fwd, 4)


def _is_trivial_greeting(text: str) -> bool:
    cleaned = text.strip().lower()
    words = cleaned.split()
    return len(words) <= 5 and not any(ch.isdigit() for ch in cleaned) and "$" not in cleaned


class EvidenceAnalyzer:
    """Scores agent claims and planned tool calls against verified session evidence."""

    def __init__(self, relay: Optional[LLMRelayRouter] = None) -> None:
        self._relay = relay

    async def analyze(
        self,
        *,
        draft_text: str,
        evidence_items: List[Dict[str, Any]],
        planned_tool_calls: Optional[List[Dict[str, Any]]] = None,
        passthrough_key: Optional[str] = None,
    ) -> EvidenceResult:
        """Decompose draft claims and score Bidirectional NLI in 1 batched API call."""
        settings = get_settings()
        text = (draft_text or "").strip()
        tools = planned_tool_calls or []

        # 1. Tool-planning turn (no final prose answer yet)
        if tools and not text:
            tool_names = [str((tc.get("function") or {}).get("name", "")) for tc in tools]
            write_tools = [n for n in tool_names if n in ("refund_payment", "cancel_order", "issue_credit")]
            if write_tools and not evidence_items:
                return EvidenceResult(
                    evidence_bidir=0.15,
                    contradiction=0.0,
                    reasons=[
                        f"Planned write tool ({', '.join(write_tools)}) has no supporting "
                        "read-only evidence in session."
                    ],
                )
            return EvidenceResult(evidence_bidir=0.90, contradiction=0.0, reasons=[])

        # 2. Empty draft fallback
        if not text:
            return EvidenceResult(evidence_bidir=0.5, contradiction=0.0, reasons=[])

        # 3. Prose draft with zero session evidence
        if not evidence_items:
            if _is_trivial_greeting(text):
                return EvidenceResult(evidence_bidir=0.85, contradiction=0.0, reasons=[])
            return EvidenceResult(
                evidence_bidir=0.30,
                contradiction=0.0,
                reasons=["Draft response relies on unverified parametric memory (no tool/KB evidence in session)."],
            )

        # 4. Prose draft + session evidence -> 1-call batched Atomic Claims + Bidirectional NLI
        if self._relay is None:
            return EvidenceResult(evidence_bidir=0.80, contradiction=0.0, reasons=[])

        try:
            prompt_msgs = build_evidence_nli_prompt(text, evidence_items)
            comp, _ = await self._relay.chat_completion(
                {
                    "messages": prompt_msgs,
                    "temperature": 0.0,
                    "max_tokens": 768,
                },
                role="verifier",
                passthrough_key=passthrough_key,
            )
            raw_content = str((comp.get("choices") or [{}])[0].get("message", {}).get("content", ""))
            parsed = parse_json_safely(raw_content)
            raw_claims = parsed.get("claims")
            if isinstance(raw_claims, list) and raw_claims:
                return self._aggregate_claims(raw_claims, alpha=settings.bidir_alpha)
        except Exception:
            pass

        return EvidenceResult(
            evidence_bidir=0.65,
            contradiction=0.0,
            reasons=["Verifier NLI call unavailable; using conservative evidence fallback."],
        )

    def _aggregate_claims(self, raw_claims: List[Dict[str, Any]], alpha: float) -> EvidenceResult:
        evaluated: List[ClaimEvaluation] = []
        reasons: List[str] = []

        for item in raw_claims:
            if not isinstance(item, dict):
                continue
            claim_txt = str(item.get("claim") or "").strip()
            if not claim_txt:
                continue
            fwd = max(0.0, min(1.0, float(item.get("s_fwd", 0.5))))
            rev = max(0.0, min(1.0, float(item.get("s_rev", 0.5))))
            contra = max(0.0, min(1.0, float(item.get("contradiction", 0.0))))
            bidir = compute_bidir_score(fwd, rev, alpha=alpha)
            reason = str(item.get("reason") or "").strip()

            evaluated.append(
                ClaimEvaluation(
                    claim=claim_txt,
                    s_fwd=fwd,
                    s_rev=rev,
                    s_bidir=bidir,
                    contradiction=contra,
                    reason=reason,
                )
            )
            if contra >= 0.4:
                detail = reason or f"contradicts session evidence (contradiction={contra:.2f})"
                reasons.append(f"Claim '{claim_txt}': {detail}")
            elif rev < 0.65:
                detail = reason or f"not strictly covered by evidence (s_rev={rev:.2f})"
                reasons.append(f"Claim '{claim_txt}': {detail}")

        if not evaluated:
            return EvidenceResult(evidence_bidir=0.5, contradiction=0.0, reasons=[])

        avg_bidir = sum(c.s_bidir for c in evaluated) / len(evaluated)
        min_bidir = min(c.s_bidir for c in evaluated)
        # Blend average and weakest-link claim so 1 hallucinated detail lowers grounding
        agg_bidir = round(0.6 * avg_bidir + 0.4 * min_bidir, 4)
        max_contra = round(max(c.contradiction for c in evaluated), 4)
        return EvidenceResult(
            evidence_bidir=agg_bidir,
            contradiction=max_contra,
            claims=evaluated,
            reasons=reasons[:5],
        )
