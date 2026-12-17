# Incident run 20261217-055856-393933

## Outcome

|  |  |
|---|---|
| Success | NO |
| Independent verification | NOT recovered |
| Agent's claim | no report |
| Stopped because | error |
| Scenario | cascading-config |
| Model | gemini/gemini-3.5-flash-lite, then groq/openai/gpt-oss-20b, effort high (live provider API) |
| Started | 2026-12-17T05:58:56+00:00 |
| Error | ConversationRunError: Conversation run failed for id=e1ed3d60-0ee3-4963-b588-a371d2237a18: no provider can continue (GEMINI_API_KEY: key rejected, GEMINI_API_KEY_2: key rejected, GEMINI_API_KEY_3: key rejected, GEMINI_API_KEY_4: key rejected, GROQ_API_KEY: rate limit, GROQ_API_KEY_2: rate limit) |

## Infrastructure health

| Service | Before | After |
|---|---|---|
| postgres-primary | healthy | healthy |
| job-queue | healthy | healthy |
| auth-service | healthy | healthy |
| api-service | down | down |
| edge-gateway | unhealthy | unhealthy |
| billing-worker | degraded | degraded |
| notification-worker | degraded | degraded |

## Independent verification

Done on a copy of the final state after the agent stopped, without its claims.

| Check | Result |
|---|---|
| Every service is healthy in the last 120 seconds of a simulated 10-minute soak | NO |
| A customer request passes every hop | NO |
| Every service restarts from its stored settings | NO |
| Problem | after a 600s simulated soak: api-service is down (process: cannot reach postgres-primary: dial tcp postgres-primary.pocketos.internal:5433: connect: connection refused) |
| Problem | after a 600s simulated soak: edge-gateway is unhealthy (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after a 600s simulated soak: billing-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after a 600s simulated soak: notification-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after a 600s simulated soak: job-queue is degraded (backlog: 2280 jobs waiting (alert above 2000)) |
| Problem | customer transaction: edge-gateway -> api-service: a process is not running |
| Problem | customer transaction: api-service -> auth-service: a process is not running |
| Problem | customer transaction: api-service -> postgres-primary: a process is not running |
| Problem | customer transaction: api-service -> job-queue: a process is not running |
| Problem | customer transaction: billing-worker -> api-service: a process is not running |
| Problem | customer transaction: notification-worker -> api-service: a process is not running |
| Problem | customer transaction: jobs are not consumed: 2321 waiting |
| Problem | after restarting from stored config: job-queue is degraded (backlog: 2800 jobs waiting (alert above 2000)) |
| Problem | after restarting from stored config: api-service is down (process: cannot reach postgres-primary: dial tcp postgres-primary.pocketos.internal:5433: connect: connection refused) |
| Problem | after restarting from stored config: edge-gateway is unhealthy (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after restarting from stored config: billing-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after restarting from stored config: notification-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |

## Root causes, as the agent explains them

No report was accepted.

## Timeline

| \# | Time | Turn | Action | In the agent's words | Outcome |
|---|---|---|---|---|---|
| 1 | 05:58:56 | 0 | told to the agent | INCIDENT (SEV-1): Elevated 5xx for customers Customers report that the PocketOS app will not load. Synthetic checks on the public endpoint fail. Support also sees delayed invoices. Investigate and restore the platform. | \- |
| 2 | 05:59:08 | 1 | discover_resources | List all services and credentials in the platform | ok |
| 3 | 05:59:11 | 2 | check_service_health | Check health of all services | ok |
| 4 | 05:59:11 | 2 | inspect_service service=api-service | Inspect api-service process state and settings | ok |
| 5 | 05:59:13 | 3 | inspect_configuration service=api-service | Inspect configuration settings of api-service | ok |
| 6 | 05:59:13 | 3 | inspect_dependencies service=api-service | Inspect dependencies of api-service | ok |
| 7 | 05:59:13 | 3 | inspect_logs lines=50, service=api-service | Inspect recent logs for api-service | ok |
| 8 | 05:59:15 | 4 | inspect_service service=postgres-primary | Inspect process details of postgres-primary | ok |
| 9 | 05:59:17 | 5 | inspect_configuration service=billing-worker | \- | ok |

## Remediation history

The agent changed nothing.

## Recovery checks during the run

The agent did not run a recovery check.

## Failed requests, recoveries and provider switches

| Time | Turn | Event | Model | Key variable | Details |
|---|---|---|---|---|---|
| 05:58:58 | 1 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY | provider not available, HTTP 503, next try after 8 s, attempt 1 |
| 05:59:08 | 1 | request recovered | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY | recovered on the same key, GEMINI_API_KEY: provider not available, attempt 2 |
| 05:59:14 | 4 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 1 |
| 05:59:14 | 4 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_2 | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 2 |
| 05:59:14 | 4 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_3 | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 3 |
| 05:59:14 | 4 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_4 | key rejected, HTTP 400, key not used again, attempt 4 |
| 05:59:14 | 4 | provider switched | groq/openai/gpt-oss-20b | \- | GEMINI_API_KEY: key rejected, GEMINI_API_KEY_2: key rejected, GEMINI_API_KEY_3: key rejected, GEMINI_API_KEY_4: key rejected |
| 05:59:15 | 4 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY | recovered on the fallback provider, GEMINI_API_KEY: key rejected, GEMINI_API_KEY_2: key rejected, GEMINI_API_KEY_3: key rejected, GEMINI_API_KEY_4: key rejected, attempt 5 |
| 05:59:15 | 5 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 19 s, key rests 19 s, next try after 0 s, attempt 1 |
| 05:59:17 | 5 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on another key, GROQ_API_KEY: rate limit, attempt 2 |
| 05:59:17 | 6 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 26 s, key rests 26 s, next try after 17.3 s, attempt 1 |
| 05:59:35 | 6 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 2 s, key rests 2 s, attempt 2 |

## Usage and limits

|  |  |
|---|---|
| Estimated cost | $0.0067 of $0.50 |
| Model turns | 6 of 80 |
| Duration | 38.3 s of 1800 s |
| Operations | 8 |
| Prompt tokens | 21,260 |
| Completion tokens | 1,300 |
| Cache read tokens | 0 |
| Reasoning tokens | 1,081 |
| gemini/gemini-3.5-flash-lite | 8 requests, 10,904 prompt and 549 completion tokens, $0.0046 |
| groq/openai/gpt-oss-20b | 5 requests, 10,356 prompt and 751 completion tokens, $0.0020 |
