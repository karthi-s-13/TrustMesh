# Security audit

State on 17 December 2026, before the second phase of that day. [What came later](#added-after-the-audits) was not part of it. An independent reviewer, who had not written the code, tried to break PocketOS with local stubs and made-up keys. No provider was called. Severity is as judged after reproduction.

**Result:** no open finding of critical, high or medium severity. The redirect exposure is closed for Gemini, Groq and xAI with the installed library versions.

## The redirect exposure

| | |
|---|---|
| Problem | The HTTP libraries below the SDK followed redirects. `httpx` removes only the `Authorization` header on the way to another host, and Gemini's key is in `x-goog-api-key` |
| Reproduced | Gemini's key reached the other host with every kind of redirect. After a 307 or 308 that host also got the whole conversation, for Groq and xAI too, and its answer was accepted as the model's |
| Severity | High. It needs a redirect from the provider or from the configured address, but the effect is a stolen key and foreign tool calls |
| Fix | `no_redirects.py`: every `httpx` and `httpx2` client in the process refuses every redirect, on the same host too. The error names neither the destination nor the body, because both can repeat the key |
| Proof | `test_redirects.py`: five redirect codes, three providers, sync and async. It searches debug logs, console output, tracebacks and run files for the key and the destination |

## Findings of the audit

| Finding | Severity | Resolution |
|---|---|---|
| The guard was skipped if another library had wrapped the same function. None of the installed ones in the request path does | Low | Fixed: the guard recognises only itself |
| A redirect to a malformed address was taken for an outage, so the conversation went on with Groq. Nothing reached the address | Low | Fixed: checked before the address is read. The run stops |
| `httpx2`, which the OpenAI client can use, was not guarded. No provider request used it | Low | Fixed |
| A delay of 400 digits was recorded as `Infinity`, which is not valid JSON. The wait itself was bounded | Low | Fixed: not taken over |
| Some unreadable answers end the run without the second try that the README promised. No tool runs | Low | Documentation corrected |
| A plain `http` address in `POCKETOS_BASE_URL` would let a proxy on the way read the key | Not a fault by default | Fixed: refused, except for this machine |
| Proxy variables are honoured. With https, a proxy sees only the host name, unless it has a certificate that this machine trusts | Information | Kept, for networks that need it. `pocketos check` names the active variables |
| Tool arguments were logged before keys were removed. The model never receives a key | Information | Fixed |
| The fallback ignores `POCKETOS_BASE_URL`: with a gateway for Gemini, Groq is still contacted directly | Information | Kept. `POCKETOS_FALLBACK_PROVIDER=none` turns the fallback off |

## Dependencies

`pip-audit` on 141 installed packages found four advisories, all in `orjson` 3.13.0: PYSEC-2026-4403 to 4406. They are memory errors and key collisions on hostile data. No fixed release exists. PocketOS does not call it: an instrumented run with both providers made 0 calls. It is installed for a telemetry library of the SDK that PocketOS turns off. **Accepted. Upgrade when a fixed version appears.**

`bandit` on `src/` found one point of low severity: the simulator's seeded random numbers. That is intended, as seeds make incidents repeatable.

## Checked and found sound

- Nine variables of other programs that could change a provider's address have no effect.
- Keys do not appear in run files, console, object representations or debug logs, even when a provider quotes one in an error.
- The agent has exactly the 14 simulator tools (now 15, with `update_plan`). Hostile tool arguments created no file and changed no health.
- A change is not repeated after an outage. Repeated call ids and answers that were cut off are refused.
- A silent provider is stopped by the time limit. Ctrl-C was not tried again, only covered by existing tests.
- Text from models and providers is escaped in both reports.
- No key-shaped text in `runs/` or `docs/evidence/`. `.env` and `runs/` are ignored by git.

## What this does not cover

- Real provider behaviour. Everything ran against local stubs.
- Interception of https by a certificate that this machine trusts.
- Future library versions. `test_redirects.py` has to pass again after every upgrade.
- An important habit: a script that imports `litellm` or `openhands` before `pocketos` runs without the protections in `__init__.py`. LiteLLM then loads `.env` by itself and downloads its price list. This probably happened in two of the reviewer's own scripts. They contacted only stubs with made-up keys, and no key was found in their output.

## Last audit before the live runs

17 December 2026, read-only, with local stubs and made-up keys. Nothing had to be fixed before live calls. Four low findings: a password in the base address was accepted and shown, an odd character set hid an error, and a corrupt compressed answer looked like a program error. These three are fixed. The fourth is open: an http address on this machine still goes through HTTP_PROXY, which can then read the key. The check command names an active proxy, and the normal https addresses are not affected.

Not covered: hostile tool arguments, paths in tool inputs, and HTML escaping in the report.

## Added after the audits

The second phase of 17 December 2026 added the parts below. The audits above did not cover them.

| Part | What matters for security | Tests |
|---|---|---|
| `runs/usage.sqlite3` | Holds the name of each key variable and the first 12 characters of the key's SHA-256 hash, never the key or the conversation. It is in `runs/`, which git ignores | `test_the_book_survives_a_restart_and_holds_no_key`, `test_usage_shows_limits_use_and_health_but_no_key` |
| Quota gateway | If the file cannot be used, nothing is sent | `test_without_a_usable_book_nothing_is_sent` |
| `pocketos ask` | Text of the user goes to the model. Without `--approve` there is no tool that changes anything | `test_j_without_approval_there_is_no_tool_that_changes_anything` |
| `--approve` | Only `y` allows a change. Control characters in the agent's text are shown, not executed, and keys are removed. Without a terminal, every change is refused | `test_only_y_approves`, `test_agent_text_cannot_redraw_the_question`, `test_the_operator_never_sees_a_key`, `test_a_console_that_nobody_can_answer_refuses` |
| `update_plan` | A note in memory. It does not touch the platform, and reports label it as the agent's text | `test_a_plan_changes_nothing_on_the_platform`, `test_plan_text_in_the_report_is_not_a_finding_of_the_simulator` |
