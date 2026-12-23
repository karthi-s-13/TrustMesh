"""Discrete (black-box) semantic entropy — Farquhar/Kuhn style, no HF/torch.

Inspired by:
  - lorenzkuhn/semantic_uncertainty (MIT)
  - userTogrul/.../methods/semantic_entropy (MIT)
  - Nature 2024 discrete estimator when log-probs unavailable

Uses lexical equivalence as the default oracle (0 LLM). Pass a custom
`entails(a, b) -> bool` for bidirectional NLI clustering when you have a judge.
"""

from __future__ import annotations

import math
import re
from typing import Callable, List, Optional, Sequence, Tuple


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def cluster_by_lexical_equivalence(samples: Sequence[str]) -> List[List[int]]:
    groups: dict[str, List[int]] = {}
    for i, s in enumerate(samples):
        groups.setdefault(_norm(s), []).append(i)
    return list(groups.values())


def cluster_by_bidirectional_entailment(
    samples: Sequence[str],
    entails: Callable[[str, str], bool],
) -> List[List[int]]:
    """Greedy bidirectional entailment clustering (Nature / semantic_uncertainty)."""
    n = len(samples)
    assigned = [-1] * n
    clusters: List[List[int]] = []
    for i in range(n):
        if assigned[i] >= 0:
            continue
        cluster = [i]
        assigned[i] = len(clusters)
        for j in range(i + 1, n):
            if assigned[j] >= 0:
                continue
            a, b = samples[i], samples[j]
            if entails(a, b) and entails(b, a):
                cluster.append(j)
                assigned[j] = assigned[i]
        clusters.append(cluster)
    return clusters


def discrete_semantic_entropy(
    samples: Sequence[str],
    *,
    entails: Optional[Callable[[str, str], bool]] = None,
) -> Tuple[float, float, float, List[List[int]]]:
    """Return (raw_entropy, normalized_entropy, consistency, clusters)."""
    cleaned = [s for s in samples if (s or "").strip()]
    if len(cleaned) <= 1:
        return 0.0, 0.0, 1.0, [list(range(len(cleaned)))] if cleaned else []

    clusters = (
        cluster_by_bidirectional_entailment(cleaned, entails)
        if entails is not None
        else cluster_by_lexical_equivalence(cleaned)
    )
    n = len(cleaned)
    entropy = 0.0
    for c in clusters:
        if not c:
            continue
        p = len(c) / n
        entropy -= p * math.log(p)
    max_h = math.log(n) if n > 1 else 1.0
    norm = min(1.0, entropy / max_h) if max_h > 0 else 0.0
    consistency = max(0.0, 1.0 - norm)
    return round(entropy, 4), round(norm, 4), round(consistency, 4), clusters
