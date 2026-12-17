# Architecture

A language model gets an alert and 15 tools. It decides every step. The code around it supplies the platform, keeps the limits, and judges the result without using the model's claims.

## System

```mermaid
flowchart LR
    user[Operator] -->|pocketos run, pocketos ask| runner[runner.py<br/>one incident]
    subgraph local[Local process]
        runner --> sdk[OpenHands SDK<br/>conversation loop]
        sdk <--> router[router.py<br/>chooses key and provider]
        router --> gate[gateway.py<br/>is there room in the quota?]
        gate <--> book[(runs/usage.sqlite3<br/>shared by all processes)]
        router <--> llm[llm.py<br/>budget check before each request]
        sdk --> tools[tools.py<br/>15 tools]
        tools --> session[session.py<br/>audit, undo, report gate]
        session --> ops[Operations] --> sim[(Simulated platform)]
        runner --> verify[verification.py<br/>works on a copy]
        sim -. copy of final state .-> verify
        session -->|audit trail| reports[reporting.py<br/>report.html, report.md, result.json]
        runner -->|timeline| reports
        verify -->|verdict| reports
    end
    llm <-->|the only outside connection| provider[Gemini, then Groq]
```

| File | Responsibility |
|---|---|
| `cli.py` | The commands, and the question to the operator with `--approve` |
| `config.py` | Providers, models, keys and limits from the environment |
| `router.py` | Chooses key and provider for each request, switches to the fallback, refuses unsafe answers |
| `no_redirects.py` | Makes every HTTP client in the process refuse redirects |
| `key_manager.py` | Which key of a provider is usable now, and which keys share a quota |
| `gateway.py` | One provider's side of the quota: token estimates, room for the next request, what an answer or error says about limits |
| `quota.py` | The quota book, a SQLite file: checks and enters each request in one transaction |
| `usage.py` | What `pocketos usage` shows |
| `context.py` | Shortens old tool results in the copy that is sent |
| `providers.py` | Price corrections, built-in limits, what each provider's errors mean, history in the form Groq needs |
| `llm.py` | SDK model connection that refuses a request when it might not fit in the budget |
| `responder.py` | System prompts (principles only) and agent set-up, for incidents and for requests |
| `tools.py` | One SDK tool for each simulator operation, the plan tool and the report tool |
| `plan.py` | Rules for the agent's plan |
| `session.py` | The only path to the simulator: audit trail, approval, tool time limit, undo, plan, report gate |
| `runner.py` | Conversation lifecycle, time limit, cancellation, result |
| `verification.py` | Final verdict |
| `reporting.py` | Reports |
| `simulator/` | The platform and its incidents |

## How a run proceeds

```mermaid
flowchart TD
    alert[Alert: symptoms only] --> budget{Highest cost of next<br/>request fits in budget?}
    budget -- no --> stop[Stop: spending limit]
    budget -- yes --> model[Model decides]
    model -- tool call --> run[Run operation on the simulator]
    run -- finished --> record[Record it and its measured health effect]
    run -- failed or too slow --> undo[Undo it completely] --> record
    record --> budget
    model -- text only --> remind{Reminded twice?}
    remind -- no, remind --> budget
    remind -- yes, give up --> check
    model -- report --> gate{Report gate}
    gate -- refused, with the reason --> budget
    gate -- accepted --> check[Independent verification on a copy]
    stop --> check
    limit[Time limit, turn limit, repetition,<br/>provider error, Ctrl-C] --> check
    check --> reports[Reports]
```

The agent checks its own work with `verify_recovery`, which watches the platform for 120 to 600 simulated seconds, as the agent chooses. It passes if every service is healthy at the end and has been for at least 45 simulated seconds.

The report gate accepts `resolved` only if every service is healthy now, `verify_recovery` has passed, nothing was changed since, and no step of the agent's plan is open. `partially_resolved` needs a measured improvement. The report must be the only call in its response.

A run counts as a success only if the agent reports `resolved` **and** the independent verification passes:

1. **Stable.** A copy of the platform runs for ten simulated minutes, and every service is healthy throughout the last two. The report calls this a simulated 10-minute soak.
2. **Transaction.** A customer request is followed hop by hop through raw process state. A queued job must be consumed.
3. **Durable.** In a second copy, every service is restarted from its stored settings and is healthy ten simulated minutes later.

### The agent's plan

`update_plan` is a note of the agent to itself. The platform does not see it, and it takes no simulated time. Each call replaces the whole plan. A plan has 1 to 20 steps. Each is `pending`, `in_progress`, `done`, `failed` or `dropped`, and can depend on others. Only one step is in progress. A closed step needs a result, and a step cannot disappear: it has to be dropped with a reason. A plan that breaks a rule is refused with the reasons, and the old one stays.

The plan is kept in the session for this run only, and is written to the audit trail and the result. The prompt says that a simple incident needs none. `resolved` is refused while steps are pending or in progress. A report that does not claim recovery is accepted with open steps.

### Approval and requests

With `--approve`, every change waits for the operator: a setting, a restart, a redeployment or a rollback. Only `y` allows it. A refusal goes to the agent with the operator's reason, and nothing is changed. Waiting is not counted as tool time, but it is counted in the time limit of the run. Without a terminal, every change is refused.

`pocketos ask` uses the same loop, limits and audit trail with another prompt. It has no report tool, no reminders and no independent verification. Without `--approve`, the four tools that change something are not given to the agent: ten tools are left. The result is in `answer.json`.

### No memory and no resume

An incident starts with an empty conversation. Nothing is carried over from earlier ones, because that would leak answers into the evaluation. An interrupted run cannot be resumed: the platform is in memory and is gone with the process. Only the quota book outlives a run. The agent does not see it.

### From alert to report

This is the [recorded run](evidence/gemini-3.5-flash-lite_cascading-config_key-rotation/report.md) `20261217-040513-f6814f` of `cascading-config` with Gemini 3.5 Flash-Lite. It took 47 seconds of real time. The order of steps was the model's choice, and another run can differ. It was made before the quota gateway: today a rate limit is waited for, and the next key is not tried.

| Step | Turn | What happened |
|---|---|---|
| Alert | 0 | Customers report that the app will not load, and invoices are late. No service is named |
| Scope | 1-2 | Lists the services and checks their health: API down, gateway unhealthy, both workers degraded |
| Investigation | 3-12 | Reads settings, logs and deployments. The API's log shows a refused connection to port 5433, and the setting history shows who changed the port from 5432 |
| Remedy | 13-14 | Restores the address, which changes nothing yet, and redeploys the API. All four services become healthy |
| The agent's check | 15-16 | Health check, then a 120-second simulated recovery verification. |
| Report | 17 | The first request met a rate limit on `GEMINI_API_KEY` and was repeated with success. The report is accepted |
| Independent check | after the run | Stable, transaction and durable all pass |

## Simulator

```mermaid
flowchart LR
    customer((Customers :443)) --> gw[edge-gateway]
    gw --> api[api-service]
    api --> auth[auth-service]
    api --> db[(postgres-primary)]
    api -. optional .-> q[[job-queue]]
    auth --> db
    bw[billing-worker] --> q
    bw --> db
    bw -. optional .-> api
    nw[notification-worker] --> q
    nw --> db
    nw -. optional .-> api
```

- Health is computed from state: loaded settings, processes, connections, credentials and capacity. Nothing in the engine knows which scenario is running.
- A stored setting does nothing until a process loads it at its next start.
- Time passes in 15-second steps. Crashed services are restarted, and suspended after five failed starts. Queues fill and drain. Database connections are limited and shared.
- Scenarios break a healthy platform with the same operations people use: a setting change, a deployment, a credential rotation.

## Model routing

Every model request takes the same path: shorten the copy if the provider's token limit is small, wait for room in the quota and enter the request, check the budget, send, correct the entry.

The router is the one model connection that the SDK's agent has: a subclass of the SDK's `LLM`. It sends each request through an ordinary SDK connection with the chosen key, so request format, tools and usage counting stay the SDK's. LiteLLM is only the HTTP client inside the SDK. Its router and proxy are not used. The SDK's own fallback is not used either: it reads profiles from disk and cannot be cancelled.

**No tool runs twice.** Tools run only after an answer was accepted. A request that fails has not run anything, so sending it again is safe. An answer with tool calls is refused if it was cut off at the token limit or if a call repeats an earlier id.

**What Groq gets after a switch.** The same calls and results in the same order, with three changes: Gemini's signatures are removed from the call ids, Gemini's private reasoning is left out, and calls made together are told one after the other, because Groq's gpt-oss models make one call at a time. Before the switch, every call must have valid arguments, a unique id and exactly one result. Otherwise the run stops.

**Why there is no way back.** Gemini signs its tool calls and expects the signatures back. Calls made by Groq have none, and Gemini's documentation does not say what happens then.

**Bounded attempts.** One model request gets at most 8 attempts over all keys and both providers. Neither a new key nor the switch resets the count. Only the router repeats a request. The SDK's own retries are off, also with a single key, so that each attempt is checked against the budget and the quota and is counted.

| Failure | Gemini, with Groq behind it | Last provider |
|---|---|---|
| Rejected key | Next key | Next key |
| Rate limit | One pause, as long as the provider asks, if that is 64 s or less. Then Groq | A pause each time, if it is 64 s or less |
| Daily quota | Groq | Stop |
| Outage, or no answer in 120 s | Two tries, 8 s apart. Then Groq | Four tries, 8, 16 and 32 s apart |
| Unreadable answer | One more try after 8 s, then stop | The same |

Up to 10 % is added to each wait, so that several programs do not come back at the same moment. Gemini gets one pause for each model request, whatever the reasons. The time limit and Ctrl-C end a wait at once.

**A rate limit is not avoided with another key.** Keys of one project or organization have one quota, so a sibling would be refused too, and the attempt would count. All keys with the same quota rest together. Only if the user has declared separate quotas is the next key with another quota tried.

**Blocked answers.** After an answer that a content filter blocked, the SDK asks the model again, which costs a turn. Three in a row end the run.

**A small token limit.** Groq's free plan allows 8,000 tokens a minute, and a long investigation is larger. The router then shortens tool results in the copy that it sends: to the first 250 characters and a note that the rest was cut. It shortens only as many as needed, the oldest first. Changes, plans, verifications and refusals are shortened after the others, the newest three results after those, and the last message never. The conversation, the audit trail and the reports keep everything. The rule holds for every provider with a known token limit, but Gemini's 250,000 are not reached in an incident of normal length.

**No redirect is followed**, not even to the same host. The HTTP library, httpx, drops only the `Authorization` header on the way to another host. Gemini's key is in `x-goog-api-key` and would go along, with the conversation. A redirect ends the request with an error that does not repeat the destination, because the destination can contain what was sent. No other key or provider is tried.

**What an error means** is read from the provider's own HTTP response. LiteLLM's error classes are not reliable for this: it looks for "403" or "rate_limit" in the text first, and reports a program error as a lost connection.

**One budget.** All connections count into the same ledger. The check before each request uses the price of the model that gets it.

### Routing events

They are in `events.jsonl` (type `routing`), in `routing` in `result.json` or `answer.json`, and in the report section "Failed requests, recoveries and provider switches". Each has the time, turn, event, provider and model. Keys appear only by variable name. The provider's own text is not copied, because it can quote the key or the request.

| Event | Field | Meaning |
|---|---|---|
| `request failed` | `key`, `attempt`, `reason` | Key variable, number of the attempt for this model request, and the router's reading of the error |
| | `http_status`, `limit`, `quota_id` | What the provider said. Null if it did not |
| | `requested_delay_seconds` | The wait that the provider asked for. Null if it did not say |
| | `key_rest_seconds`, `key_retired` | How long the key rests, or that it is not used again in this incident. After a rate limit or a used-up quota this holds for every key with the same quota |
| | `retry_delay_seconds` | The router's own pause before the next try. Null: this provider gets no further try |
| `request recovered` | `failed_keys`, `successful_key`, `attempt` | Which keys failed for this model request and which one answered |
| | `outcome`, `reason` | Same key, another key or the fallback provider, and why the earlier tries failed. Also says if the answer was then refused |
| `provider switched` | `previous`, `reason` | The model before the switch, and why each key failed |
| `request waits` | `reason`, `wait_seconds` | The limit that has no room now, and the wait. Only for waits of more than 2 seconds, and once for each limit |
| `no capacity` | `reason` | The limit that has no room in time. Nothing was sent |
| `context shortened` | `reason` | How many older tool results were shortened in this request |

The rest, retired and pause fields are missing when the error ends the run at once. Errors inside this program are not routing events. The recorded key-rotation run is older than `request recovered`, so it names the key that failed but not the one that answered.

The [routing matrix](matrices/ROUTING.md) lists every tested case.

## Quotas

A provider limits requests and tokens per project (Gemini) or per organization (Groq), not per key. `quota.py` keeps one book for all processes that run from this folder: `runs/usage.sqlite3`. `POCKETOS_RUNS_DIR` does not move it.

**Entered before it is sent.** Every request goes through the book: first tries, retries and `check --connect`. Checking the limits and entering the request is one transaction, so two processes cannot both take the last place. When the answer is there, the entry gets the provider's own token count. A request that failed stays in the count. One that the budget check stopped is removed, because it was not sent.

**Fails closed.** If the book cannot be opened or written, nothing is sent and the error says so.

| Rule | Value |
|---|---|
| Requests and tokens a minute (RPM, TPM) | Rolling window of 61 s. The extra second allows for the way to the provider |
| Requests and tokens a day (RPD, TPD) | Gemini: until midnight in California. Groq: a rolling day is assumed |
| Requests a second (RPS) | 1, our rule, against bursts |
| Margin | 90 % of each limit except RPS. `POCKETOS_QUOTA_SHARE` |
| At the same time | One request for each quota, two for each provider |
| Waiting | At most 120 s for one model request, over all its waits. `POCKETOS_QUEUE_TIMEOUT_SECONDS`. A wait that would be longer is not begun |
| Tokens of a request | Estimated from its length, then corrected with the provider's count. Groq counts answers too, so 600 tokens are added |

**Which limit applies.** The first that is known: one that the provider stated in the last 24 hours, in a 429 or in Groq's headers; then `POCKETOS_LIMITS`; then the built-in number. `pocketos usage` names the source of each.

| Model | Built in | Source |
|---|---|---|
| `gemini/gemini-3.5-flash-lite` | 15 RPM, 250,000 TPM | rpm: observed 17 December 2026, free tier; tpm: our rule |
| `gemini/gemini-3.8-flash` | 5 RPM, 250,000 TPM, 20 RPD | rpd: observed 16 December 2026, free tier; rpm, tpm: our rule |
| `groq/openai/gpt-oss-20b`, `groq/openai/gpt-oss-120b` | 10 RPM, 100 RPD, 8,000 TPM, 200,000 TPD | console.groq.com/docs/rate-limits, 17 December 2026 |
| Any other | 10 RPM | our rule for a model without known limits |

"Observed" is from recorded runs. "Our rule" is a number without a source at the provider. Google does not publish the limits of these two models; it shows those of a project in AI Studio. With a paid plan, set `POCKETOS_LIMITS`, or the free-tier numbers apply.

**One quota for all keys.** A key does not show which project it belongs to, so all keys of a provider share one quota unless `GEMINI_KEY_SCOPES` or `GROQ_KEY_SCOPES` says otherwise. With `one,one,two` the first two keys share a quota and the third has its own. Whether the projects are really independent is the user's responsibility. Creating projects to get around a limit breaks Google's terms.

**What is stored.** Time, run, model, quota, name of the key variable and a short hash of the key, tokens, wait, status and outcome. Not the key, and nothing of the conversation. Entries are deleted after 30 days.

## Limits

| Limit | Default | Setting | What happens |
|---|---|---|---|
| Spending | $5 per incident | `POCKETOS_MAX_BUDGET_USD` | The next request is not sent if its highest possible cost does not fit |
| Time | 1800 s | `POCKETOS_TIMEOUT_SECONDS` | The model request in flight is cancelled and a running tool is stopped and undone |
| Turns | 80 | `POCKETOS_MAX_ITERATIONS` | No further turn. Reminders do not reset the count |
| Provider quota | 90 % of each limit | `POCKETOS_LIMITS`, `POCKETOS_QUOTA_SHARE` | The request waits. See [Quotas](#quotas) |
| Wait for the quota | 120 s for one model request | `POCKETOS_QUEUE_TIMEOUT_SECONDS` | Groq is asked, or the run stops |
| Blocked answers | 3 in a row | none | The run stops |
| One tool call | 30 s | `POCKETOS_TOOL_TIMEOUT_SECONDS` | The operation is undone and the agent is told |
| Repetition | SDK default | none | The run ends when the agent repeats the same action with the same result |

The [limits matrix](matrices/LIMITS.md) lists the tests. Every stop still ends with the independent verification and full reports that name the reason. The runner returns only after the last operation has ended.

**How cost is counted.** Reported tokens times LiteLLM's list price, corrected in `providers.py` where the installed list is wrong: it has outdated Groq prices, and Gemini 3.8 Flash doubles on 1 January 2027. The highest possible cost of a request is its size in characters divided by two (other scripts and emoji: one token per byte), plus the longest allowed answer, at the model's most expensive price tier. With the default models the first request needs about $0.13 (Gemini), $0.05 (Groq) or $0.42 (xAI), so a smaller budget cannot start. A request that fails is counted at its highest cost, because the provider may bill it. The exception is a clear refusal: status 400, 401, 402, 403, 404, 413, 429 or 503. Groq's 400 for an unreadable tool call does count, because the model has worked by then. A wait before a retry costs nothing, because the next attempt is counted only when it is sent. Models without a known price are refused.

**What this cannot guarantee.** It is a limit in this program, based on estimates. A provider could bill at other prices, bill a request that it refused, or not include reasoning in the longest allowed answer. Set a limit in the provider's console as well.

## Safety boundaries

- There is no shell, file, browser or network tool, and the SDK's default tools are off. The agent refuses to start if OpenHands plugins are installed, because they can add tools.
- `pocketos ask` gives the agent no tool that changes anything, unless `--approve` is set. Then a person decides on each change. The question shows the agent's text with control characters made visible.
- Credentials in the simulator are fictional metadata. Secret values do not exist.
- Each provider key is sent only to its own provider. Keys are read from the environment or an env file, held as secret values, and removed from all recorded text.
- HTTP redirects are refused for every provider, so a key and the conversation cannot be forwarded to another address.
- Variables of other LiteLLM programs that could redirect a key or turn off certificate checks are ignored. Only `POCKETOS_BASE_URL` changes the address, and it must use https unless it points to this machine. The usual proxy variables do apply, and `pocketos check` names the ones that are set. A key with the typical start of another provider's keys is refused.
- Telemetry, price-list downloads and automatic `.env` loading by libraries are turned off in `__init__.py`.
- Agent text in reports is escaped and labelled. Verdict, health and effects come from the simulator.
