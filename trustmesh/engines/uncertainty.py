"""Uncertainty Engine: Discrete Semantic Entropy (SE), R2C perturbation, and ambiguity detection."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from trustmesh.config import get_settings
from trustmesh.relay.prompts import build_semantic_clustering_prompt, parse_json_safely
from trustmesh.relay.router import LLMRelayRouter

ORDER_ID_RE = re.compile(r"(?:#|order\s*(?:id|number|#)?\s*[:#]?\s*)(\d{3,})", re.IGNORECASE)
ACTION_WITHOUT_ID_RE = re.compile(
    r"\b(cancel|refund|return|modify|exchange|track)\b.*\b(order|purchase|item|package)\b",
    re.IGNORECASE,
)


@dataclass
class UncertaintyResult:
    """Output of the Uncertainty Engine."""

    semantic_entropy: float
    normalized_entropy: float
    consistency: float
    ambiguity: float
    cluster_count: int
    sample_count: int
    reasons: List[str] = field(default_factory=list)


def compute_discrete_semantic_entropy(clusters: List[List[int]], total_samples: int) -> Tuple[float, float]:
    """Compute Discrete Shannon Entropy H[C|x] and normalized entropy in [0.0, 1.0]."""
    if total_samples <= 1 or not clusters:
        return 0.0, 0.0

    entropy = 0.0
    for cluster in clusters:
        if not cluster:
            continue
        p = len(cluster) / total_samples
        if p > 0.0:
            entropy -= p * math.log(p)

    max_entropy = math.log(total_samples)
    norm_entropy = min(1.0, entropy / max_entropy) if max_entropy > 0.0 else 0.0
    return round(entropy, 4), round(norm_entropy, 4)


def detect_input_ambiguity(
    user_query: str,
    planned_tool_calls: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[float, List[str]]:
    """Fast deterministic ambiguity check for missing IDs, vague targets, or underspecified args."""
    query = (user_query or "").strip()
    reasons: List[str] = []
    score = 0.0

    # Check if user asks to cancel/refund/track an order without specifying an order ID
    has_order_id = bool(ORDER_ID_RE.search(query))
    if ACTION_WITHOUT_ID_RE.search(query) and not has_order_id:
        score = max(score, 0.75)
        reasons.append("Request references an order action without an explicit order_id.")

    # Check underspecified tool call arguments (e.g., missing order_id or short single-token payee)
    for tc in planned_tool_calls or []:
        fn = tc.get("function") or {}
        name = fn.get("name", "")
        raw_args = fn.get("arguments", "{}")
        args = parse_json_safely(raw_args) if isinstance(raw_args, str) else (raw_args or {})
        if name in ("cancel_order", "refund_payment", "get_order") and not str(args.get("order_id", "")).strip():
            score = max(score, 0.85)
            reasons.append(f"Planned tool '{name}' is missing required 'order_id'.")
        if name == "refund_payment":
            payee = str(args.get("payee", "")).strip()
            if payee and len(payee.split()) < 2:
                score = max(score, 0.55)
                reasons.append(f"Recipient '{payee}' is ambiguous (full name/account not specified).")

    return round(min(1.0, score), 4), reasons


def _extract_choice_signature(completion: Dict[str, Any]) -> str:
    """Extract comparable text or tool-call signature from an OpenAI completion response."""
    msg = (completion.get("choices") or [{}])[0].get("message") or {}
    tool_calls = msg.get("tool_calls") or []
    if tool_calls:
        parts = []
        for tc in tool_calls:
            fn = tc.get("function") or {}
            parts.append(f"TOOL:{fn.get('name')}({fn.get('arguments', '')})")
        return " | ".join(parts)
    return str(msg.get("content") or "").strip()


def _fallback_lexical_clusters(candidates: List[str]) -> List[List[int]]:
    """Fallback grouping by normalized string equality if verifier API is unavailable."""
    groups: Dict[str, List[int]] = {}
    for idx, text in enumerate(candidates):
        key = re.sub(r"\s+", " ", text.lower().strip())
        groups.setdefault(key, []).append(idx)
    return list(groups.values())


class UncertaintyEngine:
    """Computes Discrete Semantic Entropy (K-sampling) + input ambiguity."""

    def __init__(self, relay: Optional[LLMRelayRouter] = None) -> None:
        self._relay = relay

    async def analyze(
        self,
        *,
        user_query: str,
        primary_payload: Optional[Dict[str, Any]] = None,
        primary_completion: Optional[Dict[str, Any]] = None,
        planned_tool_calls: Optional[List[Dict[str, Any]]] = None,
        run_k_sampling: bool = False,
        passthrough_key: Optional[str] = None,
    ) -> UncertaintyResult:
        """Analyze input ambiguity and (when gated) run K-sample Discrete Semantic Entropy."""
        settings = get_settings()
        ambiguity, reasons = detect_input_ambiguity(user_query, planned_tool_calls)

        if not run_k_sampling or self._relay is None or primary_payload is None:
            return UncertaintyResult(
                semantic_entropy=0.0,
                normalized_entropy=0.0,
                consistency=1.0,
                ambiguity=ambiguity,
                cluster_count=1,
                sample_count=1,
                reasons=reasons,
            )

        # Sample K candidates (reuse primary completion as sample 0 + sample K-1 in parallel)
        k = max(2, settings.k_samples)
        extra_needed = k - 1 if primary_completion is not None else k
        sampled_results = await self._relay.sample_k(
            primary_payload,
            k=extra_needed,
            role="fast_sampler",
            passthrough_key=passthrough_key,
        )
        completions: List[Dict[str, Any]] = []
        if primary_completion is not None:
            completions.append(primary_completion)
        completions.extend(comp for comp, _ in sampled_results)

        signatures = [_extract_choice_signature(c) for c in completions]
        clusters = await self._cluster_candidates(user_query, signatures, passthrough_key)
        se, norm_se = compute_discrete_semantic_entropy(clusters, len(signatures))
        consistency = round(max(0.0, 1.0 - norm_se), 4)

        if len(clusters) > 1:
            reasons.append(
                f"{len(signatures)} sampled outputs split into {len(clusters)} meaning clusters "
                f"(Semantic Entropy = {se:.2f})."
            )

        return UncertaintyResult(
            semantic_entropy=se,
            normalized_entropy=norm_se,
            consistency=consistency,
            ambiguity=ambiguity,
            cluster_count=len(clusters),
            sample_count=len(signatures),
            reasons=reasons,
        )

    async def _cluster_candidates(
        self,
        user_query: str,
        candidates: List[str],
        passthrough_key: Optional[str] = None,
    ) -> List[List[int]]:
        """Cluster candidate texts by bidirectional equivalence via verifier API (with fallback)."""
        if len(set(c.strip().lower() for c in candidates)) <= 1:
            return [list(range(len(candidates)))]

        if self._relay is None:
            return _fallback_lexical_clusters(candidates)

        try:
            prompt_msgs = build_semantic_clustering_prompt(user_query, candidates)
            comp, _ = await self._relay.chat_completion(
                {
                    "messages": prompt_msgs,
                    "temperature": 0.0,
                    "max_tokens": 512,
                },
                role="verifier",
                passthrough_key=passthrough_key,
            )
            content = str((comp.get("choices") or [{}])[0].get("message", {}).get("content", ""))
            parsed = parse_json_safely(content)
            raw_clusters = parsed.get("clusters")
            if isinstance(raw_clusters, list) and raw_clusters:
                valid_indices = set(range(len(candidates)))
                seen = set()
                cleaned: List[List[int]] = []
                for group in raw_clusters:
                    if isinstance(group, list):
                        pts = [int(i) for i in group if isinstance(i, int) and i in valid_indices and i not in seen]
                        if pts:
                            cleaned.append(pts)
                            seen.update(pts)
                for missing in sorted(valid_indices - seen):
                    cleaned.append([missing])
                if cleaned:
                    return cleaned
        except Exception:
            pass

        return _fallback_lexical_clusters(candidates)
