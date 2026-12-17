---
name: pocketos-build
description: Implement or change PocketOS agent code (simulator, scenarios, tools, agent, runner, CLI) through Research, Implement, Test, Review, Fix, Retest. Use for any code change under pocketos_mimic_agent/.
---
# Build a PocketOS change

Request: $ARGUMENTS

Run from `pocketos_mimic_agent/`. `PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` elsewhere. If `.venv` is missing: `uv venv --python 3.12 && uv pip install -e ".[dev]"`.

1. **Baseline.** `git branch --show-current` must print `agent_s`. `$PY -m pytest -q -m "not live"` must pass before you change anything.
2. **Research.** If the change uses an SDK API that `src/` does not already use, read its definition in `.venv/**/site-packages/openhands/sdk` first. Dispatch `sdk-researcher` if more than one API is involved.
3. **Test first.** Add a failing test in `tests/unit` (simulator, tools) or `tests/integration` (SDK loop). Run it and see it fail for the intended reason.
4. **Implement.** Constraints by area:
   - *Simulator*: change state through engine operations; compute health from state. Never branch on a scenario id.
   - *Scenario*: inject faults with ordinary operations. The alert describes symptoms only. Prove in a test that it starts unhealthy, stays unhealthy without action, resists a plain restart of the alerting service, and recovers by at least one route.
   - *Tool*: add the engine method, then the tool class and its registration. State in the description when the effect becomes visible. Expected failures return `is_error` with a next step.
   - *Prompt*: principles only. No service names, root causes, values or fixed tool order.
5. **Check.** `$PY -m ruff check --fix . && $PY -m ruff format . && $PY -m pytest -q -m "not live"`.
6. **Review.** Dispatch in parallel, in one message, the reviewers the change touches: simulator → `infrastructure-architect`; agent, tools or runner → `agent-engineer`; boundaries, IO or credentials → `security-auditor`; always `code-reviewer`. Give them file paths, not your conclusions.
7. **Fix.** Reproduce each finding before accepting it. Add a regression test for each real one. Reject wrong ones with evidence.
8. **Retest.** Repeat step 5. If the user has asked for live runs and `$PY -m pocketos check` finds a key, also run `$PY -m pocketos run <scenario>` for an affected scenario.
9. **Report** what changed, test output, findings fixed and rejected, and anything not verified. Without a live run, say the autonomous behaviour was not exercised.
