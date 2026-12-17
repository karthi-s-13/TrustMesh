---
name: pocketos-test
description: Run and diagnose the PocketOS test suite - simulator, tools, SDK integration, scenario solvability and live model runs. Use to verify a change or investigate a failing test or agent run.
---
# Test PocketOS

Target: $ARGUMENTS (default: full offline suite)

Run from `pocketos_mimic_agent/`; `PY` is `.venv/Scripts/python` (Windows) or `.venv/bin/python`.

1. **Static.** `$PY -m ruff check . && $PY -m ruff format --check .`
2. **Simulator alone.** `$PY -m pytest -q tests/unit`. If this fails, stop and fix it; later layers depend on it.
3. **SDK integration.** `$PY -m pytest -q tests/integration`. These drive the real OpenHands loop with scripted responses or a local stub API. They prove plumbing, not reasoning.
4. **Coverage.** `$PY -m pytest -q -m "not live" --cov=pocketos --cov-branch --cov-report=term-missing`. Look at uncovered branches in the engine, the report gate and the verification module first.
5. **Live model.** Only if the user has asked for live runs and `$PY -m pocketos check` finds a key (it never prints the key). It costs money, so run one scenario first: `$PY -m pocketos run cascading-config`. Then `$PY -m pytest -q -m live`. If the key is missing, report "live runs not executed". Never substitute scripted runs.
6. **Diagnose a failed agent run** from `runs/<id>/`:
   - `result.json`: compare the agent's claim with the independent verdict.
   - `audit.jsonl`: which operations ran, in what order, and the health before and after each.
   - `events.jsonl`: what the model saw before the wrong decision.
   - Decide which layer is at fault: missing evidence (simulator), unclear tool output (tools), poor judgement (prompt or model). Fix that layer. Never put a scenario's answer in the prompt.
7. **Flaky or new failure.** Re-run the single test with `-x -vv`. The simulator is deterministic, so a flaky result is a bug.
8. **Report** exact commands, pass/fail/skip counts, and skipped tests with reasons.
