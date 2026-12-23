"""The commands that compare runs and check the setup. None of them reach a provider."""

import json

import pytest
from openhands.sdk.testing import TestLLM
from test_agent_loop import report

from pocketos import cli, config, responder, runner
from pocketos.simulator.scenarios import SCENARIOS
from provider_stub import FAKE_KEY, Stub, openai_error


@pytest.fixture
def env(monkeypatch, tmp_path):
    values = {"POCKETOS_RUNS_DIR": str(tmp_path), "GEMINI_API_KEY": FAKE_KEY}
    monkeypatch.setattr(config, "_read_environment", lambda: values)
    return values


def test_check_shows_the_setup_without_the_key_or_a_request(env, capsys, monkeypatch):
    monkeypatch.setattr(responder.BudgetedLLM, "completion", lambda *a: pytest.fail("request"))
    assert cli.main(["check"]) == 0
    shown = capsys.readouterr().out
    for text in ("gemini/gemini-3.8-flash", "found", "$0.75 in, $3.75 out", "$5 per incident"):
        assert text in shown
    assert FAKE_KEY not in shown


def test_check_fails_without_a_key(env, capsys):
    del env["GEMINI_API_KEY"]
    assert cli.main(["check"]) == 2
    shown = capsys.readouterr()
    assert "MISSING" in shown.out
    assert "GEMINI_API_KEY is not set" in shown.err


def test_check_connect_reports_a_rejected_key_without_showing_it(env, capsys):
    stub = Stub(openai_error(401, f"bad key {FAKE_KEY}"))
    env.update(POCKETOS_PROVIDER="xai", XAI_API_KEY=FAKE_KEY, POCKETOS_BASE_URL=stub.url)
    assert cli.main(["check", "--connect"]) == 1
    stub.close()
    shown = capsys.readouterr()
    assert "Connection failed: LLMAuthenticationError" in shown.err
    assert FAKE_KEY not in shown.out + shown.err


def test_run_all_then_summary(env, capsys, monkeypatch, tmp_path):
    replies = lambda _: TestLLM.from_messages([report("unresolved")])  # noqa: E731
    monkeypatch.setattr(runner, "build_llm", replies)
    assert cli.main(["run", "all"]) == 1
    assert f"0 of {len(SCENARIOS)} incidents resolved and verified" in capsys.readouterr().out
    old = tmp_path / "20260101-000000-old"
    old.mkdir()
    fields = {"run_id": old.name, "scenario": "x", "success": True, "operations": 3}
    fields |= {"cost_usd": 0.5, "stopped_because": "report accepted"}
    (old / "result.json").write_text(json.dumps(fields))
    assert cli.main(["summary"]) == 0
    shown = capsys.readouterr().out
    for scenario in SCENARIOS:
        assert scenario in shown
    assert "(TestLLM)" in shown
    assert "(not recorded)" in shown


def test_check_connect_explains_a_budget_that_is_too_small(env, capsys):
    env["POCKETOS_MAX_BUDGET_USD"] = "0.01"
    assert cli.main(["check", "--connect"]) == 1
    assert "Nothing was sent" in capsys.readouterr().err


def test_summary_skips_damaged_results(env, capsys, tmp_path):
    for name, content in (("a", ""), ("b", "{}"), ("c", "[]")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "result.json").write_text(content)
    assert cli.main(["summary"]) == 0
    assert capsys.readouterr().err.count("Skipped") == 3


def test_run_all_stops_when_the_provider_fails(env, capsys, monkeypatch):
    broken = lambda _: TestLLM.from_messages([RuntimeError("quota")])  # noqa: E731
    monkeypatch.setattr(runner, "build_llm", broken)
    assert cli.main(["run", "all"]) == 1
    assert capsys.readouterr().out.count("Running ") == 1


def test_summary_separates_a_long_model_name_from_the_result(env, capsys, tmp_path):
    name = "gemini/gemini-3.5-flash-lite, then groq/openai/gpt-oss-20b"
    run = {"run_id": "r", "scenario": "s", "success": False, "operations": 1, "cost_usd": 0.1}
    run["model"] = {"name": name, "source": "live provider API"}
    folder = tmp_path / "r"
    folder.mkdir(parents=True)
    (folder / "result.json").write_text(json.dumps(run), encoding="utf-8")
    assert cli.main(["summary"]) == 0
    assert f"{name}  no " in capsys.readouterr().out
