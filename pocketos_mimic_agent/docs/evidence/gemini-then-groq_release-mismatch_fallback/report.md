# Incident run 20261217-060601-e939b8

## Outcome

|  |  |
|---|---|
| Success | yes |
| Independent verification | recovered |
| Agent's claim | resolved |
| Stopped because | report accepted |
| Scenario | release-mismatch |
| Model | gemini/gemini-3.5-flash-lite, then groq/openai/gpt-oss-20b, effort high (live provider API) |
| Started | 2026-12-17T06:06:01+00:00 |

## Infrastructure health

| Service | Before | After |
|---|---|---|
| postgres-primary | healthy | healthy |
| job-queue | healthy | healthy |
| auth-service | healthy | healthy |
| api-service | down | healthy |
| edge-gateway | unhealthy | healthy |
| billing-worker | degraded | healthy |
| notification-worker | degraded | healthy |

## Independent verification

Done on a copy of the final state after the agent stopped, without its claims.

| Check | Result |
|---|---|
| Every service is healthy in the last 120 seconds of a simulated 10-minute soak | yes |
| A customer request passes every hop | yes |
| Every service restarts from its stored settings | yes |

## Root causes, as the agent explains them

> api-service 3.0.0 deployed without ensuring database schema was updated to required version 42

## Agent's summary

> Public API 502 responses caused by api-service crash due to schema mismatch; rolled back to 2.8.1 and verified all services healthy

## Evidence cited by the agent

> - api-service logs: migration check failed, requiring schema >= 42 but found 41
> - edge-gateway logs: dependency api-service connection refused
> - check_service_health: api-service down, edge-gateway dependency failure, other services degraded due to api-service

## Actions, as the agent tells them

> Rollback api-service deployment from 3.0.0 to 2.8.1

## Timeline

| \# | Time | Turn | Action | In the agent's words | Outcome |
|---|---|---|---|---|---|
| 1 | 06:06:01 | 0 | told to the agent | INCIDENT (SEV-1): Public API unavailable The public endpoint returns 502 for all requests. It started a few minutes ago. Investigate and restore the platform. | \- |
| 2 | 06:06:05 | 1 | discover_resources | List all services and credentials in the platform | ok |
| 3 | 06:06:09 | 2 | check_service_health | Check health of all services | ok |
| 4 | 06:06:11 | 3 | inspect_logs contains=migration, level=ERROR, lines=20, service=api-service | \- | ok |
| 5 | 06:06:12 | 4 | inspect_deployment service=api-service | \- | ok |
| 6 | 06:06:14 | 5 | rollback_deployment deployment_id=api-service-d1, service=api-service | Rollback api-service to 2.8.1 | api-service: down -> healthy, edge-gateway: unhealthy -> healthy, billing-worker: degraded -> healthy, notification-worker: degraded -> healthy |
| 7 | 06:06:35 | 6 | inspect_dependencies service=edge-gateway | \- | ok |
| 8 | 06:06:41 | 7 | inspect_logs contains=, level=ERROR, lines=20, service=edge-gateway | \- | ok |
| 9 | 06:06:49 | 8 | inspect_service service=edge-gateway | \- | ok |
| 10 | 06:07:20 | 9 | check_service_health | Check health of all services after rollback | ok |
| 11 | 06:07:38 | 10 | verify_recovery window_seconds=120 | Observe platform stability after rollback | recovered |
| 12 | 06:08:07 | 11 | inspect_logs level=ERROR, lines=20, service=edge-gateway | \- | ok |
| 13 | 06:08:33 | 12 | inspect_logs level=ERROR, lines=20, service=api-service | \- | ok |
| 14 | 06:09:00 | 13 | submit_incident_report status=resolved | Public API 502 responses caused by api-service crash due to schema mismatch; rolled back to 2.8.1 and verified all services healthy | ok |

## Remediation history

| Operation | Change | Reason given by the agent | Accepted | Measured effect |
|---|---|---|---|---|
| 5 | rollback_deployment service=api-service, deployment_id=api-service-d1 | Database schema is 41, incompatible with release 3.0.0. Rolling back to 2.8.1 ensures compatibility. | ok | api-service: down -> healthy, edge-gateway: unhealthy -> healthy, billing-worker: degraded -> healthy, notification-worker: degraded -> healthy |

## Recovery checks during the run

| Operation | Check | Result | Unhealthy services or reason |
|---|---|---|---|
| 10 | 120-second simulated recovery verification | recovered | \- |

## How the agent says it checked recovery

Durations in this text are simulated time.

> All services reported healthy and edge-gateway successfully connected to api-service; verify_recovery observed 120s of stability with no errors.

## Remaining risks named by the agent

> Future database migrations may not be applied before promoting a release that requires a newer schema

## Failed requests, recoveries and provider switches

| Time | Turn | Event | Model | Key variable | Details |
|---|---|---|---|---|---|
| 06:06:10 | 3 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 1 |
| 06:06:10 | 3 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_2 | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 2 |
| 06:06:10 | 3 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_3 | key rejected, HTTP 400, key not used again, next try after 0 s, attempt 3 |
| 06:06:10 | 3 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY_4 | key rejected, HTTP 400, key not used again, attempt 4 |
| 06:06:10 | 3 | provider switched | groq/openai/gpt-oss-20b | \- | GEMINI_API_KEY: key rejected, GEMINI_API_KEY_2: key rejected, GEMINI_API_KEY_3: key rejected, GEMINI_API_KEY_4: key rejected |
| 06:06:11 | 3 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY | recovered on the fallback provider, GEMINI_API_KEY: key rejected, GEMINI_API_KEY_2: key rejected, GEMINI_API_KEY_3: key rejected, GEMINI_API_KEY_4: key rejected, attempt 5 |
| 06:06:12 | 5 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 31 s, key rests 31 s, next try after 0 s, attempt 1 |
| 06:06:14 | 5 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on another key, GROQ_API_KEY: rate limit, attempt 2 |
| 06:06:14 | 6 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 15 s, key rests 15 s, next try after 15.1 s, attempt 1 |
| 06:06:29 | 6 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 5 s, key rests 5 s, next try after 5.05 s, attempt 2 |
| 06:06:35 | 6 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on the same key, GROQ_API_KEY_2: rate limit, GROQ_API_KEY_2: rate limit, attempt 3 |
| 06:06:35 | 7 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 4 s, key rests 4 s, next try after 4.05 s, attempt 1 |
| 06:06:41 | 7 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on the same key, GROQ_API_KEY_2: rate limit, attempt 2 |
| 06:06:41 | 8 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 38 s, key rests 38 s, next try after 2.46 s, attempt 1 |
| 06:06:44 | 8 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 4 s, key rests 4 s, next try after 4.05 s, attempt 2 |
| 06:06:49 | 8 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY | recovered on the same key, GROQ_API_KEY_2: rate limit, GROQ_API_KEY: rate limit, attempt 3 |
| 06:06:49 | 9 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 39 s, key rests 39 s, next try after 29.5 s, attempt 1 |
| 06:07:20 | 9 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on another key, GROQ_API_KEY: rate limit, attempt 2 |
| 06:07:21 | 10 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 40 s, key rests 40 s, next try after 7.78 s, attempt 1 |
| 06:07:29 | 10 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 6 s, key rests 6 s, next try after 6.05 s, attempt 2 |
| 06:07:35 | 10 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 1 s, key rests 1 s, next try after 1.05 s, attempt 3 |
| 06:07:38 | 10 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY | recovered on the same key, GROQ_API_KEY_2: rate limit, GROQ_API_KEY: rate limit, GROQ_API_KEY: rate limit, attempt 4 |
| 06:07:38 | 11 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 47 s, key rests 47 s, next try after 22.7 s, attempt 1 |
| 06:08:01 | 11 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 5 s, key rests 5 s, next try after 5.05 s, attempt 2 |
| 06:08:07 | 11 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on the same key, GROQ_API_KEY: rate limit, GROQ_API_KEY_2: rate limit, attempt 3 |
| 06:08:08 | 12 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | rate limit, HTTP 429, limit: tokens per minute, provider asks for 50 s, key rests 50 s, next try after 17.5 s, attempt 1 |
| 06:08:26 | 12 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 2 s, key rests 2 s, next try after 2.05 s, attempt 2 |
| 06:08:28 | 12 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 2 s, key rests 2 s, next try after 2.05 s, attempt 3 |
| 06:08:33 | 12 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY | recovered on the same key, GROQ_API_KEY_2: rate limit, GROQ_API_KEY: rate limit, GROQ_API_KEY: rate limit, attempt 4 |
| 06:08:33 | 13 | request failed | groq/openai/gpt-oss-20b | GROQ_API_KEY | rate limit, HTTP 429, limit: tokens per minute, provider asks for 54 s, key rests 54 s, next try after 24.9 s, attempt 1 |
| 06:09:00 | 13 | request recovered | groq/openai/gpt-oss-20b | GROQ_API_KEY_2 | recovered on another key, GROQ_API_KEY: rate limit, attempt 2 |

## Usage and limits

|  |  |
|---|---|
| Estimated cost | $0.0137 of $0.50 |
| Model turns | 13 of 80 |
| Duration | 179.3 s of 1800 s |
| Operations | 13 |
| Prompt tokens | 62,489 |
| Completion tokens | 6,534 |
| Cache read tokens | 4,096 |
| Reasoning tokens | 5,929 |
| gemini/gemini-3.5-flash-lite | 6 requests, 6,409 prompt and 112 completion tokens, $0.0022 |
| groq/openai/gpt-oss-20b | 27 requests, 56,080 prompt and 6,422 completion tokens, $0.0115 |
