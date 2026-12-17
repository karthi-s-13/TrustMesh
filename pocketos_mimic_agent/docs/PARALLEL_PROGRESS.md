# Parallel progress

## Second phase, 17 December 2026

After the final execution below. The tables and test numbers further down are for the code before this phase.

| Change | Files in `src/pocketos/` |
|---|---|
| Quota gateway: each request is entered in `runs/usage.sqlite3` before it is sent. All keys of a provider share one quota. Five Gemini key slots | `quota.py`, `gateway.py` (new), `router.py`, `key_manager.py`, `providers.py`, `config.py` |
| Only the router repeats a request. The SDK's retries are off, also with one key. More tries at the last provider. Three blocked answers in a row end the run | `llm.py`, `router.py` |
| `pocketos usage` | `usage.py` (new), `cli.py` |
| `pocketos ask`, and `--approve` for `ask` and `run` | `runner.py`, `responder.py`, `session.py`, `cli.py` |
| `update_plan`, the 15th tool | `plan.py` (new), `tools.py`, `session.py` |
| Old tool results are shortened for a provider with a small token limit | `context.py` (new), `router.py` |

New test files: `test_quota.py`, `test_gateway.py`, `test_context.py`, `test_plan.py`, `test_plan_and_approval.py`, `test_acceptance.py`.

Decided against: memory across incidents, because it would leak answers into the evaluation, and resuming an interrupted run, because the platform is in memory.

## Final execution, 17 December 2026

40 minutes, from 11:22 to 12:02 IST. Branch `agent_s`. Nothing was committed or pushed, and `.env` was not changed. Live calls to Gemini and Groq were approved for this part.

| Time | Left | What happened |
|---|---|---|
| 11:22 | 40 min | Start. Branch, git state, checksum of `.env` and key names recorded |
| 11:26 | 36 min | Before any live call: 478 tests passed, redirect tests included |
| 11:27 | 35 min | One small request with each key: 4 of 6 worked. The first two Gemini keys lost their connection. Both answered in later runs |
| 11:29 | 33 min | Switch to Groq, first try: Groq took over, then stopped at a rate limit. Defect found in the router |
| 11:30 | 32 min | The four scenarios start, one after another |
| 11:32 | 30 min | Defect fixed, with tests that failed before |
| 11:33 | 29 min | Switch, second try: the fix works, and a second defect appears |
| 11:35 | 27 min | Second defect fixed. Security audit done: nothing has to be fixed before live calls |
| 11:39 | 23 min | Switch, third try: Groq finishes the incident. Request limit cut from 300 to 120 s after a live request hung |
| 11:40 | 22 min | The fourth scenario is resolved. All four passed on the first try |
| 11:41 | 21 min | A rejected Gemini key: the second key answers, incident resolved |
| 11:42 | 20 min | 487 tests passed |
| 11:45 | 17 min | Two random incidents resolved. In one the first fix did not help and the agent adapted |
| 11:46 | 16 min | Documents, links, test names and run numbers checked |
| 11:48 | 14 min | The live test of the switch passes: a second incident finished by Groq |
| 11:51 | 11 min | Final code: 488 tests passed. Reports written |

| Task | Status |
|---|---|
| Real switch from Gemini to Groq | COMPLETED on the third try, and again on the fourth. Both failed tries are kept |
| `dependency-failure`, `release-mismatch`, `release-missing-setting`, `connection-exhaustion` | COMPLETED, 4 of 4 on the first try |
| Final security audit (agent, read-only) | COMPLETED. Four low findings: three fixed, one open |
| Better retries with a single key (agent, in a copy) | NOT MERGED. Its last version was not tested against the final code, and it does not matter with six keys. The second phase solved it in another way |
| Results | [VALIDATION.md](VALIDATION.md#tested-with-live-providers), [recorded runs](evidence/README.md), [all runs](matrices/SCENARIOS.md#live-runs-found) |

## Parallel work before that

No live provider call was made as part of the work in this section.

The whole folder is untracked in git, so separate worktrees would not contain it. All workstreams shared one tree, and each file had one owner. Only the lead changed `src/`.

| Stream | Owner | Status | Result |
|---|---|---|---|
| A Security and observability | lead | COMPLETED | Redirects refused, routing records, rate-limit details, simulated-time labels |
| B Provider routing | test-engineer agent | COMPLETED offline | 22 new tests, [routing matrix](matrices/ROUTING.md), 1 defect found and fixed |
| C Budget and execution safety | test-engineer agent | COMPLETED | 22 new tests, [limits matrix](matrices/LIMITS.md), 3 defects found and left open |
| D Scenarios | test-engineer agent | COMPLETED offline, live part done later, see above | 41 new tests, [scenario matrix](matrices/SCENARIOS.md), 2 defects found and fixed |
| E Reliability and security audit | security-auditor agent, read-only | COMPLETED | [Security audit](SECURITY_AUDIT.md), nothing above low severity left open |
| F Documentation and competition | general-purpose agent | COMPLETED | README, architecture and demo guide, 4 mismatches between code and documents found |

### Files

| Stream | Files |
|---|---|
| A | `src/pocketos/`: `no_redirects.py` (new), `router.py`, `providers.py`, `key_manager.py`, `llm.py`, `runner.py`, `reporting.py`, `verification.py` (wording only), `session.py` (log line), `config.py`, `cli.py`. Tests: `test_redirects.py` (new), `test_router.py`, `test_agent_loop.py`, `test_providers_and_keys.py`, `test_config.py`, `test_session_and_verification.py`, `provider_stub.py`, `tests/live/` |
| B | `tests/integration/test_routing_matrix.py`, `docs/matrices/ROUTING.md` |
| C | `tests/integration/test_limits_matrix.py`, `docs/matrices/LIMITS.md` |
| D | `tests/unit/test_scenario_matrix.py`, `docs/matrices/SCENARIOS.md` |
| E | none |
| F | `README.md`, `docs/ARCHITECTURE.md`, `docs/DEMO.md` |

### Tests

| When | Result |
|---|---|
| Before the work | 322 passed |
| After all changes | 478 passed, 0 failed, 9 live tests not run. Lint and format clean |

## Open, not blocking

Two earlier points about the SDK's retries with a single key are closed: the SDK no longer repeats a request.

- `orjson` has known faults and no fixed release. PocketOS does not call it.
