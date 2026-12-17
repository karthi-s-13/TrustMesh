from trustmesh.inspired import (
    consensus_confidence,
    discrete_semantic_entropy,
    expected_calibration_error,
    reflect_or_pass,
    score_margin_risk,
    selfcheck_ngram_score,
)
from trustmesh.inspired.reflection import heuristic_critique


def test_margin_risk_defers_on_narrow_margin_plus_hedging():
    r = score_margin_risk(
        "It seems fine but maybe not?",
        confidence=0.91,
        scores={"pos": 0.91, "neg": 0.85},
    )
    assert r.decision == "needs_human_review"
    assert "low_margin" in r.risk_signals


def test_discrete_se_disagreement():
    se, norm, cons, clusters = discrete_semantic_entropy(
        ["refund 100", "refund 100", "cancel the order instead"]
    )
    assert len(clusters) >= 2
    assert norm > 0.0
    assert cons < 1.0


def test_ece_perfectly_calibrated():
    ece = expected_calibration_error([1, 1, 0, 0], [0.9, 0.8, 0.2, 0.1], n_bins=2)
    assert ece < 0.2


def test_selfcheck_and_consensus():
    assert selfcheck_ngram_score("vip drone delivery tonight", ["standard shipping only"]) > 0.3
    conf, maj, rate = consensus_confidence(["yes", "yes", "no"])
    assert maj == "yes" and rate > 0.5


def test_reflection_heuristic():
    assert heuristic_critique("We offer VIP drone delivery") is not None
    d = reflect_or_pass("ok", lambda _: None)
    assert d.action == "pass"
