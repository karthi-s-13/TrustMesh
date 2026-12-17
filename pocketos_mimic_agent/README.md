# PocketOS incident-response agent

A language model, running in the [OpenHands Software Agent SDK](https://github.com/OpenHands/software-agent-sdk), diagnoses and repairs incidents on a simulated platform without human help. It receives an alert that describes symptoms. It decides what to inspect, what is wrong, what to change and whether the change worked.

Everything is local and fictional. The agent has 15 tools: 13 simulator operations, one that keeps its own plan, and one that submits the report. It has no shell, file, browser or network tool, and the only outside connection is to the model provider: Gemini, with Groq as the fallback, or xAI.

All infrastructure is simulated. Nothing here shows recovery of real infrastructure.

It can also answer a request in your own words (`pocketos ask`). Then it can only read, unless you allow changes and approve each one.

## Three demonstrations

| | Command | Recorded live |
|---|---|---|
| A: resolves an incident alone | `pocketos run cascading-config --light` | Resolved and independently verified in 55 s |
| B: adapts when the first repair is not enough | `pocketos run random --seed 10 --light` | Resolved and independently verified in 93 s, after a failed redeploy |
| C: meets evidence that does not settle the cause | `pocketos run ambiguous-database-incident --light` | Changed nothing and asked two questions, in 105 s |

All infrastructure is simulated. How to show them: [demo guide](docs/DEMO.md). What was recorded: [validation](docs/VALIDATION.md#the-three-demonstrations).

## What has been shown

The live runs in this table were made with the versions of 16 and 17 December 2026 that came before the quota gateway, the plan tool, `ask` and `--approve`.

| | |
|---|---|
| Live, with Gemini 3.5 Flash-Lite | All six scenarios and two random incidents resolved, each confirmed by the independent check. `cascading-config` three times, the others once. Typically 25 to 120 s and $0.013 to $0.05. Twice a key met a rate limit and the next request succeeded. In those versions it went to the next key; now the router waits or uses Groq. In one random incident the first fix did not help and the agent looked further |
| Live, from Gemini to Groq | Twice, in `release-mismatch` and `cascading-config`: Gemini rejected its keys, which had been made invalid on purpose, and Groq went on, repaired, verified and reported. Two earlier tries stopped safely and led to two fixes |
| Offline tests only | The limits, cancellation, that a wrong remedy fails, and everything named above the table as newer than the live runs |
| Not shown | A finished live run with Gemini 3.8 Flash, the default model, or with Groq from the start. A success rate: most scenarios have one live run |

There were 18 live attempts in all: 12 resolved, five failed at the provider and one was interrupted ([list](docs/matrices/SCENARIOS.md#live-runs-found)).

[Recorded runs](docs/evidence/README.md) · [What is and is not proven](docs/VALIDATION.md) · [Demo script](docs/DEMO.md)

## Setup

Needs Python 3.12 or newer and [uv](https://docs.astral.sh/uv/). Start in the root of the repository.

```bash
cd pocketos_mimic_agent
uv venv --python 3.12
uv pip install -e ".[dev]"
cp .env.example .env
```

Skip the last line if `.env` exists already. It is ignored by git and only ever read. Fill in the keys that you have:

| | Gemini (primary) | Groq (fallback) |
|---|---|---|
| Keys | `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, `_3`, `_4`, `_5` | `GROQ_API_KEY`, `GROQ_API_KEY_2` |
| Model | `GEMINI_MODEL=gemini-3.8-flash` | `GROQ_MODEL=openai/gpt-oss-120b` |
| Small model, with `--light` | `GEMINI_MODEL_LIGHT=gemini-3.5-flash-lite` | `GROQ_MODEL_FAST=openai/gpt-oss-20b` |

`POCKETOS_PROVIDER=gemini` and `POCKETOS_FALLBACK_PROVIDER=groq` are the defaults. `POCKETOS_FALLBACK_PROVIDER=none` turns the fallback off. With `POCKETOS_PROVIDER=groq` there is no fallback. xAI's Grok (`POCKETOS_PROVIDER=xai`, `XAI_API_KEY`, `XAI_MODEL`) also still works, with one key and no fallback. Groq and Grok are different companies' products.

Activate the environment first: `source .venv/bin/activate`, or `.venv\Scripts\activate` on Windows.

```bash
pocketos check                    # settings, keys found, prices. Contacts nobody
pocketos check --connect          # one small request with the first key of the selected provider
pocketos check --connect --all    # one small request with every key, Gemini and Groq, reported separately
```

None of them shows a key. Each request of `--connect` may cost a fraction of a cent. It counts against the quota like any other, and is not sent if the quota has no room. Add `--light` to check the small models instead.

Without a key, `scenarios`, `tools`, `show`, `summary`, `usage` and the offline tests work.

## Quotas

Gemini counts its limits per project and Groq per organization, not per key. So by default all keys of a provider share one quota here. A second key helps when the first one is rejected. It does not add quota.

Every request to a model is entered in `runs/usage.sqlite3` before it is sent, also retries and `check --connect`. All PocketOS processes that run from this folder share that file. A request that would break a limit waits for its turn, at most 240 seconds at each provider. If that is not enough, Groq is asked, or the run stops. If the file cannot be used, nothing is sent.

The program uses 90 % of each limit. Built in are:

| Model | Requests a minute | Tokens a minute | Requests a day | Tokens a day | Source |
|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | 15 | 250,000 | none known | none known | rpm: observed 17 December 2026, free tier; tpm: our rule |
| `gemini-3.8-flash` | 5 | 250,000 | 20 | none known | rpd: observed 16 December 2026, free tier; rpm, tpm: our rule |
| `openai/gpt-oss-20b`, `openai/gpt-oss-120b` | 10 | 8,000 | 100 | 200,000 | console.groq.com/docs/rate-limits, 17 December 2026 |

Google does not publish the numbers for the two Gemini models. Yours are in [AI Studio](https://aistudio.google.com/rate-limit). Enter them if they differ, above all on a paid plan: otherwise the built-in numbers hold you back. `gemini-3.8-flash` gets only 18 requests a day with them, and an incident takes 14 to 20 or more.

| Setting | Meaning |
|---|---|
| `POCKETOS_LIMITS` | Your limits, as `model:rpm=15,tpm=250000;model:...`. Names: `rpm`, `tpm`, `rpd`, `tpd`, `rps` |
| `POCKETOS_QUOTA_SHARE` | Part of each limit that is used. 0.9 if not set |
| `POCKETOS_QUEUE_TIMEOUT_SECONDS` | How long one model request may wait for its turn at each provider, in seconds. 240 if not set |
| `GEMINI_KEY_SCOPES`, `GROQ_KEY_SCOPES` | One label for each key that is set, in order. Keys with different labels have separate quotas |

Set the scopes only if the keys belong to projects or organizations that are independent of each other. The program cannot check that; it is your responsibility. Creating projects to get around a limit breaks Google's terms.

`pocketos usage` shows what has been used and what is left. [How it works](docs/ARCHITECTURE.md#quotas).

## Which key and model answers

| What happens | What the router does |
|---|---|
| No room in the quota | Waits for its turn. If that would take more than 240 seconds, switches to Groq |
| Rate limit | No other key with the same quota is tried. Waits as long as the provider says, or 60 seconds, and tries again. Switches to Groq if the wait is longer than 64 seconds or if it happens a second time. The last provider is waited for each time |
| Daily quota used up | No other key with the same quota is tried. Switches to Groq. The quota rests until it is full again, in later runs too |
| Key rejected | Next key. This one is not used again in this incident, and not for 15 minutes in others |
| Outage, lost connection or no answer within 120 seconds | Gemini gets a second try after 8 seconds, then Groq. The last provider gets four tries, after 8, 16 and 32 seconds. Up to 10 % is added to each wait |
| Gemini still cannot answer | Switches to Groq for the rest of the incident |
| Groq cannot answer either, or 8 attempts were made for one model request | The run stops and says why for each key |
| Invalid request, unknown model, program error | Not sent anywhere else, the run stops |
| Answer blocked by a content filter | The model is asked again in the next turn. Three in a row end the run |
| HTTP redirect, also to the same host | Not followed, the run stops. The error does not repeat the destination |
| Answer that cannot be read, also if Groq says so itself | One more try at most, then the run stops |
| Tool call in an answer that did not end normally, or that repeats an earlier id | Not executed, the run stops |

If you declared separate quotas with `GEMINI_KEY_SCOPES` or `GROQ_KEY_SCOPES`, a rate limit or a used-up quota leads to the next key that has another quota.

The same rules hold with a single key. The SDK itself repeats nothing.

Groq allows few tokens a minute. If a conversation is too long for that, older tool results are shortened in the copy that Groq gets. The conversation itself stays whole.

The conversation, the spending limit, the turn limit and the time limit continue across keys and providers. Waits, failed requests, recoveries and switches are shown on the console and recorded in `events.jsonl`, `result.json` and the report, with the name of the key variable, never the key. [How it works](docs/ARCHITECTURE.md#model-routing) and [what is recorded](docs/ARCHITECTURE.md#routing-events).

## Run

```bash
pocketos show cascading-config           # the alert and what is broken
pocketos run cascading-config --light    # let the agent resolve it
pocketos ask "Why is the API down?" --scenario cascading-config --light
pocketos summary                         # compare all finished runs
```

| Command | What it does | Contacts a provider |
|---|---|---|
| `pocketos scenarios` | Lists the incidents | no |
| `pocketos tools` | Lists the agent's 15 tools | no |
| `pocketos show <scenario> [--seed N]` | Prints the alert and the initial health, without an agent | no |
| `pocketos check [--light]` | Shows settings, key variables found, prices and limits | no |
| `pocketos check --connect [--all] [--light]` | Also sends one small request, or with `--all` one with every key | yes |
| `pocketos run <scenario> [--seed N] [--light] [--approve]` | Lets the agent work on one incident. `--approve` asks you before each change | yes |
| `pocketos run all [--light] [--approve]` | Runs all six named incidents. Stops at a provider error | yes |
| `pocketos ask "<request>" [--scenario X] [--seed N] [--light] [--approve]` | Lets the agent work on a request in your own words | yes |
| `pocketos usage [--light] [--requests N] [--json]` | Shows limits and use of each quota, the health of each key, and the latest requests | no |
| `pocketos summary` | Compares the finished runs in `runs/` | no |

`<scenario>` is an id from the [list below](#scenarios). `--seed` only affects `random` and is 0 if left out. `--light` uses the small models. `pocketos -v <command>` adds debug logging, and `--help` works after every command.

**`ask`** works on a healthy platform, or on a broken one with `--scenario`. Without `--approve` the agent has no tool that changes anything. With it, the agent can change something, and each change waits for your `y`. `--approve` needs a terminal; without one, every change is refused. The answer is written to `answer.json` with the changes made and the plan. `ask` exits with 0 if there is an answer and no step of the agent's own plan is open. Nobody checks whether the answer is right: that is for you to judge.

Each run and each request starts from nothing. The agent remembers no earlier incident. That is on purpose: what it learned in one run would give away answers in the next, and the results could not be compared. An interrupted run cannot be continued, because the platform exists only in memory.

`run` prints each decision as it happens. It exits with 0 only if the agent reports `resolved` **and** an independent check agrees, 1 if not, and 2 if it could not start. Ctrl-C ends a run cleanly. Each run writes to `runs/<id>/`:

| File | Content |
|---|---|
| `audit.jsonl` | every operation: arguments, result, and which services changed health |
| `events.jsonl` | what the model said, called and saw, and the routing events |
| `report.html`, `report.md` | verdict, health before and after, root causes, timeline, remediation history, recovery checks, failed model requests, usage |
| `result.json` | machine-readable outcome, with model, limits, plan, tokens and estimated cost |
| `answer.json` | only for `ask`, in place of the reports: request, answer, changes, plan, tokens and estimated cost |

All settings are described in `.env.example`. By default an incident may cost $5, take 30 minutes and use 80 model turns. Costs are estimates from list prices, so set a limit in the provider's console too ([how the limits work](docs/ARCHITECTURE.md#limits)). A model without a known price is refused. The agent also refuses to start if OpenHands plugins are installed on the machine, because the SDK would load them and they can add tools.

## Scenarios

| Id | What went wrong | Why it is not trivial |
|---|---|---|
| `cascading-config` | API has a wrong database address | Gateway and workers fail too |
| `dependency-failure` | Queue runs out of memory | Restarting it fails until the limit is raised |
| `release-mismatch` | API release needs a newer database schema | No setting can fix it |
| `release-missing-setting` | Worker release needs a new setting | Completing the config and rolling back both work |
| `masked-second-fault` | Revoked credential, then a token issuer mismatch | The first fix exposes the second fault |
| `connection-exhaustion` | A worker holds all database connections | The cause does not look broken |
| `random` | One to three faults from a seed | Nobody wrote the combination down |

[docs/SCENARIOS.md](docs/SCENARIOS.md) describes each one, with remedies that work and remedies that do not.

## How it works

```
alert -> OpenHands Conversation (model) -> tools -> IncidentSession -> Operations -> Platform
                                                      audit, report gate              state
                                         verification.py judges a copy of the final state
```

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the diagrams and [follows a recorded incident from alert to report](docs/ARCHITECTURE.md#from-alert-to-report). In short:

- **`simulator/`** keeps real state. Health is computed from loaded configuration, processes, connections, credentials and capacity. Stored settings do nothing until a process loads them. Crashed services are retried and then suspended, and queues fill and drain over time. Scenarios break the platform with ordinary operations, and health never depends on which scenario is running.
- **`tools.py`** defines the OpenHands tools.
- **`config.py`** reads the provider, models, keys and limits.
- **`router.py`** chooses the key and provider for each model request. Only it repeats a request.
- **`gateway.py`** and **`quota.py`** let a request go only if the quota has room, and count it.
- **`context.py`** shortens old tool results for a provider with a small token limit.
- **`plan.py`** checks the plan that the agent can keep with `update_plan`. It has steps, states and dependencies.
- **`llm.py`** checks the budget before every model request.
- **`responder.py`** holds the system prompt: principles, with no service names, causes or fixed steps.
- **`session.py`** records the audit trail, undoes operations that fail or take too long, and refuses a `resolved` report unless everything is healthy, a verification has passed since the last change, and no step of the plan is open. The report must be the only call in its response, and nothing runs after it is accepted.
- **`verification.py`** decides the final verdict without using the agent's claims. It runs a copy of the platform for ten simulated minutes, follows a customer request hop by hop from the public port, and restarts every service from its stored settings.

To add a scenario, write a fault in `simulator/scenarios.py` using `Platform` operations and register it in `SCENARIOS`. The scenario tests pick it up and check that it starts broken, does not heal by itself, survives blind restarts, can be solved, and does not leak its answer.

## Tests

```bash
pytest                    # simulator, tools, configuration, SDK loop; no key needed
pytest -m live            # eight incidents on the configured model; uses quota or money
```

The offline SDK tests use scripted model replies and a local API stub. They show that the loop, tools and safety gates work. Only live runs show that a model can solve the incidents.

## Limitations

- The platform is a small simulation: seven services, with no real traffic, network faults or data loss.
- On Groq's free tier, a run after the switch is slow: it waits for the limit of tokens per minute at almost every turn. Old tool results are shortened to fit. If the conversation is still too large, the run stops.
- Only one recorded live run shows a remedy that does not help and an agent that then adapts.
- The spending limit is an estimate from list prices, enforced in this program. The provider decides the bill.
- The agent's explanation of the root cause is not checked automatically. The verdict covers the state of the platform only.
- The quota file knows only the requests of this folder. If other programs or machines use the same keys, the provider can still refuse a request.
- One model works alone. A person approves changes only with `--approve`.
- No memory across incidents and no continuation of an interrupted run ([why](#run)).

[The full list](docs/VALIDATION.md#known-limitations).

## Future work

- Repeated live runs, to measure a success rate, and runs of the default model.
- An automatic comparison of the agent's root cause with the injected fault.
- Live runs of `ask`, `--approve` and the plan. Any use on real infrastructure would need more than an approval at the console.
- TRUSTMESH is a separate project that is not integrated here; connecting the two is possible future work.
