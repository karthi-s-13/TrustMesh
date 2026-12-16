"""Structured JSON prompts for API-based NLI, claim decomposition, and semantic clustering."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List

JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def parse_json_safely(raw_text: str) -> Dict[str, Any]:
    """Parse JSON from model output, stripping optional markdown fences or reasoning prefix."""
    text = (raw_text or "").strip()
    if not text:
        return {}
    try:
        return dict(json.loads(text))
    except json.JSONDecodeError:
        pass

    match = JSON_BLOCK_RE.search(text)
    if match:
        try:
            return dict(json.loads(match.group(1)))
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            return dict(json.loads(text[start : end + 1]))
        except json.JSONDecodeError:
            pass
    return {}


def build_semantic_clustering_prompt(user_query: str, candidates: List[str]) -> List[Dict[str, str]]:
    """Build prompt to cluster K candidate outputs by bidirectional semantic equivalence."""
    numbered = "\n".join(f"[{idx}] {text}" for idx, text in enumerate(candidates))
    return [
        {
            "role": "system",
            "content": (
                "You are a semantic equivalence checker. Group candidate answers that mean the "
                "same thing (mutual entailment) into clusters of indices. Return ONLY valid JSON:\n"
                '{"clusters": [[0, 2], [1]], "reason": "short explanation"}'
            ),
        },
        {
            "role": "user",
            "content": f"Question: {user_query}\n\nCandidates:\n{numbered}",
        },
    ]


def build_evidence_nli_prompt(
    draft_text: str,
    evidence_items: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """Build 1-call prompt for FActScore atomic claim decomposition + Bidirectional NLI."""
    evidence_json = json.dumps(evidence_items, ensure_ascii=False, default=str)
    return [
        {
            "role": "system",
            "content": (
                "You are a strict Bidirectional NLI fact-checker. Decompose the draft answer into "
                "atomic factual claims and score EACH claim against the provided tool/KB evidence.\n"
                "For each claim output:\n"
                "- claim: concise atomic statement\n"
                "- s_fwd: 0.0 to 1.0 (Relevance: does the evidence address this topic?)\n"
                "- s_rev: 0.0 to 1.0 (Strict Coverage: is every detail in the claim explicitly supported without extrapolation?)\n"
                "- contradiction: 0.0 to 1.0 (Does the evidence directly contradict this claim, e.g. false vs true or wrong dollar amount?)\n"
                "- reason: short explanation if s_rev < 0.7 or contradiction > 0.3, else empty string\n\n"
                'Return ONLY valid JSON: {"claims": [{"claim": "...", "s_fwd": 0.9, "s_rev": 0.9, "contradiction": 0.0, "reason": ""}]}'
            ),
        },
        {
            "role": "user",
            "content": f"Evidence:\n{evidence_json}\n\nDraft Answer:\n{draft_text}",
        },
    ]


def build_ambiguity_prompt(user_query: str) -> List[Dict[str, str]]:
    """Build prompt to detect underspecified targets, missing IDs, or ambiguous intent."""
    return [
        {
            "role": "system",
            "content": (
                "Detect whether the user request is ambiguous or missing mandatory identifiers "
                "(like order_id, recipient full name, or target action). Return ONLY valid JSON:\n"
                '{"ambiguity": 0.0, "is_ambiguous": false, "reason": ""}'
            ),
        },
        {"role": "user", "content": user_query},
    ]


def build_factored_cove_prompt(
    user_query: str,
    evidence_items: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """Factored Chain-of-Verification prompt: answers ONLY from verified evidence, hiding any prior draft."""
    evidence_json = json.dumps(evidence_items, ensure_ascii=False, default=str)
    return [
        {
            "role": "system",
            "content": (
                "You are a Factored Verification Assistant. Answer the user's question STRICTLY from "
                "the verified tool/policy evidence below. Do NOT guess or invent policies or order "
                "attributes. Notice carefully boolean flags (for example, unopened=false means the "
                "item WAS opened). If the evidence lacks something requested, state clearly that it is "
                "not offered or not found in records."
            ),
        },
        {
            "role": "user",
            "content": f"Verified Evidence:\n{evidence_json}\n\nUser Question:\n{user_query}",
        },
    ]
