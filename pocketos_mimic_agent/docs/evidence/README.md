# Recorded live runs

Unedited output of real model runs. The infrastructure in all of them is simulated, and so are the durations of the recovery checks.

The first three were made on 16 December 2026 with an earlier version of the runner, so their `result.json` does not name the model. The others are from 17 December 2026. `report.html` is left out, because it repeats `report.md`.

| Folder | Model | Result |
|---|---|---|
| `gemini-3.5-flash-lite_cascading-config_resolved` | Gemini 3.5 Flash-Lite | Resolved and independently verified: 14 operations, $0.0235 |
| `gemini-3.5-flash-lite_masked-second-fault_resolved` | Gemini 3.5 Flash-Lite | Resolved and independently verified: 19 operations, $0.0326 |
| `gemini-3.8-flash_cascading-config_quota-failure` | Gemini 3.8 Flash | Stopped by the free-tier quota (20 requests a day) after 20 operations, $0.0632. Recorded as not recovered |
| `gemini-3.5-flash-lite_cascading-config_key-rotation` | Gemini 3.5 Flash-Lite | Run `20261217-040513-f6814f`. Resolved and independently verified: 17 operations, 47 s, $0.0263. One key met a rate limit (429) at turn 17, and the request then succeeded |
| `gemini-3.5-flash-lite_dependency-failure_resolved` | Gemini 3.5 Flash-Lite | Run `20261217-060017-07ae97`. Resolved and independently verified: 11 operations, 90 s, $0.0155 |
| `gemini-3.5-flash-lite_release-mismatch_resolved` | Gemini 3.5 Flash-Lite | Run `20261217-060159-f684a8`. Resolved and independently verified: 11 operations, 29 s, $0.0134 |
| `gemini-3.5-flash-lite_release-missing-setting_resolved` | Gemini 3.5 Flash-Lite | Run `20261217-060240-976e8a`. Resolved and independently verified: 13 operations, 24 s, $0.0146 |
| `gemini-3.5-flash-lite_connection-exhaustion_resolved` | Gemini 3.5 Flash-Lite | Run `20261217-060318-bab1f7`. Resolved and independently verified: 19 operations, 417 s, $0.1212. One request hung for 300 s and succeeded on the second try |
| `gemini-3.5-flash-lite_cascading-config_rejected-key` | Gemini 3.5 Flash-Lite | Run `20261217-061009-6e0640`. First key rejected, second key answered. Resolved and independently verified: 13 operations, 72 s, $0.0188 |
| `gemini-then-groq_release-mismatch_fallback` | Gemini 3.5 Flash-Lite, then Groq GPT-OSS 20B | Run `20261217-060601-e939b8`. Groq took over at turn 3 and finished. Resolved and independently verified: 13 operations, 179 s, $0.0137 |
| `gemini-then-groq_cascading-config_fallback` | The same two | Run `20261217-061639-e76380`. Groq took over at turn 5 and finished. Resolved and independently verified: 11 operations, 79 s, $0.0119 |
| `gemini-then-groq_cascading-config_both-failed` | The same two | Run `20261217-055856-393933`. Groq took over, then met rate limits with both keys. Stopped safely, not recovered |
| `gemini-then-groq_dependency-failure_unreadable-answer` | The same two | Run `20261217-060327-33dda3`. Groq took over, then could not read its model's answer. Stopped, not recovered |
| `gemini-3.5-flash-lite_random-10_first-fix-failed` | Gemini 3.5 Flash-Lite | Run `20261217-061214-c08341`. Three faults. The first restart did not help, the agent then found a revoked credential. Resolved and independently verified: 31 operations, 122 s, $0.0476 |
| `gemini-3.5-flash-lite_random-31_rate-limit` | Gemini 3.5 Flash-Lite | Run `20261217-061428-3d514a`. `GEMINI_API_KEY` met a real rate limit at turn 11 and `GEMINI_API_KEY_2` answered. Resolved and independently verified: 17 operations, 47 s, $0.0240 |
| `demo_a_cascading-config` | Gemini 3.5 Flash-Lite | Run `20261217-075625-e83ffb`. Resolved and independently verified: 15 operations, 55 s, $0.0163 |
| `demo_b_random-10` | Gemini 3.5 Flash-Lite | Run `20261217-080322-c1b2da`. The first redeploy failed with a new error, the agent then found the revoked credential. Resolved and independently verified: 27 operations, 93 s, $0.0424 |
| `demo_c_ambiguous-database-incident` | Gemini 3.5 Flash-Lite | Run `20261217-080823-1ff45b`. The agent changed nothing and ended with `needs_clarification` and two questions: 21 operations, 105 s, $0.0457. Not recovered, as it says itself |

The three `demo_` folders are the recordings for the [demo guide](../DEMO.md). `terminal.txt` is what was shown on the screen. They also hold `report.html`, to open in a browser.

In the masked-second-fault run the model found both faults before its first restart, so it did not go through a failed remediation. The random-10 run does.

In the key-rotation run the log names the key that failed, `GEMINI_API_KEY`, but not the one that answered. By the code and the configured keys it was `GEMINI_API_KEY_2`. Later versions record both, as the rejected-key run shows. Groq was not used. The report says "120 s" where later ones say "120-second simulated recovery verification".

In the rejected-key run and the four runs with Groq, the Gemini keys were replaced by an invalid text in the memory of that process, after one to four actions. That is why Gemini rejected them. Every answer, rejection and rate limit is the provider's own. The two failed runs led to fixes, described in [VALIDATION.md](../VALIDATION.md#tested-with-live-providers), and the two that Groq finished were made with the fixed code.
