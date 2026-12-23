# Demo guide

Three demonstrations, about ten minutes. The infrastructure and every recovery are simulated. The models, their answers and their decisions are real. Always say both.

| | Shows | Command | Time |
|---|---|---|---|
| A | Resolves an incident alone | `pocketos run cascading-config --light` | about 1 minute |
| B | Adapts when the first repair is not enough | `pocketos run random --seed 10 --light` | 1 to 3 minutes |
| C | Meets an incident that the evidence does not settle | `pocketos run ambiguous-database-incident --light` | 1 to 3 minutes |

Keep `--light` in every command: the default model has no finished live run, and its free tier allows about 20 requests a day.

The start state of each demonstration is the same every time. The path is not: the model decides it, so the order of steps, the number of requests and the end can differ between runs. Results of the recorded runs are in [VALIDATION.md](VALIDATION.md#the-three-demonstrations).

## What the terminal shows

Every line comes from a tool call, a tool result or the independent check. Nothing is printed that did not happen.

| Line | Comes from |
|---|---|
| `INCIDENT DETECTED` | The alert, and the health of the services at the start. The agent gets only the alert |
| `INVESTIGATING`, `VERIFYING` | A call of a reading tool. "Why" is the agent's own summary of the call |
| `RESULT RECEIVED` | The telling part of what the simulator returned. The whole is in `events.jsonl` |
| `PLAN UPDATED` | The agent's own plan, if it keeps one |
| `EVIDENCE COLLECTED` | How many results the agent had before it made a change or a report |
| `ROOT CAUSE PROPOSED`, `REMEDIATION SELECTED` | The change, and the reason that the agent has to give for it |
| `TOOL EXECUTED`, `CHANGE NOT MADE` | What the change did, or why it was refused |
| `NOT RECOVERED YET` | A service is still not healthy after a change |
| `INDEPENDENT VERIFICATION` | A check by the program on a copy of the platform, not by the agent |
| `RESOLVED`, `NEEDS CLARIFICATION`, `UNRESOLVED` | `RESOLVED` only if the agent claims it and the independent check passes |
| `REQUEST FAILED`, `REQUEST WAITS`, `PROVIDER SWITCHED` | The connection to the models: failures, quotas, and the change to Groq |

## Before the demo

The day before, with the environment activated:

```bash
pytest                                      # offline, no key needed
pocketos check --connect --light            # one small request
pocketos usage --light                      # what is left of each quota
pocketos run cascading-config --light       # rehearse all three
pocketos run random --seed 10 --light
pocketos run ambiguous-database-incident --light
pocketos summary
```

An incident takes 10 to 30 model requests, and all keys of a provider share one quota: 13 requests a minute with the built-in limits. `REQUEST WAITS` in a demo is normal. Leave a minute between two runs. Keep the `report.html` of each good rehearsal open in a browser tab, as a fallback.

## Script

| Demo | Do | Say |
|---|---|---|
| A | `pocketos show cascading-config` | Seven simulated services. One fault has spread to four of them. The agent will see only the alert, not this list |
| A | `pocketos run cascading-config --light` | Nobody types from here on. It reads before it changes anything. The loudest services are victims. It has to find the one that is wrong in itself |
| A | Point at `INDEPENDENT VERIFICATION`, then open `report.html` | We do not rely on the agent's word. A copy of the platform goes through a simulated ten-minute soak, a customer request and a restart of every service |
| B | `pocketos run random --seed 10 --light` | Three faults at once, combined by a random generator, not written for the demo. Watch for `NOT RECOVERED YET`: the repair was right but not enough, and a new error appears. The agent reads it and goes on |
| C | `pocketos run ambiguous-database-incident --light` | Somebody began to move the database and left. Two databases run, both healthy, and both have accepted data. Health turns green whichever the API uses. So health cannot tell which one is right |
| C | Point at the last lines | We do not force an outcome. It may ask, or it may be wrong, and the record shows which. A change needs the consent of the database's owner, so a wrong guess does no harm |

Demo C, the part on consent: without `--approve` every change in this incident is refused. With `--approve`, you are the owner and answer `y` or `n` to each change.

### Provider failure

Do not stage this live. It needs a real failure. Show a recorded run: [Groq finishes an incident](evidence/README.md) after Gemini really rejected its keys. The keys were made invalid on purpose; the answers of both providers were real. If Gemini fails during a demo, you will see `PROVIDER SWITCHED` and the run goes on.

## If something fails

| What happens | What to do |
|---|---|
| `request waits` | Nothing. The quota has no room for a moment. The line names the limit and the seconds |
| `request failed`, and the run goes on | Nothing. The router tries again after a pause, or goes to Groq. Only after a rejected key does it try the next one |
| `provider switched` | Let it run. Groq has finished an incident this way twice. Expect waits of up to a minute at almost every turn. `context shortened` means that Groq gets older tool results in a shorter form |
| The run stops with an error, for example because every quota is used up | Show its report, which gives the reason and the verdict. Then show the rehearsal. Do not start again: the quota is the same for all keys |
| No report after about four minutes | Press Ctrl-C once. The reports are still written, with the reason "cancelled". Then show the rehearsal |
| The agent does not resolve the incident | Show the report. An honest "NOT recovered" is part of the point |
| No network | `pocketos show`, `tools` and `summary` still work. Show the rehearsal's `report.html` or the recorded report |

Always say when you are showing a recording.

## Questions judges may ask

| Question | Answer | Evidence |
|---|---|---|
| Is this scripted? | No decision is. The prompt holds principles, with no service names, causes or steps. The scenario name never reaches the model | `test_the_agent_is_not_told_the_answer`, `test_prompt_does_not_name_the_scenario_or_run` |
| How do you know it is fixed? | The agent's claim is not enough. An independent check must pass on a copy of the final state | `verification.py`, `test_session_and_verification.py` |
| Can it claim success falsely? | It can try. `resolved` is refused until everything is healthy and verified after the last change | `test_false_claim_is_refused_and_the_agent_keeps_working` |
| What if the first fix fails? | It sees the real result and continues. Demo B shows it | [SCENARIOS.md](SCENARIOS.md), [recorded runs](evidence/README.md) |
| Does it work on real infrastructure? | Not shown. All infrastructure here is simulated | [Limitations](../README.md#limitations) |
| Could it harm real systems? | It has no tool that reaches outside the simulator | `test_the_agent_has_only_simulator_tools` |
| What if a key or provider fails? | A rejected key: the next key. A rate limit or a used-up quota: it waits or goes to Groq, because all keys of a provider share one quota. Recorded live: a rejected Gemini key, Groq taking over and finishing the incident, and a safe stop when both failed. In those older runs a rate limit still led to the next key. The Gemini keys were made invalid on purpose; the providers' answers were real | [Recorded runs](evidence/README.md), `test_router.py`, `test_gateway.py` |
| Do five keys give five times the quota? | No. Google counts per project and Groq per organization. The program treats all keys of a provider as one quota | [Quotas](ARCHITECTURE.md#quotas), `test_keys_with_one_quota_share_its_limit` |
| Can a person stay in control? | Yes, with `--approve`: each change waits for `y` | `test_plan_and_approval.py` |
| Does it learn from earlier incidents? | No, on purpose. That would leak answers into the evaluation | [No memory](ARCHITECTURE.md#no-memory-and-no-resume) |
| Could a redirect send a key elsewhere? | No HTTP redirect is followed. The run stops instead | `test_redirects.py` |
| What if it runs away? | Spending, time, turn, tool, quota and repetition limits. Each leaves a complete report | `test_limits_and_failures.py` |
| Is $5 a hard cap? | Our program enforces it before each request, from list prices. The provider sends the bill, so a limit belongs there too | [Limits](ARCHITECTURE.md#limits) |
| Why a simulator? | Faults can be repeated and judged exactly, and mistakes cost nothing. Health is computed from state, not scripted | `simulator/engine.py` |
| Did you tune it to these six? | `random` combines eight faults in ways that nobody wrote down. Seeds 10 and 31 were run live and resolved, without any change to the agent | `test_random_incidents_are_broken_and_solvable`, [recorded runs](evidence/README.md) |
| Can I change the model? | Yes, with one setting: Gemini, Groq or xAI (Grok). Only Gemini 3.5 Flash-Lite has resolved an incident live | `.env.example` |
| What can it not do? | See the known limitations | [VALIDATION.md](VALIDATION.md#known-limitations) |

## Live validation checklist

These steps fill the gaps in [VALIDATION.md](VALIDATION.md#not-tested). Each incident can cost up to the spending limit. Without `--light` they use the default models.

1. `pocketos check --connect --all` with all Gemini and Groq keys in `.env`.
2. `pocketos run cascading-config`. Read `report.html` and `events.jsonl`. After a failed request, look for "request recovered", which names the key that answered, or "provider switched". Then run `pocketos usage` and compare its requests with the run.
3. Repeat with Groq alone: `POCKETOS_PROVIDER=groq`. This shows whether the fallback model can do the work, and whether the quota is enough. For xAI, set `POCKETOS_PROVIDER=xai` and `XAI_API_KEY`, and remove `POCKETOS_MODEL` if it is set. Repeat steps 1 and 2 with Grok. A Groq key does not work for Grok.
4. `pocketos summary`. Compare operations, time and cost. Compare root causes and changes in the two reports.
5. `pocketos run all` with the chosen model.
6. Find a run where a remedy failed first: "did not help" in its remediation history, followed by a different change. `dependency-failure` and `connection-exhaustion` are the likeliest.
7. Find a run with "report refused" among its recovery checks, or one that ended as not recovered, to show that false claims are stopped.
8. Copy the chosen run folders from `runs/` to `docs/evidence/`. Git ignores `runs/`.

To see the switch to Groq with real providers, run `pytest -m live -s tests/live/test_switch_to_groq.py`. After four actions it makes the Gemini keys invalid in its own process, so Gemini really rejects them and Groq has to finish the incident. `.env` stays as it is. The test uses the light models and at most $0.50, and prints the run folder.

`pytest -m live` runs that test, all six scenarios and two random ones, and fails if any is not resolved. The scenarios have no `--light`. To use the small model for them, set `GEMINI_MODEL=gemini-3.5-flash-lite` for that command. The runs that are still needed, with estimated cost, are in the [scenario matrix](matrices/SCENARIOS.md#live-runs-still-needed).
