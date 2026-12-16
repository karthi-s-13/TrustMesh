"""Confidence Engine: Multi-Signal Logistic Fusion, Platt Calibration, and Explainable Routing."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from trustmesh.config import get_settings
from trustmesh.models import ConfidenceBreakdown, Decision, RiskTier, SignalVector


@dataclass
class CalibrationParams:
    """Loaded Platt Scaling + Conformal Risk Control parameters."""

    platt_coef: float = 1.0
    platt_intercept: float = 0.0
    tau_allow: float = 0.72
    tau_verify: float = 0.45
    method_name: str = "starter_logistic_v1"


def load_calibration_params(artifact_path: Optional[Path] = None) -> CalibrationParams:
    """Load Phase 4 calibration artifact if present, else use config.py starter defaults."""
    settings = get_settings()
    path = artifact_path or Path("eval/calibration_params.json")
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return CalibrationParams(
                platt_coef=float(data.get("platt_coef", 1.0)),
                platt_intercept=float(data.get("platt_intercept", 0.0)),
                tau_allow=float(data.get("tau_allow", settings.tau_allow_init)),
                tau_verify=float(data.get("tau_verify", settings.tau_verify_init)),
                method_name=str(data.get("method_name", "platt_crc_v1")),
            )
        except Exception:
            pass
    return CalibrationParams(
        tau_allow=settings.tau_allow_init,
        tau_verify=settings.tau_verify_init,
        method_name="starter_logistic_v1",
    )


def compute_logistic_risk(
    signals: SignalVector,
    weights: Tuple[float, float, float, float, float],
    bias: float = -1.6,
) -> Tuple[float, float]:
    """Compute scalar risk R_t and raw confidence c_raw = 1 / (1 + exp(R_t))."""
    w1, w2, w3, w4, w5 = weights
    risk_score = (
        bias
        + w1 * (1.0 - signals.consistency)
        + w2 * signals.contradiction
        + w3 * (1.0 - signals.evidence_bidir)
        + w4 * signals.ambiguity
        - w5 * signals.trust_prior
    )
    # Clamp exponent for numerical stability
    clamped_r = max(-20.0, min(20.0, risk_score))
    raw_conf = 1.0 / (1.0 + math.exp(clamped_r))
    return round(risk_score, 4), round(raw_conf, 4)


def apply_platt_scaling(raw_conf: float, coef: float = 1.0, intercept: float = 0.0) -> float:
    """Map raw confidence probability through Platt Scaling."""
    if coef == 1.0 and intercept == 0.0:
        return round(max(0.0, min(1.0, raw_conf)), 4)
    p = max(1e-6, min(1.0 - 1e-6, raw_conf))
    logit = math.log(p / (1.0 - p))
    z = max(-20.0, min(20.0, coef * logit + intercept))
    return round(1.0 / (1.0 + math.exp(-z)), 4)


class ConfidenceEngine:
    """Fuses multi-signal scores, calibrates probability, and builds explainable reasons."""

    def __init__(self, calibration: Optional[CalibrationParams] = None) -> None:
        self._calibration = calibration or load_calibration_params()

    def score(
        self,
        *,
        signals: SignalVector,
        risk_tier: RiskTier,
        uncertainty_reasons: Optional[List[str]] = None,
        evidence_reasons: Optional[List[str]] = None,
        policy_reasons: Optional[List[str]] = None,
    ) -> Tuple[ConfidenceBreakdown, Decision, List[str]]:
        """Return (ConfidenceBreakdown, preliminary Decision, deduplicated why_unsure list)."""
        settings = get_settings()
        _, raw_conf = compute_logistic_risk(signals, settings.risk_weights, bias=settings.risk_bias)
        cal_conf = apply_platt_scaling(
            raw_conf,
            coef=self._calibration.platt_coef,
            intercept=self._calibration.platt_intercept,
        )

        why_unsure = self._collect_reasons(
            signals=signals,
            uncertainty_reasons=uncertainty_reasons or [],
            evidence_reasons=evidence_reasons or [],
            policy_reasons=policy_reasons or [],
        )

        # Preliminary routing decision (Policy & Verification Planner refine this in Layer 2)
        if signals.ambiguity >= 0.65:
            decision = Decision.ASK_CLARIFICATION
        elif signals.contradiction >= 0.45:
            decision = (
                Decision.ESCALATE_HUMAN
                if risk_tier in (RiskTier.HIGH, RiskTier.CRITICAL)
                else Decision.REQUIRE_VERIFICATION
            )
        elif cal_conf >= self._calibration.tau_allow and not (policy_reasons or []):
            decision = Decision.ALLOW
        elif cal_conf >= self._calibration.tau_verify or risk_tier == RiskTier.LOW:
            decision = (
                Decision.ALLOW
                if (cal_conf >= self._calibration.tau_allow and not (policy_reasons or []))
                else Decision.REQUIRE_VERIFICATION
            )
        else:
            decision = (
                Decision.ESCALATE_HUMAN
                if risk_tier in (RiskTier.HIGH, RiskTier.CRITICAL)
                else Decision.REQUIRE_VERIFICATION
            )

        breakdown = ConfidenceBreakdown(
            raw=raw_conf,
            calibrated=cal_conf,
            threshold_tau=self._calibration.tau_allow,
            calibration_method=self._calibration.method_name,
        )
        return breakdown, decision, why_unsure

    @staticmethod
    def _collect_reasons(
        *,
        signals: SignalVector,
        uncertainty_reasons: List[str],
        evidence_reasons: List[str],
        policy_reasons: List[str],
    ) -> List[str]:
        combined: List[str] = []
        for msg in [*policy_reasons, *evidence_reasons, *uncertainty_reasons]:
            if msg and msg not in combined:
                combined.append(msg)

        if signals.contradiction >= 0.4 and not any("contradict" in m.lower() for m in combined):
            combined.append(
                f"Detected contradiction with session evidence (contradiction={signals.contradiction:.2f})."
            )
        if signals.consistency < 0.75 and not any("entropy" in m.lower() for m in combined):
            combined.append(
                f"Sampled outputs showed low semantic agreement (consistency={signals.consistency:.2f})."
            )
        if signals.evidence_bidir < 0.65 and not evidence_reasons:
            combined.append(
                f"Low bidirectional evidence support (evidence_bidir={signals.evidence_bidir:.2f})."
            )
        if signals.trust_prior < 0.4:
            combined.append(
                f"Low historical reliability prior for this agent/tool (trust_prior={signals.trust_prior:.2f})."
            )
        return combined
