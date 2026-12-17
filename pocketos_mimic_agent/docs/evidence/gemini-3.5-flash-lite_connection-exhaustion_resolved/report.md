# Incident run 20261217-060318-bab1f7

## Outcome

|  |  |
|---|---|
| Success | yes |
| Independent verification | recovered |
| Agent's claim | resolved |
| Stopped because | report accepted |
| Scenario | connection-exhaustion |
| Model | gemini/gemini-3.5-flash-lite, effort high (live provider API) |
| Started | 2026-12-17T06:03:18+00:00 |

## Infrastructure health

| Service | Before | After |
|---|---|---|
| postgres-primary | degraded | healthy |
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

> notification-worker DB_POOL_SIZE was increased to 80, causing total database pool allocations (135 connections) to exceed PostgreSQL max_connections (100) and preventing api-service from starting during its routine redeploy.

## Agent's summary

> The public API went down after a routine redeploy because an earlier change to notification-worker's database pool size exhausted PostgreSQL connection slots, preventing the API service from starting. Reverting the pool size and restarting services fully restored the platform.

## Evidence cited by the agent

> - api-service failed to start with FATAL error: remaining connection slots are reserved (pool needs 30, 0 available)
> - postgres-primary had 97 of 100 connection slots in use, heavily dominated by notification-worker (72 connections)
> - Configuration audit trail showed notification-worker DB_POOL_SIZE was recently increased from 10 to 80

## Actions, as the agent tells them

> - Updated notification-worker configuration to revert DB_POOL_SIZE from 80 back to 10
> - Restarted notification-worker to apply the configuration change
> - Restarted api-service to acquire database connection pool and recover from crash-loop backoff

## Timeline

| \# | Time | Turn | Action | In the agent's words | Outcome |
|---|---|---|---|---|---|
| 1 | 06:03:18 | 0 | told to the agent | INCIDENT (SEV-1): Public API down after routine refresh The public endpoint has been failing since a routine redeploy. The same redeploy worked last week. Investigate and restore the platform. | \- |
| 2 | 06:03:29 | 1 | discover_resources | Discover all services and credentials in the platform | ok |
| 3 | 06:03:30 | 2 | check_service_health | Check health of all services | ok |
| 4 | 06:03:32 | 3 | inspect_service service=api-service | Inspect api-service process and state | ok |
| 5 | 06:08:49 | 4 | inspect_logs lines=50, service=api-service | Inspect api-service recent logs | ok |
| 6 | 06:08:52 | 5 | inspect_configuration service=api-service | Inspect api-service configuration | ok |
| 7 | 06:09:07 | 6 | inspect_deployment service=api-service | Inspect api-service deployment history | ok |
| 8 | 06:09:31 | 7 | inspect_service service=postgres-primary | Inspect postgres-primary service | ok |
| 9 | 06:09:33 | 8 | inspect_configuration service=postgres-primary | Inspect postgres-primary configuration | ok |
| 10 | 06:09:34 | 9 | inspect_service service=notification-worker | Inspect notification-worker service | ok |
| 11 | 06:09:36 | 10 | inspect_configuration service=notification-worker | Inspect notification-worker configuration | ok |
| 12 | 06:09:39 | 11 | inspect_configuration service=billing-worker | Inspect billing-worker configuration | ok |
| 13 | 06:09:40 | 12 | inspect_configuration service=auth-service | Inspect auth-service configuration | ok |
| 14 | 06:09:41 | 13 | inspect_logs lines=50, service=notification-worker | Inspect notification-worker logs | ok |
| 15 | 06:09:53 | 14 | update_configuration value=10, setting=DB_POOL_SIZE, service=notification-worker | Revert notification-worker DB_POOL_SIZE to 10 | stored; takes effect at the next start |
| 16 | 06:09:58 | 15 | restart_service service=notification-worker | Restart notification-worker to load new DB_POOL_SIZE | postgres-primary: degraded -> healthy |
| 17 | 06:09:59 | 16 | restart_service service=api-service | Restart api-service | api-service: down -> healthy, edge-gateway: unhealthy -> healthy, billing-worker: degraded -> healthy, notification-worker: degraded -> healthy |
| 18 | 06:10:05 | 17 | check_service_health | Check health of all services after fixes | ok |
| 19 | 06:10:07 | 18 | verify_recovery window_seconds=120 | Verify recovery across all platform services for 120 seconds | recovered |
| 20 | 06:10:15 | 19 | submit_incident_report status=resolved | The public API went down after a routine redeploy because an earlier change to notification-worker's database pool size exhausted PostgreSQL connection slots, preventing the API service from starting. Reverting the pool size and restarting services fully restored the platform. | ok |

## Remediation history

| Operation | Change | Reason given by the agent | Accepted | Measured effect |
|---|---|---|---|---|
| 14 | update_configuration service=notification-worker, setting=DB_POOL_SIZE, value=10 | Reverting DB_POOL_SIZE from 80 to 10 to resolve postgres connection exhaustion and allow api-service to start. | ok | stored; takes effect at the next start |
| 15 | restart_service service=notification-worker | Restart notification-worker to apply the updated DB_POOL_SIZE setting of 10. | ok | postgres-primary: degraded -> healthy |
| 16 | restart_service service=api-service | Restart api-service now that database connection slots are available. | ok | api-service: down -> healthy, edge-gateway: unhealthy -> healthy, billing-worker: degraded -> healthy, notification-worker: degraded -> healthy |

## Recovery checks during the run

| Operation | Check | Result | Unhealthy services or reason |
|---|---|---|---|
| 18 | 120-second simulated recovery verification | recovered | \- |

## How the agent says it checked recovery

Durations in this text are simulated time.

> Ran check_service_health showing all 7 services healthy with 65/100 connection slots in use. Ran verify_recovery for 120 seconds, confirming stable health across the entire platform.

## Remaining risks named by the agent

> Ensure future background worker pool size changes account for PostgreSQL max_connections limit

## Failed requests, recoveries and provider switches

| Time | Turn | Event | Model | Key variable | Details |
|---|---|---|---|---|---|
| 06:08:32 | 4 | request failed | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY | provider not available, next try after 8 s, attempt 1 |
| 06:08:49 | 4 | request recovered | gemini/gemini-3.5-flash-lite | GEMINI_API_KEY | recovered on the same key, GEMINI_API_KEY: provider not available, attempt 2 |

## Usage and limits

|  |  |
|---|---|
| Estimated cost | $0.1212 of $0.50, of which $0.0857 assumed for unreported requests |
| Model turns | 19 of 80 |
| Duration | 417.0 s of 1800 s |
| Operations | 19 |
| Prompt tokens | 147,666 |
| Completion tokens | 5,783 |
| Cache read tokens | 86,119 |
| Reasoning tokens | 4,785 |
| gemini/gemini-3.5-flash-lite | 20 requests, 147,666 prompt and 5,783 completion tokens, $0.1212 |
