"""Opt-in research-inspired scorers. Default evaluate path does not import these."""

from trustmesh.inspired.margin_risk import MarginRiskResult, score_margin_risk
from trustmesh.inspired.discrete_se import discrete_semantic_entropy, cluster_by_lexical_equivalence
from trustmesh.inspired.ece import expected_calibration_error
from trustmesh.inspired.selfcheck_ngram import selfcheck_ngram_score
from trustmesh.inspired.consensus import consensus_confidence
from trustmesh.inspired.reflection import ReflectionDecision, reflect_or_pass

__all__ = [
    "MarginRiskResult",
    "score_margin_risk",
    "discrete_semantic_entropy",
    "cluster_by_lexical_equivalence",
    "expected_calibration_error",
    "selfcheck_ngram_score",
    "consensus_confidence",
    "ReflectionDecision",
    "reflect_or_pass",
]
