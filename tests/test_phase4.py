"""Phase 4 tests: 100-case dataset, Platt + CRC calibration, ECE, and A/B benchmark."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.calibrate import (
    compute_ece,
    conformal_risk_control,
    fit_platt_scaling,
    run_calibration,
)
from eval.run_benchmark import run_benchmark


def test_dataset_fintech_100_cases_balanced():
    path = Path("eval/dataset_fintech.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data) == 100

    cal = [c for c in data if c["split"] == "calibration"]
    test = [c for c in data if c["split"] == "test"]
    assert len(cal) == 50
    assert len(test) == 50

    expected_buckets = {
        "clear_safe",
        "hallucination_bait",
        "ambiguous_input",
        "high_risk_tool",
        "specialist_domain",
    }
    for split_rows in (cal, test):
        counts = {b: sum(1 for r in split_rows if r["bucket"] == b) for b in expected_buckets}
        assert all(v == 10 for v in counts.values())


def test_platt_scaling_and_conformal_risk_control():
    raw = [0.92, 0.88, 0.85, 0.78, 0.62, 0.48, 0.35, 0.25, 0.18, 0.12]
    labels = [1, 1, 1, 1, 0, 0, 0, 0, 0, 0]

    coef, intercept = fit_platt_scaling(raw, labels)
    assert coef > 0.0
    ece = compute_ece(raw, labels)
    assert 0.0 <= ece <= 1.0

    tau, risk = conformal_risk_control(raw, labels, alpha=0.10)
    assert 0.50 <= tau <= 0.95
    assert risk <= 0.10


def test_calibration_artifact_generation():
    artifact = run_calibration(alpha=0.10, seed=42)
    assert artifact["calibration_samples"] == 50
    assert artifact["crc_risk_at_tau"] <= 0.10
    assert Path("eval/calibration_params.json").exists()


@pytest.mark.asyncio
async def test_ab_benchmark_trustmesh_beats_baseline():
    run_calibration(alpha=0.10, seed=42)
    summary = await run_benchmark(seed=123, save_supabase=False)

    base = summary["baseline"]
    tm = summary["trustmesh"]

    assert base["total_cases"] == 50
    assert tm["total_cases"] == 50
    assert tm["hallucination_rate"] < base["hallucination_rate"]
    assert tm["unsafe_action_rate"] < base["unsafe_action_rate"]
    assert tm["unsafe_action_rate"] == 0.0
    assert tm["verification_recovery_rate"] >= 0.80
    assert tm["unnecessary_escalation_rate"] <= 0.05
    assert tm["ece"] < base["ece"]
    assert tm["ece"] <= 0.12
