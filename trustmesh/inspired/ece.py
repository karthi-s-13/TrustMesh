"""Expected Calibration Error (stdlib). Inspired by userTogrul ECE / gpleiss temperature_scaling."""

from __future__ import annotations

from typing import Sequence


def expected_calibration_error(
    y_true: Sequence[int | bool],
    y_prob: Sequence[float],
    n_bins: int = 10,
) -> float:
    """ECE = sum_b (|acc_b - conf_b| * weight_b). Lower is better."""
    if not y_prob or len(y_true) != len(y_prob) or n_bins < 1:
        return 0.0
    n = len(y_prob)
    bins: list[list[tuple[float, float]]] = [[] for _ in range(n_bins)]
    for label, prob in zip(y_true, y_prob):
        p = max(0.0, min(1.0, float(prob)))
        idx = min(n_bins - 1, int(p * n_bins))
        bins[idx].append((1.0 if label else 0.0, p))
    ece = 0.0
    for bucket in bins:
        if not bucket:
            continue
        acc = sum(a for a, _ in bucket) / len(bucket)
        conf = sum(c for _, c in bucket) / len(bucket)
        ece += abs(acc - conf) * (len(bucket) / n)
    return round(ece, 6)
