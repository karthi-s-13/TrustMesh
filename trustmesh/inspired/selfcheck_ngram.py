"""SelfCheckGPT-style n-gram consistency (inspired by potsawee/selfcheckgpt, MIT).

Compares draft tokens against other samples — 0 LLM calls, black-box.
High score = more hallucinated / unsupported by samples (contradiction-like).
"""

from __future__ import annotations

import re
from typing import Sequence


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2}


def selfcheck_ngram_score(draft: str, samples: Sequence[str]) -> float:
    """Return inconsistency in [0, 1]. 0 = fully covered by samples; 1 = unsupported."""
    draft_tok = _tokens(draft)
    if not draft_tok:
        return 0.0
    if not samples:
        return 0.5
    support = set()
    for s in samples:
        support |= _tokens(s)
    if not support:
        return 0.5
    covered = sum(1 for t in draft_tok if t in support)
    return round(1.0 - (covered / len(draft_tok)), 4)
