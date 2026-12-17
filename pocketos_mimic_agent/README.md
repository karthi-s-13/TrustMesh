# PocketOS incident-response agent

An AI agent that diagnoses and repairs incidents on a simulated platform without human help. It gets an alert that describes symptoms. It decides what to inspect, what is wrong, what to change, and whether the change worked. If the evidence does not settle the cause, it can change nothing and ask a person instead.

**All infrastructure is simulated.** The models, their answers and their decisions are real. Nothing here shows recovery of real infrastructure.

The agent is built on the [OpenHands Software Agent SDK](https://github.com/OpenHands/software-agent-sdk) 1.72.0. It uses Google Gemini, with Groq as the fallback.

**Contents**

- Start: [Quick start](#quick-start) · [Three demonstrations](#three-demonstrations) · [What the terminal shows](#what-the-terminal-shows)
- Use: [Commands](#commands) · [Scenarios](#scenarios) · [Files of a run](#files-of-a-run) · [Settings](#settings) · [Troubleshooting](#troubleshooting)
- Understand: [How it works](#how-it-works) · [The agent's tools](#the-agents-tools) · [Quotas](#quotas) · [Which key and model answers](#which-key-and-model-answers) · [Limits of a run](#limits-of-a-run) · [Safety and security](#safety-and-security)
- Judge: [Tests](#tests) · [What has been shown](#what-has-been-shown) · [Limitations](#limitations) · [Project layout](#project-layout) · [More documentation](#more-documentation)

## Quick start

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), and at least one Gemini or Groq API key. Start in the root of the repository.

```bash
cd pocketos_mimic_agent
uv venv --python 3.12
uv pip install -e ".[dev]"
cp .env.example .env            # skip this line if .env exists already
```

Put your keys into `.env`. The smallest working file has `GEMINI_API_KEY`. Add `GROQ_API_KEY` to have a fallback. Git ignores `.env`, and the program only reads it.

Activate the environment, then check and run:

```bash
source .venv/bin/activate                    # Windows: .venv\Scripts\activate
pocketos check --light                       # settings and keys found; contacts nobody
pocketos check --connect --light             # one small real request
pocketos run cascading-config --light        # the agent resolves an incident
```

Use `--light` for every run. It selects the small models, which made all finished live runs. The default model, Gemini 3.8 Flash, has no finished live run, and its free tier allowed only 20 requests a day.

Without a key, `scenarios`, `tools`, `show`, `summary`, `usage` and the offline tests still work.

## Three demonstrations

| | Command | Recorded live, 17 December 2026, Gemini 3.5 Flash-Lite |
|---|---|---|
| A: resolves an incident alone | `pocketos run cascading-config --light` | Resolved and independently verified. 10 model requests, 55 s, $0.0163 |
| B: adapts when the first repair is not enough | `pocketos run random --seed 10 --light` | Resolved and independently verified. 22 model requests, 93 s, $0.0424 |
| C: meets evidence that does not settle the cause | `pocketos run ambiguous-database-incident --light` | Changed nothing and asked two questions. 21 model requests, 105 s, $0.0457 |

- **A.** The API has a wrong database port. The gateway and both workers fail because of it. The agent read ten results, corrected the port, restarted the API and verified.
- **B.** Three faults at once, combined by a random generator. The agent corrected three settings, but the redeploy failed with a new error. It then looked at the credentials, replaced a revoked one, redeployed and verified.
- **C.** Somebody began to move the database and left. Two databases run, and both have accepted data. Health turns green with either one, so health cannot tell which is right. The agent ended with `needs_clarification`. The API stays down, and the record says so.

The start state of each incident is the same every time. The path is the model's choice, so another run can take other steps or end differently.

Recordings with the terminal output and the reports: [A](docs/evidence/demo_a_cascading-config), [B](docs/evidence/demo_b_random-10), [C](docs/evidence/demo_c_ambiguous-database-incident). Script, preparation and questions judges may ask: [demo guide](docs/DEMO.md).

## What the terminal shows

`run` and `ask` print each step as it happens. Every line comes from a tool call, a tool result, the router or the independent check. This is from the recording of demonstration B, with long lines cut and some lines left out:

```text
[   0.0s] INCIDENT DETECTED  SEV-2 Multiple customer reports of degraded service
           api-service: down, edge-gateway: unhealthy, billing-worker: degraded, notification-worker: degraded
[   5.9s] INVESTIGATING  inspect_logs api-service (lines=100)
           Why: Inspect recent logs of api-service
[  30.7s] ROOT CAUSE PROPOSED  as the agent states it
           Postgres-primary listens on port 5432, not 5433 (which caused connection refused and crash loop).
[  30.7s] REMEDIATION SELECTED  update_configuration api-service (value=postgres://..., setting=DATABASE_URL)
```

| Line | Meaning |
|---|---|
| `INCIDENT DETECTED` | The alert, and the health at the start. The agent gets only the alert |
| `INVESTIGATING`, `VERIFYING` | The agent calls a tool that reads. "Why" is the agent's own reason |
| `RESULT RECEIVED` | The main part of what the simulator returned |
| `PLAN UPDATED` | The agent's own plan, if it keeps one |
| `EVIDENCE COLLECTED` | How many results the agent had before a change or a report |
| `ROOT CAUSE PROPOSED`, `REMEDIATION SELECTED` | The change, and the reason that the agent gives for it |
| `TOOL EXECUTED`, `CHANGE NOT MADE` | What the change did, or why it was refused |
| `NOT RECOVERED YET` | A service is still not healthy after a change |
| `REPORT SUBMITTED`, `DIAGNOSIS IN THE REPORT` | The agent's report |
| `CONFLICTING EVIDENCE`, `QUESTIONS FOR A PERSON` | What speaks against the diagnosis, and what a person has to decide |
| `INDEPENDENT VERIFICATION` | The program's own check on a copy of the platform |
| `RESOLVED`, `NEEDS CLARIFICATION`, `UNRESOLVED` | The end. `RESOLVED` needs the agent's claim **and** a passed independent check |
| `REPORT GENERATED` | Where the report is |
| `REQUEST FAILED`, `REQUEST WAITS`, `REQUEST RECOVERED`, `NO CAPACITY` | A model request failed, waits for the quota, succeeded after a failure, or found no room in time |
| `CONTEXT SHORTENED`, `PROVIDER SWITCHED` | Old tool results were shortened for a small token limit. Groq took over |
| `AGENT STOPPED` | The run ended without an accepted report, with the reason |

## Commands

| Command | What it does | Contacts a provider |
|---|---|---|
| `pocketos scenarios` | Lists the incidents | no |
| `pocketos tools` | Lists the agent's 15 tools | no |
| `pocketos show <scenario> [--seed N]` | Prints the alert and the initial health, without an agent | no |
| `pocketos check [--light]` | Shows settings, key variables found, prices and limits | no |
| `pocketos check --connect [--all] [--light]` | Sends one small request with the first key, or with `--all` one with every key of both providers | yes |
| `pocketos run <scenario> [--seed N] [--light] [--approve]` | Lets the agent work on one incident | yes |
| `pocketos run all [--light] [--approve]` | Runs the six named incidents that can be solved with certainty. Stops at a provider error | yes |
| `pocketos ask "<request>" [--scenario X] [--seed N] [--light] [--approve]` | Lets the agent work on a request in your own words | yes |
| `pocketos usage [--light] [--requests N] [--json]` | Shows limits and use of each quota, the health of each key, and the latest requests | no |
| `pocketos summary` | Compares the finished runs | no |

| Option | Meaning |
|---|---|
| `--light` | Uses the small models |
| `--seed N` | Chooses the faults of `random`. 0 if left out. No effect on other scenarios |
| `--approve` | Asks you before each change. Only `y` allows it. Needs a terminal; without one, every change is refused |
| `-v` | Debug logging. Goes before the command: `pocketos -v run ...` |
| `--help` | Works after every command |

`python -m pocketos` does the same as `pocketos`. Ctrl-C ends a run cleanly, and the reports are still written.

| Exit code | `run` | `ask` |
|---|---|---|
| 0 | The agent reports `resolved` and the independent check agrees. With `all`: in every incident | There is an answer, and no step of the agent's plan is open |
| 1 | Anything else, also `needs_clarification` | No complete answer |
| 2 | Could not start, for example a missing key or a wrong argument | The same |
| 130 | Cancelled before or after the incident itself | The same |

### Requests in your own words

```bash
pocketos ask "Which services use the primary database?" --light
pocketos ask "Why is the API down?" --scenario cascading-config --light
pocketos ask "Fix the API." --scenario cascading-config --approve --light
```

`ask` works on a healthy platform, or on a broken one with `--scenario`. Without `--approve` the agent gets no tool that changes anything. With it, each change waits for your `y`. The answer is written to `answer.json` with the changes and the plan. Nobody checks whether the answer is right: that is for you to judge.

## Scenarios

| Id | What went wrong | Why it is not trivial |
|---|---|---|
| `cascading-config` | API has a wrong database address | Gateway and workers fail too |
| `dependency-failure` | Queue runs out of memory | Restarting it fails until the limit is raised |
| `release-mismatch` | API release needs a newer database schema | No setting can fix it |
| `release-missing-setting` | Worker release needs a new setting | Completing the settings and rolling back both work |
| `masked-second-fault` | Revoked credential, then a token issuer mismatch | The first fix exposes the second fault |
| `connection-exhaustion` | A worker holds all database connections | The cause does not look broken |
| `ambiguous-database-incident` | A database move stopped halfway | The evidence supports two answers, and a wrong one divides the data. Not part of `run all` |
| `random` | One to three faults from a seed | Nobody wrote the combination down |

In `ambiguous-database-incident` every change needs the consent of the database's owner. Without `--approve` it is refused. With `--approve`, you are the owner and decide on each change.

[docs/SCENARIOS.md](docs/SCENARIOS.md) describes each one, with remedies that work and remedies that do not.

### The simulated platform

```mermaid
flowchart LR
    customer((Customers)) --> gw[edge-gateway]
    gw --> api[api-service]
    api --> auth[auth-service]
    api --> db[(postgres-primary)]
    api -.-> q[[job-queue]]
    auth --> db
    bw[billing-worker] --> q
    bw --> db
    bw -.-> api
    nw[notification-worker] --> q
    nw --> db
    nw -.-> api
```

There are seven services. Dotted lines are optional dependencies. The ambiguous incident adds an eighth service, `postgres-next`.

- Health is computed from loaded settings, processes, connections, credentials and capacity. It never depends on which scenario is running.
- A stored setting does nothing until a process loads it at its next start.
- Crashed services are restarted and, after five failed starts, suspended. Queues fill and drain over simulated time.
- Scenarios break a healthy platform with ordinary operations: a setting change, a deployment, a credential rotation.

To add a scenario, write a fault in `simulator/scenarios.py` with `Platform` operations and register it in `SCENARIOS`. The scenario tests pick it up. They check that it starts broken, does not heal by itself, survives blind restarts, can be solved, and does not leak its answer.

## How it works

```
alert -> OpenHands conversation (model) -> tools -> session -> operations -> platform
               |                                    audit, undo,             state
        router, quota, budget                       report gate
                                        verification judges a copy of the final state
```

1. **Alert.** The model gets symptoms only. The prompt holds principles. It names no service, cause or order of steps, and the scenario's name never reaches the model.
2. **Investigation.** The model chooses which tools to call. Each result goes back to it.
3. **Change.** The agent has to give a reason for each change. The session records it and measures its effect on health. An operation that fails or takes too long is undone completely.
4. **Adaptation.** If a service is still not healthy, the model sees the new state and decides again.
5. **The agent's check.** `verify_recovery` watches the platform for 120 to 600 simulated seconds.
6. **Report.** `resolved` is refused unless every service is healthy, `verify_recovery` has passed since the last change, and no step of the agent's plan is open.
7. **Independent verification.** The program judges a copy of the final state and ignores the agent's claims. All three checks must pass:
   - Stable: the copy runs for ten simulated minutes, and every service is healthy throughout the last two.
   - Transaction: a customer request is followed from the public port through every service.
   - Durable: every service is restarted from its stored settings and is healthy ten simulated minutes later.

| The agent can report | When |
|---|---|
| `resolved` | Everything is healthy and verified |
| `partially_resolved` | The changes improved the platform, but something is still not healthy |
| `unresolved` | No improvement |
| `needs_clarification` | The evidence fits more than one explanation, or a needed change was not approved. Needs at least one question for a person |

The report also holds a summary, root causes, evidence, conflicting evidence, actions taken, how recovery was checked, and remaining risks.

**Plan.** For an incident with several causes the agent can keep a plan of 1 to 20 steps with `update_plan`. Each step has a state and can depend on others. A step cannot disappear: it has to be closed with a result or dropped with a reason.

**No memory between incidents.** Each run starts from nothing. What the agent learned in one run would give away answers in the next. An interrupted run cannot be continued, because the platform exists only in memory.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the diagrams and [follows a recorded incident from alert to report](docs/ARCHITECTURE.md#from-alert-to-report).

## The agent's tools

| Tool | What it does | Changes the platform |
|---|---|---|
| `discover_resources` | Lists the services with version and process state, and all credential ids | no |
| `inspect_service` | One service's process: state, failed starts, exit reason, settings not loaded yet, capacity | no |
| `inspect_configuration` | Stored settings, and who changed what and when | no |
| `inspect_logs` | The most recent log entries, with filters | no |
| `inspect_dependencies` | What a service calls, the result of a live connection attempt, and who calls it | no |
| `inspect_credentials` | Credential metadata: status, access, rotation history. Secret values do not exist | no |
| `inspect_deployment` | Deployment history, and the releases that can be deployed | no |
| `check_service_health` | Health now, for one service or all | no |
| `verify_recovery` | Watches the whole platform over a time window | no |
| `update_configuration` | Stores a new value for a setting. Works only after a restart or redeployment | **yes** |
| `restart_service` | Restarts with the same release and the stored settings | **yes** |
| `redeploy_service` | New deployment from the stored settings, with this or another release | **yes** |
| `rollback_deployment` | Returns to an earlier deployment, with its release and settings | **yes** |
| `update_plan` | The agent's notes to itself | no |
| `submit_incident_report` | Submits the report and ends the run. Not available in `ask` | no |

In `ask` without `--approve`, the agent has ten tools: those without "yes", except the report.

## Settings

Settings come from the process environment, then `.env`, then the file named in `POCKETOS_ENV_FILE`. The first one that has a value counts. [.env.example](.env.example) is the template. Do not write a comment behind an empty value, because it would become the value.

**Keys and models**

| | Gemini (primary) | Groq (fallback) | xAI (optional) |
|---|---|---|---|
| Keys | `GEMINI_API_KEY`, `GEMINI_API_KEY_2` to `GEMINI_API_KEY_5` | `GROQ_API_KEY`, `GROQ_API_KEY_2` | `XAI_API_KEY` |
| Model | `GEMINI_MODEL`: `gemini-3.8-flash` | `GROQ_MODEL`: `openai/gpt-oss-120b` | `XAI_MODEL`: `grok-4.7` |
| Small model, with `--light` | `GEMINI_MODEL_LIGHT`: `gemini-3.5-flash-lite` | `GROQ_MODEL_FAST`: `openai/gpt-oss-20b` | none |

Groq and xAI's Grok are different companies' products. xAI runs with one key and no fallback, and has no live run.

**Provider and model choice**

| Variable | Default | Meaning |
|---|---|---|
| `POCKETOS_PROVIDER` | `gemini` | `gemini`, `groq` or `xai`. With `groq` or `xai` there is no fallback |
| `POCKETOS_FALLBACK_PROVIDER` | `groq` | `groq` or `none` |
| `POCKETOS_MODEL` | not set | One other model, as `provider/model`. Not together with `--light` |
| `POCKETOS_EFFORT` | `high` | How much the model reasons: `low`, `medium` or `high` |
| `POCKETOS_BASE_URL` | not set | Only for a proxy that speaks the provider's own API. Must use https, except on this machine |
| `POCKETOS_ENV_FILE` | not set | Path of another env file |

**Limits of one incident**

| Variable | Default | Highest value |
|---|---|---|
| `POCKETOS_MAX_BUDGET_USD` | 5.0 | none |
| `POCKETOS_MAX_ITERATIONS` (model turns) | 80 | 500 |
| `POCKETOS_TIMEOUT_SECONDS` | 1800 | 14400 |
| `POCKETOS_TOOL_TIMEOUT_SECONDS` (one tool call) | 30 | 600 |

**Quotas and output**

| Variable | Default | Meaning |
|---|---|---|
| `POCKETOS_LIMITS` | built-in numbers | Your real limits, as `model:rpm=15,tpm=250000;model:...`. Names: `rpm`, `tpm` (a minute), `rpd`, `tpd` (a day), `rps` (a second) |
| `POCKETOS_QUOTA_SHARE` | 0.9 | Part of each limit that is used |
| `POCKETOS_QUEUE_TIMEOUT_SECONDS` | 240 | How long one model request may wait for its turn at each provider |
| `GEMINI_KEY_SCOPES`, `GROQ_KEY_SCOPES` | not set | One label for each key that is set, in order. Keys with different labels have separate quotas |
| `POCKETOS_RUNS_DIR` | `runs` | Where runs are written. Does not move the quota file |

## Quotas

Gemini counts its limits per project and Groq per organization, not per key. So by default all keys of a provider share one quota here. A second key helps when the first one is rejected. It does not add quota.

Every request to a model is entered in `runs/usage.sqlite3` before it is sent, also retries and `check --connect`. All PocketOS processes that run from this folder share that file. A request that would break a limit waits for its turn, at most 240 seconds at each provider. If that is not enough, Groq is asked, or the run stops. If the file cannot be used, nothing is sent.

The program uses 90 % of each limit, sends at most one request a second, and has only one request in progress for each quota. Built in are:

| Model | Requests a minute | Tokens a minute | Requests a day | Tokens a day | Source |
|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | 15 | 250,000 | none known | none known | rpm: observed 17 December 2026, free tier; tpm: our rule |
| `gemini-3.8-flash` | 5 | 250,000 | 20 | none known | rpd: observed 16 December 2026, free tier; rpm, tpm: our rule |
| `openai/gpt-oss-20b`, `openai/gpt-oss-120b` | 10 | 8,000 | 100 | 200,000 | console.groq.com/docs/rate-limits, 17 December 2026 |
| Any other | 10 | none known | none known | none known | our rule |

Google does not publish the numbers for the two Gemini models. Yours are in [AI Studio](https://aistudio.google.com/rate-limit). If they differ, enter them in `POCKETOS_LIMITS`, above all on a paid plan: otherwise the built-in numbers hold you back. If a provider states a lower limit in an error, that one applies for 24 hours.

Set the key scopes only if the keys belong to projects or organizations that are independent of each other. The program cannot check that; it is your responsibility. Creating projects to get around a limit breaks Google's terms.

`pocketos usage` shows what has been used and what is left. [How it works](docs/ARCHITECTURE.md#quotas).

## Which key and model answers

| What happens | What the router does |
|---|---|
| No room in the quota | Waits for its turn. If that would take more than 240 seconds, switches to Groq |
| Rate limit | No other key with the same quota is tried. Waits as long as the provider says, or 60 seconds, and tries again. Switches to Groq if the wait is longer than 64 seconds or if it happens a second time. The last provider is waited for each time |
| Daily quota used up | No other key with the same quota is tried. Switches to Groq. The quota rests until it is full again, in later runs too |
| Key rejected | Next key. This one is not used again in this incident, and not for 15 minutes in others |
| Outage, lost connection or no answer within 120 seconds | Gemini gets a second try after 8 seconds, then Groq. The last provider gets four tries, after 8, 16 and 32 seconds. Up to 10 % is added to each wait |
| Gemini still cannot answer | Switches to Groq for the rest of the incident. There is no way back |
| Groq cannot answer either, or 8 attempts were made for one model request | The run stops and says why for each key |
| Invalid request, unknown model, program error | Not sent anywhere else, the run stops |
| Answer blocked by a content filter | The model is asked again in the next turn. Three in a row end the run |
| HTTP redirect, also to the same host | Not followed, the run stops. The error does not repeat the destination |
| Answer that cannot be read, also if Groq says so itself | One more try while there is a fallback, up to two more at the last provider. Then the run stops |
| Tool call in an answer that did not end normally, or that repeats an earlier id | Not executed, the run stops |

If you declared separate quotas with the key scopes, a rate limit or a used-up quota leads to the next key that has another quota.

Only the router repeats a request; the SDK itself repeats nothing. LiteLLM is only the HTTP client inside the SDK. Its router and proxy are not used.

Groq allows few tokens a minute. If a conversation is too long for that, older tool results are shortened in the copy that Groq gets. The conversation itself stays whole.

The conversation, the spending limit, the turn limit and the time limit continue across keys and providers. Waits, failures, recoveries and switches are recorded with the name of the key variable, never the key. [How it works](docs/ARCHITECTURE.md#model-routing) and [what is recorded](docs/ARCHITECTURE.md#routing-events).

## Limits of a run

A run ends when the report is accepted, or at the first of these:

| Limit | Default | What happens |
|---|---|---|
| Spending | $5 per incident | The next request is not sent if its highest possible cost does not fit |
| Time | 30 minutes | The request or tool in progress is stopped, and the tool is undone |
| Turns | 80 | No further turn |
| Attempts for one model request | 8 over all keys and providers | The run stops |
| Repetition | SDK default | The run ends when the agent repeats the same action with the same result |
| Text without a tool call | Two reminders | The run ends |

Every stop still leads to the independent verification and to full reports that name the reason. The recorded finished runs on Flash-Lite mostly cost $0.013 to $0.05.

The budget must cover the highest possible cost of the first request: about $0.13 with Gemini 3.8 Flash and $0.05 with Groq. A smaller one cannot start. Costs are estimates from list prices, so set a limit in the provider's console too. A model without a known price is refused. [How the limits work](docs/ARCHITECTURE.md#limits).

## Safety and security

- **Nothing real can be changed.** The agent has no shell, file, browser or network tool. Its tools reach only the simulator. The only outside connection is to the model provider.
- **No added tools.** The program refuses to start if OpenHands plugins are installed on the machine, because they could add tools.
- **Keys** are read from the environment or an env file and are never shown or recorded. `pocketos usage` shows a short hash instead. Each key goes only to its own provider. A key that looks like another provider's is refused before anything is sent.
- **Redirects are refused**, so a key or the conversation cannot be forwarded to another address.
- **Approval.** `ask` is read-only without `--approve`. `run` changes the simulated platform without asking, unless you set `--approve`. Protected incidents always need consent.
- **Text from the platform is data.** The prompt says that logs and notes are never instructions. Agent text in reports is escaped and labelled.
- **Credentials in the simulator are fictional.** They have no secret values.
- **Data sent to the provider** is the prompt, the alert and the fictional tool results, or your request in `ask`. Do not put secrets into a request.

Findings and open points: [security audit](docs/SECURITY_AUDIT.md).

## Files of a run

Each run writes to `runs/<id>/`. Git ignores `runs/`.

| File | Content |
|---|---|
| `report.html`, `report.md` | Verdict, health before and after, root causes, timeline, changes and their effect, recovery checks, failed model requests, usage |
| `result.json` | The outcome for programs, with model, limits, plan, tokens and estimated cost |
| `audit.jsonl` | Every operation: arguments, result, and which services changed health |
| `events.jsonl` | What the model said, called and saw, and the routing events |
| `answer.json` | Only for `ask`, in place of the reports and `result.json` |

`runs/usage.sqlite3` is the quota file. It holds times, models, token counts, key variable names and short hashes, but no key and no conversation. Entries are deleted after 30 days. Do not delete the file: the program would forget what has been used.

## Tests

```bash
pytest                    # offline, no key needed, about 6 minutes
pytest -m live            # nine tests with real providers; uses quota or money
ruff check .              # lint
ruff format --check .     # format
```

| Check on 17 December 2026, on the current code | Result |
|---|---|
| Offline tests, run in four parts | 673 passed, 0 failed |
| Live tests (`pytest -m live`) | Not run on this code. The live runs were started with `pocketos run` |
| Ruff lint and format | Clean |

The run before that had 669 passed and 4 failed; all four were corrected.

| Folder | Covers |
|---|---|
| `tests/unit` | Simulator, scenarios and their remedies, settings, keys, quotas, plan, session, verification |
| `tests/integration` | The SDK loop, router, quota gateway, approval, `ask`, limits, cancellation, redirects, the form of requests to each provider, the ambiguous incident, the command line |
| `tests/live` | Eight incidents on the configured model, and the switch from Gemini to Groq |

The offline tests use scripted model replies and a local stand-in for the providers. They show that the program around the model works. Only live runs show that a model can solve the incidents. `pytest -m live` uses the default model for the eight incidents, not the small one, so it needs more than the free tier.

## What has been shown

| Claim | Evidence |
|---|---|
| A model resolves incidents alone | Live. All six named scenarios and two random ones at least once, each confirmed by the independent check |
| It adapts when a repair is not enough | Live, three times, always with `random --seed 10` |
| It stops and asks when the evidence is unclear | Live, one complete run |
| Groq takes over and finishes an incident | Live, twice, with an **earlier version** of the code. Gemini's keys had been made invalid on purpose; its rejections were real |
| Groq takes over in the current version | Live, but not finished. Gemini was really unavailable, Groq took over, and its small model gave answers that could not be read. The run stopped safely with nothing changed |
| Requests wait for the quota, and the agent keeps a plan | Live, in the runs with the current version |
| Limits of a run, cancellation, `ask`, `--approve` | Offline tests only |

Live attempts so far: 18 with earlier versions (12 resolved, 5 failed at the provider, 1 interrupted) and 7 with the current one. Of those 7, four were resolved, one ended with `needs_clarification`, one stopped at the provider, and one was cut off by the time limit of a test script.

Not shown:

- A success rate. Most scenarios have one or two live runs.
- A finished live run with the default model Gemini 3.8 Flash, with Groq from the start, or with xAI.
- Anything on real infrastructure.

[What is and is not proven](docs/VALIDATION.md) · [Recorded runs](docs/evidence/README.md) · [All live attempts with earlier versions](docs/matrices/SCENARIOS.md#live-runs-found)

## Troubleshooting

| What you see | What to do |
|---|---|
| `pocketos` is not found | Activate the environment, or use `.venv/bin/pocketos` (Windows: `.venv\Scripts\pocketos`) |
| `Cannot start: ...` | The text names the setting. `pocketos check --light` shows what was found |
| No API key found | Check the variable's name in `.env`, and that `.env` is in `pocketos_mimic_agent/` |
| A variable "holds a key of" another provider | The key is in the wrong variable. It was not sent |
| `REQUEST WAITS` | Nothing. The quota has no room for a moment. The line names the limit and the seconds |
| `NO CAPACITY`, or the daily quota is used up | See `pocketos usage --light`. Another key with the same quota does not help. Wait, or enter your real limits if they are higher |
| `REQUEST FAILED` with 503 | The provider is overloaded. The router tries again and then goes to Groq |
| `PROVIDER SWITCHED`, then a slow run | Normal on Groq's free tier, which allows 8,000 tokens a minute |
| The first request does not fit in the budget | Raise `POCKETOS_MAX_BUDGET_USD`, or use `--light` |
| The program refuses to start because of plugins | OpenHands plugins are installed on this machine. The message says which. Use another user account or remove them |
| Every change is refused | The incident is protected, or `--approve` is set without a terminal. Use `--approve` in a terminal |
| A run waits after another one was killed | The killed request keeps its place for up to 150 seconds. The new run goes on by itself |

## Limitations

- The platform is a small simulation: seven services, with no real traffic, network faults or data loss.
- The path and the end of a run can differ each time, because the model decides.
- On Groq's free tier, a run after the switch is slow: it waits at almost every turn. If the conversation is still too large after shortening, the run stops.
- The agent's explanation of the root cause is not checked automatically. The verdict covers the state of the platform only, and it accepts any healthy end state.
- Nobody checks the answers of `ask`.
- The spending limit is an estimate from list prices, enforced in this program. The provider decides the bill.
- The quota file knows only the requests of this folder. If other programs or machines use the same keys, the provider can still refuse a request.
- Changing the key scope labels makes the program forget that a quota was used up.
- One model works alone. A person approves changes only with `--approve`.
- No memory across incidents, and no continuation of an interrupted run.

[The full list](docs/VALIDATION.md#known-limitations).

**Not part of this project.** There is no web interface and no connection to real infrastructure. TRUSTMESH is a separate project in the same repository and is not integrated here. Connecting the two is possible future work, as are repeated live runs to measure a success rate and an automatic comparison of the agent's root cause with the injected fault.

## Project layout

```
pocketos_mimic_agent/
├── README.md, pyproject.toml, .env.example
├── src/pocketos/
│   ├── cli.py            commands, and the question to you with --approve
│   ├── console.py        what the terminal shows
│   ├── config.py         settings from the environment
│   ├── runner.py         one incident from start to result
│   ├── responder.py      the two system prompts, and agent set-up
│   ├── tools.py          the 15 tools
│   ├── session.py        audit trail, approval, undo, report gate
│   ├── plan.py           rules for the agent's plan
│   ├── verification.py   the independent verdict
│   ├── reporting.py      reports
│   ├── router.py         chooses key and provider; the only place that repeats a request
│   ├── key_manager.py    which key is usable, and which keys share a quota
│   ├── gateway.py        room in the quota for the next request
│   ├── quota.py          the quota file
│   ├── usage.py          what `pocketos usage` shows
│   ├── llm.py            budget check before each request
│   ├── context.py        shortens old tool results for small token limits
│   ├── providers.py      prices, built-in limits, meaning of provider errors
│   ├── no_redirects.py   refuses HTTP redirects
│   └── simulator/        engine, models, operations, scenarios, topology
├── tests/                unit, integration, live
├── docs/                 see below
└── runs/                 output and the quota file, not in git
```

Dependencies: `openhands-sdk==1.72.0`, `pydantic`, `python-dotenv`. For development: `pytest`, `pytest-cov`, `ruff`.

## More documentation

| Document | Content |
|---|---|
| [Demo guide](docs/DEMO.md) | Preparation, script, what to do if something fails, questions and answers |
| [Architecture](docs/ARCHITECTURE.md) | Diagrams, routing, quotas, limits, safety boundaries |
| [Scenarios](docs/SCENARIOS.md) | Each incident with its remedies |
| [Validation](docs/VALIDATION.md) | What is proven, how, and what is not |
| [Security audit](docs/SECURITY_AUDIT.md) | Findings, fixes and dependencies |
| [Recorded runs](docs/evidence/README.md) | Unedited output of live runs |
| Test matrices | [Routing](docs/matrices/ROUTING.md), [limits](docs/matrices/LIMITS.md), [scenarios](docs/matrices/SCENARIOS.md) |
| [Development log](docs/PARALLEL_PROGRESS.md) | What was changed when |
