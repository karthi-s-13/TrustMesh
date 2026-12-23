"""The switch from Gemini to Groq in the middle of an incident, with the real providers.

Gemini answers the first turns. Then its keys are made invalid in this process only, so Gemini
really rejects them and Groq has to go on with the real history. `.env` is not touched. Needs
keys for both providers and uses the light models:  pytest -m live tests/live/test_switch_to_groq.py
"""

import pytest
from pydantic import SecretStr

from pocketos.config import load_settings
from pocketos.responder import build_llm
from pocketos.runner import run_incident
from pocketos.simulator.scenarios import start_incident

pytestmark = pytest.mark.live
GEMINI_ACTIONS = 4


def invalidate_after(llm, actions, say=print):
    """A step listener that makes every key of the first provider invalid after some actions."""
    keys = llm._targets[0].keys
    seen = 0

    def listener(line):
        nonlocal seen
        say(line)
        seen += line.startswith("> ")
        if seen == actions:
            keys._keys.update(dict.fromkeys(keys.names, SecretStr("invalid-on-purpose")))

    return listener


def test_groq_takes_over_a_real_investigation():
    settings = load_settings(light=True)
    if len(settings.routes() if settings.api_key else []) < 2:
        pytest.skip("needs keys for Gemini and Groq")
    settings = settings.model_copy(update={"max_budget_usd": min(settings.max_budget_usd, 0.5)})
    llm = build_llm(settings)
    listener = invalidate_after(llm, GEMINI_ACTIONS)
    result = run_incident(start_incident("cascading-config"), settings, llm, on_step=listener)
    print(result.run_dir)  # kept, as evidence
    events = [e["event"] for e in result.routing]
    assert events.count("provider switched") == 1, result.as_dict()
    recovered = [e for e in result.routing if e["event"] == "request recovered"]
    assert recovered, result.errors
    assert recovered[-1]["provider"] == "groq"
    assert result.success, result.as_dict()
