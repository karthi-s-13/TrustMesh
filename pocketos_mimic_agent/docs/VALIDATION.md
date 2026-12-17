# Validation

State on 17 December 2026. Each claim belongs to one of four kinds of evidence:

| Kind | What it can show | What it cannot show |
|---|---|---|
| [Tested offline](#tested-offline) | That the program around the model works, with scripted replies and local stand-ins for the providers | The model's reasoning, or how real providers behave |
| [Tested with live providers](#tested-with-live-providers) | What a real model and provider did in one recorded run | That it happens every time |
| [Simulated infrastructure](#simulated-infrastructure-verification) | That the simulated platform recovered, by rules that do not trust the agent | Recovery of real infrastructure |
| [Not tested](#not-tested) | Nothing yet | |

**Two versions.** Except for the three demonstrations below, the live runs and all numbers of passed tests belong to the code before the second phase of 17 December 2026. That phase changed the routing and added the quota gateway, the plan tool, `pocketos ask` and `--approve` ([list](PARALLEL_PROGRESS.md#second-phase-17-december-2026)). Where an old result no longer describes today's behaviour, a note says so.

The details are in the matrices for [routing](matrices/ROUTING.md), [limits](matrices/LIMITS.md) and [scenarios](matrices/SCENARIOS.md), and in the [security audit](SECURITY_AUDIT.md).

## The three demonstrations

Run live on 17 December 2026 with Gemini 3.5 Flash-Lite. The infrastructure is simulated. The decisions are the model's: the prompt names no service, cause or order of steps. Files: [docs/evidence](evidence/README.md).

| | A: `cascading-config` | B: `random --seed 10` | C: `ambiguous-database-incident` |
|---|---|---|---|
| Run | `20261217-075625-e83ffb` | `20261217-080322-c1b2da` | `20261217-080823-1ff45b` |
| What the agent did | Read ten results, found the wrong database port, corrected it, restarted the API, verified | Corrected three settings. The redeploy failed with a new error. It then looked at the credentials, replaced a revoked one, redeployed, verified | Read 20 results, found two databases that both accept data, made no change, asked two questions |
| End | `resolved`, independent check passed | `resolved`, independent check passed | `needs_clarification`. The API stays down, and the record says so |
| Model requests, time, cost | 10, 55 s, $0.0163 | 22, 93 s, $0.0424 | 21, 105 s, $0.0457 |

Other runs of the same day, kept in `runs/`:

- B ran twice. The first run, `20261217-075926-aa27e4`, adapted in the same way and was resolved in 90 s.
- C was started three times. In the first run, `20261217-080054-927db8`, Gemini was really unavailable (503 twice). Groq took over with the conversation, but its small model twice gave an answer that Groq could not read. The run ended safely with nothing changed. The last provider now gets two more tries for this, not one. In the second, Gemini was unavailable again and Groq took over; it was cut off by the time limit of the test script.
- C has one complete run. Another may end differently. The prompt has a general rule: if the evidence fits several explanations and a wrong choice could lose data, report `needs_clarification`. It does not say when that is the case.

No recorded run of the current code shows Groq finishing an incident. Two runs of the earlier code do, see below.

## Tested offline

| Claim | Proof |
|---|---|
| All six scenarios and 20 random ones start broken and can be solved | `test_scenarios.py` |
| Documented remedies work or fail as stated | `test_documented_remedies` |
| Limits, cancellation and failures end in a correct report | `test_limits_and_failures.py`, `test_limits_matrix.py`, `test_llm.py` |
| A rejected key leads to the next one, Groq takes over with every call and result, and one budget covers both | `test_router.py`, `test_routing_matrix.py`, `test_providers_and_keys.py` |
| A rate limit or a used-up quota does not lead to another key of the same quota | `test_gateway.py` |
| Requests a minute, a day and a second and tokens stay within the limits, with several threads and processes too. Retries and `check --connect` are counted. Without the quota file nothing is sent | `test_quota.py`, `test_gateway.py` |
| Old tool results are shortened only in the copy that is sent, and changes never invite a repetition | `test_context.py`, `test_a_long_conversation_is_shortened_for_groq_only` |
| The plan follows its rules, and `resolved` is refused while steps are open | `test_plan.py`, `test_plan_and_approval.py` |
| A change that needs approval is not made without it | `test_plan.py`, `test_plan_and_approval.py` |
| A request in plain words is answered, without tools that change anything unless the user allows them | `test_acceptance.py` |
| A failed request and the key that answered afterwards are both recorded. Rate limits are recorded with what the provider said, and nothing that it did not say | `test_router.py`, `test_providers_and_keys.py` |
| No redirect is followed, for Gemini, Groq or xAI. Nothing reaches the other host, and neither the key nor the destination appears in a log or an error | `test_redirects.py` |
| Requests to Gemini, Groq and xAI have the right form | `test_gemini_wire_format.py`, `test_limits_and_failures.py` |

## Tested with live providers

All recordings are in [docs/evidence](evidence/README.md). In these versions a rate limit led to the next key, because each key was treated as having its own quota. That has changed: the router now waits or goes to Groq. The rows below say what happened then.

| Claim | Proof |
|---|---|
| A model can diagnose and repair an incident alone | Ten runs with Gemini 3.5 Flash-Lite alone: `cascading-config` three times, each other named scenario once, and `random` with seeds 10 and 31 |
| The router and runner work with a real provider | Run `20261217-040513-f6814f`: 17 operations in 17 turns and 47 s, $0.0263, no error, report accepted and independently verified |
| A rate-limited Gemini key does not end a run | The same run. `GEMINI_API_KEY` got a 429 at turn 17. The request succeeded about three seconds later, and no tool ran twice. The log of that version does not name the key that answered. By the code and configuration of that time it was `GEMINI_API_KEY_2` |
| A Gemini key changes at a real rate limit, and the log names both keys | Run `20261217-061428-3d514a`: `GEMINI_API_KEY` got a 429 (requests per minute) at turn 11, `GEMINI_API_KEY_2` answered, incident resolved |
| The agent goes on when a fix does not help | Run `20261217-061214-c08341`, three random faults. The restart at operation 24 is recorded as "did not help". The agent then inspected the credentials, replaced a revoked one, and everything recovered |
| A rejected Gemini key does not end a run, and the log names the key that answered | Run `20261217-061009-6e0640`: `GEMINI_API_KEY` rejected, `GEMINI_API_KEY_2` answered, incident resolved |
| Groq can take over from Gemini and finish the incident | Run `20261217-060601-e939b8`, `release-mismatch`. Gemini rejected its keys at turn 3, Groq answered the same request, found the cause, rolled the API back, verified and reported. One switch, 13 tool calls with 13 results, one change in all. 179 s, $0.0137. Run `20261217-061639-e76380`, `cascading-config`, with `test_groq_takes_over_a_real_investigation`: Groq took over at turn 5, corrected the address, restarted the API and verified. 11 calls with 11 results, two changes, 79 s, $0.0119 |
| Groq keys rotate | The same two runs and two more: `GROQ_API_KEY` met a real rate limit and `GROQ_API_KEY_2` answered. Today this happens only after a rejected key, or with `GROQ_KEY_SCOPES` |
| When both providers fail, the run stops and claims nothing | Run `20261217-055856-393933`. No change had been made, and the result is "not recovered" |
| A request that hangs does not end a run | Run `20261217-060318-bab1f7`: no answer for 300 s, then the second try succeeded and the incident was resolved. The limit is now 120 s |
| A run that ends early is reported as not recovered | Run with Gemini 3.8 Flash, stopped by its quota, and the two runs below that stopped on Groq |

In the runs with a switch or a rejected key, the Gemini keys were replaced by an invalid text in the memory of that process, after one to four actions. `.env` was not touched. So the cause of the failure was arranged, but every rejection, rate limit and answer came from the real provider.

Two tries of the switch failed first. Both are kept:

| Run | What happened | Cause | What was done |
|---|---|---|---|
| `20261217-055856-393933` | Groq answered two turns, then the run stopped at a rate limit | The router made only one pause, and Groq asked for 2 more seconds | The last provider now gets a pause for every rate limit, within 8 attempts |
| `20261217-060327-33dda3` | Groq answered four turns, then the run stopped with a 400 | Groq could not read what its model had written. The router treated that as a bad request | One more try with the same key |

The four scenario runs of 17 December, each the first try:

| Scenario | Run | Turns | Operations | Time | Cost | Cause found |
|---|---|---|---|---|---|---|
| `dependency-failure` | `20261217-060017-07ae97` | 11 | 11 | 90 s | $0.0155 | Queue memory limit cut to 256 MB, too small for the backlog |
| `release-mismatch` | `20261217-060159-f684a8` | 7 | 11 | 29 s | $0.0134 | API 3.0.0 needs schema 42, the database has 41 |
| `release-missing-setting` | `20261217-060240-976e8a` | 9 | 13 | 24 s | $0.0146 | `PUSH_BATCH_SIZE` missing for worker 1.10.0 |
| `connection-exhaustion` | `20261217-060318-bab1f7` | 19 | 19 | 417 s, of which 300 s were one request without an answer | $0.1212, of which $0.0857 is assumed for that request | `DB_POOL_SIZE` of 80 in the notification worker |

Each cause was compared with the injected fault by Claude Code, which also develops this project. No person has checked them yet. Every number in the reports also appears in a tool result, except one sum (135 connections), which is right. These four ran on the code just before the last routing fixes, which do not affect a run without a switch.

## Simulated infrastructure verification

The platform is a simulator. Its clock moves only when an operation or a check advances it, so these checks take milliseconds of real time.

| Check | What it is |
|---|---|
| `verify_recovery`, called by the agent | Recovery verification over 120 to 600 simulated seconds, as the agent chooses. It passes if every service was healthy for the last 45. All successful runs but one used the shortest: 120-second simulated recovery verification. Run `20261217-061639-e76380` used 300. In run `20261217-040513-f6814f` it took about 26 ms |
| Independent verification, after the agent has stopped | A simulated 10-minute soak on a copy of the platform, of which the last 120 seconds must be healthy, a customer request traced hop by hop, and a restart of every service from its stored settings |

A pass means that the simulated platform is healthy and stays healthy under its own rules. It is no evidence about real infrastructure or real waiting time.

## Not tested

The steps are in the [live validation checklist](DEMO.md#live-validation-checklist).

- No live run used `ask` or `--approve`. The quota gateway and the plan tool were used in the demonstrations. Tool results were shortened for Groq in two live runs, and neither of them finished.
- Whether the built-in limits are right for your project. Google does not publish them for the two Gemini models.
- **How often an incident is resolved.** Most scenarios have one live run. One success is not a rate.
- The switch after a used-up daily quota. Live, the keys were rejected instead. The routing is the same.
- The switch late in a long investigation. On Groq's free tier the history may be larger than the limit of tokens per minute. Old tool results are now shortened for that case. No live run has finished that way yet.
- The second try after Groq could not read an answer. It is tested with a stub; it did not happen again live.
- A finished run on Groq alone. One attempt was refused because of a field that Groq does not accept (fixed). The next investigated for several steps and was cut off after about 500 seconds.
- Any run on Grok (xAI).
- A finished run on Gemini 3.8 Flash, the default model.
- An agent that repairs a fault wrongly and has to undo it. In run `20261217-061214-c08341` a first fix was right but not enough.

## Test results

All for the code of the live runs, before the second phase.

| Check | Result |
|---|---|
| Offline suite, `pytest`, on the final code of the live runs | 488 passed, 9 live tests not run |
| Safeguards broken on purpose, one at a time: redirects, routing records and labels (15), routing (15), limits (21), scenarios (10) | 60 detected. The other changed nothing that can be observed: a memory limit of 350 instead of 256, where 354 is needed |
| `pip-audit` on 141 packages, `bandit` on `src/` | One package with known faults that PocketOS does not call and that has no fixed release. See the [security audit](SECURITY_AUDIT.md#dependencies) |
| Ruff lint and format | clean |
| Git guard suite, `.claude/hooks/test_pocketos_hooks.py` | 166 passed |
| One control broken on purpose at a time, 27 for limits, undo, redaction and reports | 26 detected. The other is a duplicate safeguard: closing the session has the same effect |
| Search for key-shaped text in the project and all run artifacts | none found |
| Fresh Claude Code session | All agents, skills and hooks load. A write to `docs/` and a commit from another folder were refused |

## Limits and cancellation

| Situation | Observed | Test |
|---|---|---|
| $3.60 of $4.00 spent, next request could cost $0.43 | Not sent. Report says "spending limit" | `test_request_is_not_sent_when_it_might_not_fit_in_the_budget` |
| Budget below the cost of one request | Nothing sent | `test_nothing_is_sent_when_the_first_request_does_not_fit` |
| Provider does not answer | Each attempt counts at its highest cost, so repeated tries stop at the budget | `test_timed_out_requests_count_and_use_up_the_budget` |
| Time limit during a model request | Request cancelled, no later request | `test_time_limit_cancels_a_model_request_in_flight` |
| Time limit during a tool | Tool stopped and undone, its thread has ended | `test_time_limit_stops_a_running_tool_and_undoes_it` |
| Slow or crashing tool | Undone, agent informed, run continues | `test_slow_tool_is_stopped_undone_and_reported_to_the_agent`, `test_tool_crash_is_undone_and_the_agent_can_go_on` |
| Ctrl-C | Reports written, reason "cancelled" | `test_ctrl_c_stops_the_run_and_still_writes_the_reports` |
| Agent repeats itself | Stopped | `test_agent_that_repeats_itself_is_stopped` |

## Failure handling

This is today's behaviour.

| Failure | Behaviour |
|---|---|
| Provider unavailable (503), rate limit (429) | A wait and another try, then Groq, see the [README](../README.md#which-key-and-model-answers). Without a fallback: up to four tries in an outage, up to eight at rate limits, then the run ends with the error |
| No room in the quota | The request waits, at most 240 seconds at each provider, then Groq. Without a fallback the run ends |
| Content filter blocks an answer | The model is asked again. Three in a row end the run |
| Rejected key (401) | Next key, then Groq. With a single key the run ends at once |
| Bad request (400) | Ends at once. A key quoted by the provider is removed from all files |
| Malformed or empty response | Ends with the error |
| Malformed tool arguments | Returned to the model, which can correct them |
| Remedies that fail repeatedly | Recorded as "did not help". `resolved` is refused |

## Security audit

| Requirement | Result |
|---|---|
| Keys are never logged or written | Held as secret values, sent in a header, removed from recorded text. Tests search every artifact |
| `.env` is ignored by git | Yes, and the guard also refuses `git add -f .env` |
| No shell, file or network tool | Exactly 15 tools (14 when this was audited, before `update_plan`); SDK defaults off; plugins refused |
| Agent claims cannot falsify a report | Verdict comes from the simulator. Agent text is escaped and labelled |
| Only the model provider is contacted | Library telemetry, downloads and `.env` loading are off |
| Git guard | Denies anything outside this folder, other branches, history changes, and git commands combined with a change of directory. A failure of the guard denies the command |

## Review findings and what was done

Severity is as judged after reproduction.

| Source | Finding | Severity | Resolution |
|---|---|---|---|
| Simulator | Moving the public port still passed verification | High | Fixed: the public port is checked |
| Simulator, security, code | A malformed address crashed the final verification | High | Fixed |
| Simulator | Address scheme and database name were ignored | Medium | Fixed |
| Simulator | Starving another service of connections passed | Medium | Fixed: each service needs a minimum |
| Simulator | Dependency check said "ok" while connections were exhausted | Medium | Fixed |
| Simulator | Short recovery window; wrong author and missing entries in histories | Low | Fixed |
| Simulator | Visibility of the masked fault, batch replay after a queue crash, addresses without a port | Question | Kept as designed |
| Security | Git guard missed several ways to write outside the scope | High | Fixed: stricter guard with its own tests |
| Security | Price list and telemetry could contact other hosts | Medium | Fixed: both are off |
| Security | Guard did not see changes after failed commands, or a changed branch | Medium | Fixed |
| Security | Agent text in reports was unlimited and unescaped | Low | Fixed |
| Security | Key could appear in error output | Low | Fixed |
| Agent | Operations were possible after the final report | High | Fixed |
| Agent | Report could be sent together with the checks it cites | Medium | Fixed: it must be alone |
| Agent | Turn limit restarted with each reminder | Medium | Fixed: it covers the incident |
| Agent | `partially_resolved` was not checked | Medium | Fixed: needs a measured improvement |
| Agent, SDK | Models without a price had no spending limit | Medium | Fixed: refused |
| Agent | Ctrl-C left no result | Medium | Fixed |
| Agent | A failed write of the audit file hid that a change had happened | Low | Fixed: the report says so |
| Agent | Prompt contains general troubleshooting advice | Question | Kept: it names no cause, service or value |
| SDK | Installed plugins could add tools and shell hooks | High | Fixed: refused |
| SDK | LiteLLM loaded unrelated `.env` files | High | Fixed |
| SDK | Groq might refuse the cache field | Unverified, then confirmed live | Fixed |
| Code | Untested behaviour and two tests that could not fail | Medium | Fixed |
| Code | `pytest` could start paid runs | Medium | Fixed: needs `-m live` |
| Code | List of changing operations exists in two places | Low | Kept: a difference would show in the audit tests |
| Own tests | An audit number made repeated results look different, which switched off loop detection | High | Fixed before release |
| Own tests | The first test of the Groq fix passed without the fix | Medium | Replaced by a test against a stub |

Second round, on the limits, reports and documents. Each finding was reproduced by the reviewer before it was fixed.

| Source | Finding | Severity | Resolution |
|---|---|---|---|
| Security | Connections dropped by xAI or Groq were counted as $0 | High | Fixed: every failure counts, except a clear refusal |
| Security | Answers that could not be read were counted as $0 | High | Fixed, as above |
| Security | Half a character pair in a tool argument stopped the report | Medium | Fixed |
| Security | Blocked answers were not counted as turns | Medium | Fixed: turns are counted at the connection |
| Security | Ctrl-C during the final check lost the result | Medium | Fixed: ignored until the reports are written |
| Security | Cancelling during the wait for a retry counts a request that is not open | Medium | Kept then, because it only counted too much. Gone since the second phase: nothing is counted during a wait |
| Security | Agent text could get a heading, a link or the colour of a verdict | Low | Fixed |
| Security, documents | A key in tool arguments or the report text was not removed. The model never receives the key | Low | Fixed |
| Security | Double error lines, wrong number in the turn-limit message, missing list of actions, `summary` failing on a damaged file, unclear message for a small budget, price-list download could be switched on | Low | Fixed |
| Security | xAI may not count reasoning in the longest allowed answer | Not confirmed | Stated as a limitation |
| Documents | 13 wrong or imprecise statements | Low | Fixed |

Third round, on the model router: two independent reviewers and the author's own rereading. All tests use local stubs.

| Source | Finding | Severity | Resolution |
|---|---|---|---|
| Own, security, code | Short retry delays let the keys go round without end (567 requests in 15 s) | High | Fixed: each key once, one pause per provider, at most 8 attempts in all. Changed since: one try for each quota, and more pauses at the last provider |
| Security | `GEMINI_API_BASE`, `USE_LITELLM_PROXY`, `SSL_VERIFY` and similar variables could send keys elsewhere | High | Fixed: removed at start |
| Code | A Gemini error with "403" anywhere in its text, even in a delay, looked like a rejected key | High | Fixed: the provider's own status decides |
| Code | An expired Gemini key ended the run | High | Fixed: next key |
| Code | A program error below LiteLLM looked like an outage and led to Groq | High | Fixed: the run stops |
| Security | Tool calls ran although the answer had ended abnormally | Medium | Fixed: only normal endings are accepted |
| Security | The HTTP library follows redirects, and Gemini's key goes with them | High, first judged medium | Fixed: no redirect is followed. Reproduction showed more than the key: after a 307 the other host also got the conversation, and its answer was accepted, for Groq too |
| Code | A key rejected by Groq was counted at the highest cost; a malformed Groq call could look like a rate limit | Low | Fixed |
| Security | Highest cost too low for emoji and rare scripts | Low | Fixed: one token per byte |
| Security | Swapped keys were sent; a key in the wrong variable was shown; `.env.bak` was not ignored | Low | Fixed |
| Code | Three safeguards could be removed without a failing test | Low | Fixed. Seven were then broken on purpose, one at a time, and the tests noticed each one |

Fourth round, after live run `20261217-040513-f6814f`: an audit of that run, then four independent reviewers. Security findings are in the [security audit](SECURITY_AUDIT.md).

| Source | Finding | Severity | Resolution |
|---|---|---|---|
| Run audit | The log did not say which key answered after a failure | Medium | Fixed: "request recovered" names the failed keys and the one that answered |
| Run audit | The log did not say which limit a 429 was about, or how long to wait | Medium | Fixed: recorded if the provider says so, next to the router's own delay |
| Run audit | Reports did not say that recovery is checked in simulated time | Low | Fixed |
| Documents | The report said "healthy over a 10-minute soak", but only the last 120 simulated seconds are judged | Low | Fixed: the report says so |
| Routing | A switch to Groq was described as "another key" if Groq also failed once | Low | Fixed |
| Scenarios | The two random live tests drew the same fault, one that a named scenario already has | Medium | Fixed: seeds 10 and 31 |
| Scenarios | The description of `masked-second-fault` said that the logs hide the second fault. They show it | Medium | Documentation corrected |
| Limits | With one key and no fallback, the SDK retries a used-up daily quota for two minutes, and ignores a delay that Gemini states in the text | Low to medium | Fixed in the second phase: the SDK repeats nothing any more. The router treats a single key like several |
| Limits | With one key, a retry cancelled while it waits is counted as a request | Low | Fixed in the second phase: a request is counted only when it is sent |

Fifth round, from the live runs of 17 December and a last security audit (no finding above low):

| Source | Finding | Severity | Resolution |
|---|---|---|---|
| Live run | A run on Groq ended although Groq had only asked for 2 more seconds | High for the fallback | Fixed: the last provider gets a pause for every rate limit, within 8 attempts |
| Live run | Groq's 400 for an answer that it could not read ended the run, and the model's work was counted as $0 | Medium | Fixed: one more try with the same key, counted at the highest cost |
| Live run | A request without an answer took five minutes | Medium | Fixed: 120 seconds |
| Security | A user name and password in `POCKETOS_BASE_URL` were accepted and shown | Low | Fixed: refused |
| Security | An odd character set in an error answer hid the real error; a corrupt compressed answer looked like a program error | Low | Fixed |
| Security | An http address on this machine still goes through `HTTP_PROXY`, so the proxy can read the key | Low | Open. `pocketos check` names an active proxy. The normal https addresses are not affected |

## Claude Code configuration

This is for developing the project and has no part in the agent. It is in `.claude/` at the repository root.

| Part | Content |
|---|---|
| Agents | `agent-engineer`, `code-reviewer`, `infrastructure-architect`, `sdk-researcher`, `security-auditor`, `test-engineer` |
| Skills | `pocketos-build`, `pocketos-test`, `pocketos-audit`, and the 15 of the Superpowers plugin |
| Before a file edit | Refuse paths outside this folder |
| Before a shell command | Check git commands, take a snapshot of protected files |
| After a shell command, also a failed one | Report changes to protected files or the branch |
| After a Python edit | Format and lint |
| At the end of a turn | Lint and offline tests, if sources changed |

Git checks take 0.9 to 2.4 seconds and have 30. Earlier timeouts came from several git calls per check; now there is one. If a check fails or times out, the command is refused.

## Known limitations

- The switch to Groq has two finished live runs, both with the incident only a few turns old. On the free tier (tokens per minute) Groq waits at almost every turn: 13 turns took 179 s, against 29 s on Gemini alone.
- The quota file knows only the requests of this folder. Other programs or machines with the same keys are not counted.
- Token counts are estimates until the provider has answered. The 90 % margin is meant for that.
- If keys are declared independent and are not, the provider refuses requests that the program thought possible.
- Nobody checks whether an answer of `pocketos ask` is right. Only incidents have an independent verification.
- No memory across incidents, on purpose, and no continuation of an interrupted run.
- A run on Groq alone cannot fall back to Gemini.
- The spending limit is an estimate from list prices, enforced in this program. The provider decides the bill.
- A tool is stopped at its next simulated time step, not at any instant. Steps take milliseconds.
- The final verification accepts any healthy end state, including ones that leave a poor setting in place, such as a higher connection limit instead of a smaller pool.
- The agent's root-cause text is not checked automatically. Read it next to the scenario.
- The platform is small: seven services, with no real traffic, network faults or data loss.
- The git guard reads commands before they run. It cannot foresee what a script does, so it also compares protected files afterwards. Edits to ignored files outside this folder are not noticed.
- One model works alone. A person approves changes only with `--approve`.
