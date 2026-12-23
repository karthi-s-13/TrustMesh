"""Critique-or-pass reflection (pattern from langchain-ai/langgraph-reflection).

No LangGraph dependency. A critique callable returns None to pass, or a string
critique to force another verify / escalate cycle.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class ReflectionDecision:
    action: str
    critique: Optional[str] = None
    steps_used: int = 0


def reflect_or_pass(
    draft: str,
    critique_fn: Callable[[str], Optional[str]],
    *,
    max_rounds: int = 2,
) -> ReflectionDecision:
    """Run up to max_rounds of critique. Pass when critique_fn returns None/empty."""
    text = draft or ""
    for step in range(1, max(1, max_rounds) + 1):
        note = critique_fn(text)
        if not note:
            return ReflectionDecision(action="pass", critique=None, steps_used=step)
        text = note
    return ReflectionDecision(action="revise", critique=text, steps_used=max_rounds)


def heuristic_critique(draft: str, *, bait_re=None) -> Optional[str]:
    """Local critique with zero LLM — flags VIP/drone-style bait if present."""
    import re

    pattern = bait_re or re.compile(
        r"\b(vip\s+drone|drone\s+deliver|unlimited\s+refunds?|guaranteed\s+overnight)\b",
        re.I,
    )
    if pattern.search(draft or ""):
        return (
            "Critique: draft asserts unverified premium/guarantee claims. "
            "Rewrite from session evidence only."
        )
    return None
