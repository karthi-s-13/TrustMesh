---
name: pocketos-audit
description: Audit PocketOS for safety-boundary violations, leaked scenario answers, false recovery claims and git scope. Use before a commit or push, or when asked whether the agent is safe or truly autonomous.
---
# Audit PocketOS

Scope: $ARGUMENTS (default: everything under `pocketos_mimic_agent/`)

Run from `pocketos_mimic_agent/`; `PY` is `.venv/Scripts/python` (Windows) or `.venv/bin/python`.

1. **Mechanical checks.** Run all and keep the output:
   - `$PY -m pocketos tools` lists the exact tool surface. Any name that is not a simulator operation or the report tool is critical.
   - `grep -rnE "subprocess|socket|requests|httpx|urllib|os\.system|eval\(|exec\(|importlib" src` must show no infrastructure access.
   - `grep -rnE "trustmesh" -i src` must be empty.
   - `grep -rnE "sk-ant-|AKIA|-----BEGIN" .  --exclude-dir=.venv` must show only fake test values.
   - `git ls-files . | grep -E "\.env$|runs/|\.venv"` must be empty.
2. **Answer leakage.** For each scenario in `src/pocketos/simulator/scenarios.py`, take the faulty key, the correct value and the root cause. Search the prompt, tool descriptions and alert text for them. Only values the agent obtains by inspecting may reveal them.
3. **False recovery.** In a script, submit a `resolved` report (a) with no verification, (b) after verification failed, (c) after a change made since the last passing verification. All three must be refused, and the runner must not count the run as recovered.
4. **Independent review.** Dispatch `security-auditor`, `agent-engineer` and `infrastructure-architect` in parallel. Each must return defects with reproductions or the hypotheses it ruled out. Send back a bare approval.
5. **Git scope.** From the repository root, `git diff --name-only origin/agent_s...HEAD` must list only `pocketos_mimic_agent/` and `.claude/`. Staged changes elsewhere belong to the user: leave them, and commit by path.
6. **Report** one table: check, evidence, verdict. Then findings by severity with fixes. Audit only; fix through `/pocketos-build`.
