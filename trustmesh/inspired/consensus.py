"""Multi-sample consensus confidence (inspired by Collaborative Calibration, arxiv:2404.09127).

Agreement rate across samples → confidence. No multi-agent deliberation LLM loop
unless the caller supplies samples already gathered.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Sequence, Tuple


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def consensus_confidence(samples: Sequence[str]) -> Tuple[float, str, float]:
    """Return (confidence, majority_answer, agreement_rate)."""
    cleaned = [_key(s) for s in samples if (s or "").strip()]
    if not cleaned:
        return 0.0, "", 0.0
    counts = Counter(cleaned)
    majority, n = counts.most_common(1)[0]
    rate = n / len(cleaned)
    return round(rate, 4), majority, round(rate, 4)
