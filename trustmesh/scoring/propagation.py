"""Uncertainty propagation helpers (spec §4.4)."""

from __future__ import annotations


def next_propagated(
    *,
    inherited_uncertainty: float,
    calibrated_confidence: float,
    forced_cautious: bool = False,
) -> float:
    step_uncertainty = max(0.0, min(1.0, 1.0 - calibrated_confidence))
    inherited = max(0.0, min(1.0, inherited_uncertainty))
    combined = max(inherited, step_uncertainty)
    if forced_cautious:
        combined = max(combined, 0.55)
    if inherited > 0.0:
        combined = max(combined, min(1.0, 0.5 * inherited + 0.5 * step_uncertainty))
    return round(combined, 4)


def dampen_confidence(calibrated: float, inherited_uncertainty: float) -> float:
    if inherited_uncertainty <= 0.0:
        return calibrated
    pull = 1.0 - (0.6 * inherited_uncertainty)
    return round(max(0.0, min(1.0, calibrated * pull)), 4)
