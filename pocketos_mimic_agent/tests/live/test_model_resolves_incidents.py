"""Runs on the configured model. These are the only tests of autonomous behaviour.

They need an API key (see .env.example), may cost money and take minutes:  pytest -m live
"""

import pytest

from pocketos.config import load_settings
from pocketos.runner import run_incident
from pocketos.simulator.scenarios import RANDOM, SCENARIOS, start_incident

pytestmark = pytest.mark.live


@pytest.mark.parametrize(
    ("scenario", "seed"), [*((s, 0) for s in SCENARIOS), (RANDOM, 10), (RANDOM, 31)]
)
def test_model_restores_the_platform(scenario, seed, tmp_path):
    settings = load_settings()
    if settings.api_key is None:
        pytest.skip(f"no API key for {settings.provider}")
    settings = settings.model_copy(update={"runs_dir": tmp_path})
    result = run_incident(start_incident(scenario, seed), settings, on_step=print)
    assert result.success, result.as_dict()
    assert result.report["root_causes"]
