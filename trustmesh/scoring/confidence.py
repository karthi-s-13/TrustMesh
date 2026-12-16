"""Signal fusion, calibration, and route selection."""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from trustmesh.config import get_settings
from trustmesh.contracts.enums import Route
from trustmesh.contracts.evaluate import ConfidenceBlock, SignalBlock
from trustmesh.scoring.propagation import dampen_confidence


@lru_cache
def _calibration() -> Tuple[float, float, float, float, str]:
    settings = get_settings()
    path = Path("eval/calibration_params.json")
    coef, intercept = 1.0, 0.0
    tau_allow = settings.tau_allow_init
    tau_verify = settings.tau_verify_init
    method = "logistic_platt"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            coef = float(data.get("platt_coef", 1.0))
            intercept = float(data.get("platt_intercept", 0.0))
            tau_allow = float(data.get("tau_allow", tau_allow))
            tau_verify = float(data.get("tau_verify", tau_verify))
            method = str(data.get("method_name", method))
        except Exception:
            pass
    return coef, intercept, tau_allow, tau_verify, method


def apply_platt(raw_conf: float, coef: float, intercept: float) -> float:
    if coef == 1.0 and intercept == 0.0:
        return round(max(0.0, min(1.0, raw_conf)), 4)
    p = max(1e-6, min(1.0 - 1e-6, raw_conf))
    logit = math.log(p / (1.0 - p))
    z = max(-20.0, min(20.0, coef * logit + intercept))
    return round(1.0 / (1.0 + math.exp(-z)), 4)


def _logistic_raw(signals: SignalBlock) -> Tuple[float, float]:
    settings = get_settings()
    w1, w2, w3, w4, w5 = settings.risk_weights
    risk = (
        settings.risk_bias
        + w1 * (1.0 - signals.consistency)
        + w2 * signals.contradiction
        + w3 * (1.0 - signals.evidence_bidir)
        + w4 * signals.ambiguity
        + 1.2 * signals.inherited_uncertainty
        - w5 * signals.trust_prior
    )
    clamped = max(-20.0, min(20.0, risk))
    raw = 1.0 / (1.0 + math.exp(clamped))
    return round(risk, 4), round(raw, 4)


def fuse_and_route(
    signals: SignalBlock,
    *,
    forced_route: Optional[Route] = None,
    risk_tier: str = "LOW",
) -> Tuple[ConfidenceBlock, Route]:
    coef, intercept, tau_allow, tau_verify, method = _calibration()
    _, raw = _logistic_raw(signals)
    calibrated = apply_platt(raw, coef, intercept)
    calibrated = dampen_confidence(calibrated, signals.inherited_uncertainty)
    conf = ConfidenceBlock(
        raw=raw,
        calibrated=calibrated,
        threshold_tau=tau_allow,
        method=method,
    )
    if forced_route is not None:
        return conf, forced_route

    tier = risk_tier.upper()
    if calibrated >= tau_allow:
        return conf, Route.ANSWER
    if calibrated >= tau_verify:
        return conf, Route.VERIFY
    if tier in {"HIGH", "CRITICAL"}:
        return conf, Route.ESCALATE
    return conf, Route.VERIFY


def default_signals(
    *,
    inherited_uncertainty: float = 0.0,
    ambiguity: float = 0.0,
    evidence_bidir: float = 1.0,
    contradiction: float = 0.0,
    consistency: float = 1.0,
    trust_prior: float = 0.5,
) -> SignalBlock:
    return SignalBlock(
        semantic_entropy=0.0,
        consistency=consistency,
        evidence_bidir=evidence_bidir,
        contradiction=contradiction,
        ambiguity=ambiguity,
        trust_prior=trust_prior,
        inherited_uncertainty=inherited_uncertainty,
    )


def merge_reasons(*groups: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for group in groups:
        for item in group:
            key = item.strip()
            if key and key not in seen:
                seen.add(key)
                out.append(key)
    return out
