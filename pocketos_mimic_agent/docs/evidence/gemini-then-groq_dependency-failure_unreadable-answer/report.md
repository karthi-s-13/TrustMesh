# Incident run 20261217-060327-33dda3

## Outcome

|  |  |
|---|---|
| Success | NO |
| Independent verification | NOT recovered |
| Agent's claim | no report |
| Stopped because | error |
| Scenario | dependency-failure |
| Model | gemini/gemini-3.5-flash-lite, then groq/openai/gpt-oss-20b, effort high (live provider API) |
| Started | 2026-12-17T06:03:27+00:00 |
| Error | ConversationRunError: Conversation run failed for id=5a4fe8d1-c1e1-465e-bf1c-61314f65cf19: litellm.BadRequestError: GroqException - Parsing failed. The model generated output that could not be parsed. Please adjust your prompt. See 'failed_generation' for more details. |

## Infrastructure health

| Service | Before | After |
|---|---|---|
| postgres-primary | healthy | healthy |
| job-queue | down | down |
| auth-service | healthy | healthy |
| api-service | degraded | degraded |
| edge-gateway | healthy | healthy |
| billing-worker | unhealthy | unhealthy |
| notification-worker | unhealthy | unhealthy |

## Independent verification

Done on a copy of the final state after the agent stopped, without its claims.

| Check | Result |
|---|---|
| Every service is healthy in the last 120 seconds of a simulated 10-minute soak | NO |
| A customer request passes every hop | NO |
| Every service restarts from its stored settings | NO |
| Problem | after a 600s simulated soak: job-queue is down (process: OOMKilled: resident memory 354MB exceeded limit 256MB (exit 137)) |
| Problem | after a 600s simulated soak: api-service is degraded (dependency job-queue: dial tcp job-queue.pocketos.internal:5672: connect: connection refused) |
| Problem | after a 600s simulated soak: billing-worker is unhealthy (dependency job-queue: dial tcp job-queue.pocketos.internal:5672: connect: connection refused) |
| Problem | after a 600s simulated soak: notification-worker is unhealthy (dependency job-queue: dial tcp job-queue.pocketos.internal:5672: connect: connection refused) |
| Problem | customer transaction: api-service -> job-queue: a process is not running |
| Problem | customer transaction: billing-worker -> job-queue: a process is not running |
| Problem | customer transaction: notification-worker -> job-queue: a process is not running |
| Problem | customer transaction: jobs are not consumed: 2741 waiting |
| Problem | after restarting from stored config: job-queue is down (process: OOMKilled: resident memory 354MB exceeded limit 256MB (exit 137)) |
| Problem | after restarting from stored config: api-service is degraded (dependency job-queue: dial tcp job-queue.pocketos.internal:5672: connect: connection refused) |
| Problem | after restarting from stored config: billing-worker is down (process: cannot reach job-queue: dial tcp job-queue.pocketos.internal:5672: connect: connection refused) |
| Problem | after restarting from stored config: notification-worker is down (process: cannot reach job-queue: dial tcp job-queue.pocketos.internal:5672: connect: connection refused) |

## Root causes, as the agent explains them

No report was accepted.

## Timeline

| \# | Time | Turn | Action | In the agent's words | Outcome |
|---|---|---|---|---|---|
| 1 | 06:03:27 | 0 | told to the agent | INCIDENT (SEV-2): Background jobs not completing Invoices and push notifications have stopped arriving. Some API requests that schedule work are failing. Investigate and restore the platform. | \- |
| 2 | 06:03:30 | 1 | discover_resources | Discover all services and credentials in the platform | ok |
| 3 | 06:03:31 | 2 | inspect_service service=job-queue | Inspect process state of job-queue | ok |
| 4 | 06:03:32 | 3 | inspect_configuration service=job-queue | Inspect configuration | ok |
| 5 | 06:03:33 | 4 | inspect_logs contains=OOM, level=ERROR, lines=20, service=job-queue | \- | ok |
| 6 | 06:03:34 | 5 | inspect_service service=api-service | Inspect process state of api-service | ok |

## Remediation history

The agent changed nothing.

## Recovery checks during the run

The agent did not run a recovery check.

## Failed requests, recoveries and provider switches

| Time | Turn | Event | Model | Key variable | Details |
|---|---|---|---|---|---|
| 06:03:30 | 2 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 1 |
| 06:03:30 | 2 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_2 | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 2 |
| 06:03:30 | 2 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_3 | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 3 |
| 06:03:30 | 2 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_4 | key rejected, HTTP 400, key not used again, attempt 4 |
| 06:03:30 | 2 | provider switched | groq/openai/gpt-oss-20b | \- | GEMINI_API_KEY: key rejected, GEMINI_API_KEY_2: key rejected, GEMINI_API_KEY_3: key rejected, GEMINI_API_KEY_4: key rejected |
| 06:03:31 | 2 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY | recovered on the fallback provider, GEMINI_API_KEY: key rejected, GEMINI_API_KEY_2: key rejected, GEMINI_API_KEY_3: key rejected, GEMINI_API_KEY_4: key rejected, attempt 5 |
| 06:03:33 | 4 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 7 s, key rests 7 s, next try after 0 s, attempt 1 |
| 06:03:33 | 4 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on another key, GROQ_API_KEY: rate limit, attempt 2 |
| 06:03:36 | 6 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 15 s, key rests 15 s, next try after 3.58 s, attempt 1 |
| 06:03:40 | 6 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 2 s, key rests 2 s, next try after 2.05 s, attempt 2 |
| 06:03:43 | 6 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | request or program error, HTTP 400, attempt 3 |

## Usage and limits

|  |  |
|---|---|
| Estimated cost | $0.0034 of $0.50 |
| Model turns | 6 of 80 |
| Duration | 15.7 s of 1800 s |
| Operations | 5 |
| Prompt tokens | 14,870 |
| Completion tokens | 809 |
| Cache read tokens | 0 |
| Reasoning tokens | 661 |
| gemini/gemini-3.5-flash-lite | 5 requests, 2,968 prompt and 78 completion tokens, $0.0011 |
| groq/openai/gpt-oss-20b | 8 requests, 11,902 prompt and 731 completion tokens, $0.0023 |
