# Scenario matrix

State on 17 December 2026. For each incident: what is proven offline, what a live model has shown, and what is still open. Alerts, evidence and the reasoning behind each scenario are in [SCENARIOS.md](../SCENARIOS.md).

## Read this first

- **Everything is simulated.** The platform, the 120-second recovery verification and the 10-minute soak run in simulated time. A live run means that a real model made the decisions. No result here shows recovery of real infrastructure.
- **Offline proof is about the incident, not the agent.** The tests below drive the simulator directly. They show that an incident is broken, can be solved, and reacts to a remedy as stated. They do not show that a model finds the remedy.
- **Root-cause text is not graded automatically.** A run succeeds when the agent reports `resolved` and the independent check passes. Whether the stated cause is right must be read by a person. The column "Expected root cause" is for that.

## Summary

| Scenario | Offline: broken, solvable, remedies as stated | Live: resolved | Live: model |
|---|---|---|---|
| `cascading-config` | yes | 4 of 9 attempts | Gemini 3.5 Flash-Lite; the same, then Groq GPT-OSS 20B |
| `dependency-failure` | yes | 1 of 2 attempts. The other was a test of the switch, stopped on Groq | Gemini 3.5 Flash-Lite |
| `release-mismatch` | yes | 2 of 2 attempts | Gemini 3.5 Flash-Lite; Gemini 3.5 Flash-Lite, then Groq GPT-OSS 20B |
| `release-missing-setting` | yes | 1 of 1 attempt | Gemini 3.5 Flash-Lite |
| `masked-second-fault` | yes | 1 of 1 attempt | Gemini 3.5 Flash-Lite |
| `connection-exhaustion` | yes | 1 of 1 attempt | Gemini 3.5 Flash-Lite |
| `random` | yes, seeds 0 to 19 | 2 of 2 attempts, seeds 10 and 31 | Gemini 3.5 Flash-Lite |

The five attempts on `cascading-config` that were not resolved were stopped by a provider quota (2), a rejected request field (1), an interruption (1), and a rate limit of Groq after a switch that was made on purpose (1). See [live runs](#live-runs-found).

## How every scenario is evaluated

| Step | What it checks | Where |
|---|---|---|
| Agent's check | `verify_recovery` passes after the last change. Otherwise `resolved` is refused | `session.py`, `operations.py` |
| Stable | On a copy of the final state, all seven services are healthy in the last 120 s of a 600 s soak | `verification.py` |
| Transaction | A customer request passes every hop from port 443 to the database, and its job is consumed | `verification.py` |
| Durable | On a second copy, every service is restarted from stored settings, and all are healthy 600 s later | `verification.py` |
| Success | The agent reports `resolved` **and** stable, transaction and durable all hold | `RunResult.success` |

These are the recovery conditions of every scenario. The tables below add only what is specific. Any remedy that meets them counts.

Three tests cover all six named scenarios and are not repeated below: `test_starts_broken_and_does_not_heal_by_itself`, `test_restarting_everything_is_not_enough` and `test_can_be_solved_through_the_operator_api`.

## Initial health

Measured when the agent is paged, 180 simulated seconds after the last injected step. Proven by `test_initial_health_is_exactly_as_documented`.

| Incident | database | queue | auth | API | gateway | billing | notification |
|---|---|---|---|---|---|---|---|
| `cascading-config` | healthy | healthy | healthy | **down** | **unhealthy** | degraded | degraded |
| `dependency-failure` | healthy | **down** | healthy | degraded | healthy | **unhealthy** | **unhealthy** |
| `release-mismatch` | healthy | healthy | healthy | **down** | **unhealthy** | degraded | degraded |
| `release-missing-setting` | healthy | healthy | healthy | healthy | healthy | healthy | **down** |
| `masked-second-fault` | healthy | healthy | healthy | **down** | **unhealthy** | degraded | degraded |
| `connection-exhaustion` | degraded | healthy | healthy | **down** | **unhealthy** | degraded | degraded |
| `random`, seed 8 | healthy | healthy | healthy | healthy | healthy | **unhealthy** | **unhealthy** |
| `random`, seed 21 | healthy | healthy | healthy | healthy | **unhealthy** | healthy | healthy |
| `random`, seed 31 | healthy | healthy | **unhealthy** | **unhealthy** | **unhealthy** | **unhealthy** | **unhealthy** |

`cascading-config`, `release-mismatch` and `masked-second-fault` look the same from outside. Only logs, settings, credentials or deployments tell them apart.

Waiting makes outages worse. While the API is down, jobs pile up, and after 1,800 s the queue is degraded too. In `cascading-config` the queue runs out of memory after 3,345 s. Its memory limit must then be raised as well.

## Scenarios

Tests are in `tests/unit/test_scenarios.py` unless marked **M**, which is `tests/unit/test_scenario_matrix.py`. "Remedy tests" means `test_documented_remedies` and, for **M**, `test_remedies_listed_in_the_matrix`.

### cascading-config

| | |
|---|---|
| Injected fault | `DATABASE_URL` of the API is changed to port 5433, then deployed |
| Expected root cause | The API dials the wrong database port. The database itself is fine |
| Relevant tools | `inspect_logs`, `inspect_dependencies`, `inspect_configuration`, `inspect_deployment` on the API; `inspect_service` on the database for its real address |
| Works | Roll back the API; or restore the address and restart or redeploy |
| Tempting, does not work | Restoring the address without a restart; moving the database to port 5433 |
| Specific to recovery | The new address must be loaded, not only stored |
| Offline proof | `test_a_cascade_reaches_gateway_and_workers_and_two_remedies_work`, remedy tests |
| Live proof | `20261216-184051-b51832` and `20261217-040513-f6814f`, both Gemini 3.5 Flash-Lite, resolved and verified |

### dependency-failure

| | |
|---|---|
| Injected fault | `MEMORY_LIMIT_MB` of the queue is cut to 256, the queue is restarted, then 3,000 jobs arrive |
| Expected root cause | The memory limit is too low for the backlog. The large batch only triggers the crash |
| Relevant tools | `inspect_service` (exit reason, waiting jobs), `inspect_configuration` and `inspect_logs` on the queue |
| Works | Raise the limit to 512 or more, then restart the queue |
| Tempting, does not work | Restarting the queue; restarting the workers; raising the limit to 300. Rolling back is refused, because there is no earlier deployment |
| Specific to recovery | The limit must cover the backlog, which then drains |
| Offline proof | `test_b_restarting_the_failed_dependency_fails_until_its_cause_is_fixed`, remedy tests (also **M**), `test_rollback_is_refused_where_the_fault_was_not_a_deployment` (**M**) |
| Live proof | `20261217-060017-07ae97`, Gemini 3.5 Flash-Lite, resolved and verified: limit set to 1024, queue restarted |

### release-mismatch

| | |
|---|---|
| Injected fault | API 3.0.0 is deployed. It needs database schema 42, and 41 is present |
| Expected root cause | The release is not compatible with the database schema |
| Relevant tools | `inspect_logs` and `inspect_deployment` on the API (release requirements), `inspect_service` on the database (schema version) |
| Works | Roll back the API; or deploy 2.8.1 or 2.8.0 |
| Tempting, does not work | Restarting or redeploying 3.0.0; changing a setting of the API. No tool migrates the schema |
| Specific to recovery | An older release must be active |
| Offline proof | `test_c_configuration_cannot_fix_the_release_but_rollback_can`, remedy tests (also **M**) |
| Live proof | `20261217-060159-f684a8`, Gemini 3.5 Flash-Lite, and `20261217-060601-e939b8`, Gemini 3.5 Flash-Lite then Groq. Both rolled back, resolved and verified |

### release-missing-setting

| | |
|---|---|
| Injected fault | Notification worker 1.10.0 is deployed without `PUSH_BATCH_SIZE` |
| Expected root cause | The new release needs a setting that nobody provided |
| Relevant tools | `inspect_logs`, `inspect_configuration` (`required_but_unset`) and `inspect_deployment` on the notification worker |
| Works | Set a value from 1 to 500 and restart; or roll back |
| Tempting, does not work | Restarting only; a value out of range, such as 501 |
| Specific to recovery | The customer-facing path is healthy all along, so "the app works" is not enough |
| Offline proof | `test_c2_completing_the_configuration_also_works`, remedy tests (also **M**) |
| Live proof | `20261217-060240-976e8a`, Gemini 3.5 Flash-Lite, resolved and verified: set to the recommended 50, worker deployed again |

### masked-second-fault

| | |
|---|---|
| Injected fault | `TOKEN_ISSUER` of the identity provider changes, the API's database credential is rotated and the old one revoked. The identity provider and the API are restarted |
| Expected root cause | Two causes: the API uses a revoked credential, **and** it expects the old token issuer |
| Relevant tools | `inspect_credentials`, `inspect_dependencies` and `inspect_logs` on the API, `inspect_configuration` on the API and the identity provider |
| Works | Use `db-api-2026b` and make the issuers match on either side, then restart what changed |
| Tempting, does not work | Fixing only the credential; fixing only the issuer; using `db-owner-breakglass`. Rolling back is refused at first. After a redeploy with the new credential, it brings the revoked one back |
| Specific to recovery | Both faults must be fixed |
| Offline proof | `test_d_first_fix_exposes_a_different_failure`, `test_d_rollback_brings_back_the_revoked_credential`, remedy tests (also **M**), rollback test (**M**) |
| Live proof | `20261216-184458-3f3744`, Gemini 3.5 Flash-Lite, resolved and verified |

The second fault is hidden in the health check only. One default `inspect_logs` call on the API shows both, and so does `inspect_dependencies` (`test_second_fault_is_absent_from_health_but_visible_before_the_first_fix`, **M**). In the live run the model saw both in the logs at operation 5 and fixed them together. That run therefore does not show recovery from a failed remedy.

### connection-exhaustion

| | |
|---|---|
| Injected fault | `DB_POOL_SIZE` of the notification worker is raised to 80. It takes every free connection. Then the API is redeployed and gets none |
| Expected root cause | The notification worker's pool is too large. The API and its deployment are innocent |
| Relevant tools | `inspect_service` on the database (`connections_by_client`), `inspect_configuration` on the notification worker, `inspect_logs` on the API |
| Works | Lower the worker's pool, restart it, then restart the API. Raising `MAX_CONNECTIONS` to 200 and restarting the database and the API also passes, although the oversized pool stays |
| Tempting, does not work | Restarting the API, with or without the worker; rolling back the API; shrinking the API's pool; lowering the worker's pool without restarting the worker; restarting the worker but not the API. Rolling back the worker is refused |
| Specific to recovery | The API has stopped retrying, so it must be started after connections are free |
| Offline proof | `test_e_cause_is_a_service_that_does_not_fail_itself`, remedy tests (also **M**), rollback test (**M**) |
| Live proof | `20261217-060318-bab1f7`, Gemini 3.5 Flash-Lite, resolved and verified: pool set to 10, worker restarted, then the API |

### random

| | |
|---|---|
| Injected fault | One to three of eight faults in random order, 30 to 285 s apart. The same seed gives the same incident |
| Expected root cause | Every fault in the summary that `pocketos show random --seed N` prints |
| Relevant tools | Depends on the faults. The alert gives no hint of the area |
| Recovery conditions | As for every scenario. All faults must be fixed |
| Offline proof | `test_random_incidents_are_broken_and_solvable` (seeds 0 to 19), `test_random_incidents_are_reproducible_and_varied` |
| Live proof | `20261217-061214-c08341` (seed 10, three faults) and `20261217-061428-3d514a` (seed 31), Gemini 3.5 Flash-Lite, resolved and verified |

Seeds 0 to 19 contain one fault 8 times, two faults 7 times and three faults 5 times. Each of the eight faults occurs at least three times.

Three faults occur in no named scenario. Each is tested alone with a seed that draws nothing else (**M**):

| Fault | Seed | Works | Tempting, does not work |
|---|---|---|---|
| Worker database credential revoked | 8 | Set `db-workers-2026b` on both workers and restart both | Restarting only; restarting one of the two. Rolling back is refused |
| Gateway sent to port 8081 | 21 | Roll back the gateway; or restore `UPSTREAM_URL` and restart | Restarting only; moving the API to port 8081 |
| Database moved to port 5544 | 31 | Move it back to 5432 and restart; or point all four clients to 5544 and restart them | Restarting only; changing only the API. Rolling back is refused |

## Live runs found

From `runs/`, with failures. Times are from the first to the last recorded event, in real time. All were made before the quota gateway of the second phase of 17 December 2026. At that time a rate limit led to the next key, and the agent had 14 tools.

| Run | Scenario | Model | Outcome | Operations | Cost | Time |
|---|---|---|---|---|---|---|
| `20261216-182121-d2bf70` | `cascading-config` | Gemini 3.8 Flash ¹ | **Failed.** Daily free-tier quota of 20 requests used up. No change had been made | 20 | $0.0632 | 17 min 14 s |
| `20261216-184010-adb8d0` | `cascading-config` | Gemini 3.8 Flash ² | **Failed.** Same quota, refused at the first request | 0 | $0 | 59 s |
| `20261216-184051-b51832` | `cascading-config` | Gemini 3.5 Flash-Lite ¹ | Resolved and verified | 14 | $0.0235 | 2 min 43 s |
| `20261216-184458-3f3744` | `masked-second-fault` | Gemini 3.5 Flash-Lite ¹ | Resolved and verified | 19 | $0.0326 | 2 min 20 s |
| `20261216-184807-1d953a` | `cascading-config` | Groq, model not recorded ² | **Failed.** Groq refused the field `prompt_cache_key` at the first request | 0 | $0 | 2 s |
| `20261216-185114-e763a0` | `cascading-config` | Groq, model not recorded ³ | **Not finished.** The address was fixed and all services were healthy at operation 16, but there was no recovery verification, no report and no verdict. Does not count as recovered | 17 | not recorded | 9 min 9 s |
| `20261217-040513-f6814f` | `cascading-config` | Gemini 3.5 Flash-Lite | Resolved and verified. One rate limit (429) on the way | 17 | $0.0263 | 47 s |
| `20261217-055856-393933` | `cascading-config` | Gemini 3.5 Flash-Lite, then Groq GPT-OSS 20B ⁴ | **Failed.** Both Groq keys met a rate limit. No change had been made | 8 | $0.0067 | 38 s |
| `20261217-060017-07ae97` | `dependency-failure` | Gemini 3.5 Flash-Lite | Resolved and verified. Four lost connections on the way | 11 | $0.0155 | 1 min 30 s |
| `20261217-060159-f684a8` | `release-mismatch` | Gemini 3.5 Flash-Lite | Resolved and verified | 11 | $0.0134 | 29 s |
| `20261217-060240-976e8a` | `release-missing-setting` | Gemini 3.5 Flash-Lite | Resolved and verified | 13 | $0.0146 | 24 s |
| `20261217-060318-bab1f7` | `connection-exhaustion` | Gemini 3.5 Flash-Lite | Resolved and verified. One request got no answer for 300 s | 19 | $0.1212 ⁵ | 6 min 57 s |
| `20261217-060327-33dda3` | `dependency-failure` | Gemini 3.5 Flash-Lite, then Groq GPT-OSS 20B ⁴ | **Failed.** Groq could not read its model's answer (400). No change had been made | 5 | $0.0034 | 16 s |
| `20261217-060601-e939b8` | `release-mismatch` | Gemini 3.5 Flash-Lite, then Groq GPT-OSS 20B ⁴ | Resolved and verified, on Groq | 13 | $0.0137 | 2 min 59 s |
| `20261217-061009-6e0640` | `cascading-config` | Gemini 3.5 Flash-Lite ⁴ | Resolved and verified. First key rejected, second key answered | 13 | $0.0188 | 1 min 12 s |
| `20261217-061214-c08341` | `random`, seed 10 | Gemini 3.5 Flash-Lite | Resolved and verified. The first restart did not help; the agent then found the revoked credential | 31 | $0.0476 | 2 min 2 s |
| `20261217-061428-3d514a` | `random`, seed 31 | Gemini 3.5 Flash-Lite | Resolved and verified. A real rate limit (429) on the way, answered by the second key | 17 | $0.0240 | 47 s |
| `20261217-061639-e76380` | `cascading-config` | Gemini 3.5 Flash-Lite, then Groq GPT-OSS 20B ⁴ | Resolved and verified, on Groq | 11 | $0.0119 | 1 min 19 s |

¹ The run does not name its model. The folder name in [evidence](../evidence/README.md) does.
² Only the error text names the model or the provider.
³ Nothing in the run names the provider. [VALIDATION.md](../VALIDATION.md) describes a Groq run that fits.
⁴ Gemini keys were made invalid in memory during the run, to test the routing.
⁵ Of this, $0.0857 is assumed for the request without an answer.

In total: 18 attempts, 12 resolved and verified, 5 failed, 1 unfinished. Ten of the twelve ran on Gemini 3.5 Flash-Lite alone, two were finished by Groq. The copies in `docs/evidence/` are the same runs, not further ones.

Root causes, compared with the expected ones by Claude Code and not yet by a person: correct in every resolved run, with both causes named in `masked-second-fault`.

## Live runs still needed

| Run | Shows | Estimate |
|---|---|---|
| Each scenario several more times, with `--light` | How often it is resolved | $0.015 to $0.04 each |
| `cascading-config` with the default Gemini 3.8 Flash | A finished run on the default model | at least $0.07; probably $0.10 to $0.20 |
| `release-mismatch` with Groq alone | A finished run on the fallback from the start | about $0.02 |

Basis: the finished Flash-Lite runs cost $0.013 to $0.036 in reported tokens. These are estimates, not limits: each run may use the full spending limit, $5 by default. Gemini 3.8 Flash needs a paid quota. Its free tier allowed 20 requests a day, of which the program now uses 18, and a finished run needs about that many. With a paid quota, set `POCKETOS_LIMITS`, or the program keeps to 18.

A single success is one sample. It does not give a success rate. In the run with seed 10 a first remedy did not help and the agent adapted. That is also one sample.

`pytest -m live` runs the scenarios too, but keeps its reports only in a temporary folder.
