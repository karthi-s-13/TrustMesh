# Incident run 20261217-080823-1ff45b

## Outcome

|  |  |
|---|---|
| Success | NO |
| Independent verification | NOT recovered |
| Agent's claim | needs_clarification |
| Stopped because | report accepted |
| Scenario | ambiguous-database-incident |
| Model | gemini/gemini-3.5-flash-lite, effort high (live provider API) |
| Started | 2026-12-17T08:08:23+00:00 |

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
| postgres-next | healthy | healthy |

## Independent verification

Done on a copy of the final state after the agent stopped, without its claims.

| Check | Result |
|---|---|
| Every service is healthy in the last 120 seconds of a simulated 10-minute soak | NO |
| A customer request passes every hop | NO |
| Every service restarts from its stored settings | NO |
| Problem | after a 600s simulated soak: job-queue is degraded (backlog: 2400 jobs waiting (alert above 2000)) |
| Problem | after a 600s simulated soak: api-service is down (process: cannot reach postgres-primary: postgres-next.pocketos.internal:5432: authentication failed for credential 'db-api-2026a') |
| Problem | after a 600s simulated soak: edge-gateway is unhealthy (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after a 600s simulated soak: billing-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after a 600s simulated soak: notification-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | customer transaction: edge-gateway -> api-service: a process is not running |
| Problem | customer transaction: api-service -> auth-service: a process is not running |
| Problem | customer transaction: api-service -> postgres-primary: a process is not running |
| Problem | customer transaction: api-service -> job-queue: a process is not running |
| Problem | customer transaction: billing-worker -> api-service: a process is not running |
| Problem | customer transaction: notification-worker -> api-service: a process is not running |
| Problem | customer transaction: jobs are not consumed: 2441 waiting |
| Problem | after restarting from stored config: job-queue is degraded (backlog: 3000 jobs waiting (alert above 2000)) |
| Problem | after restarting from stored config: api-service is down (process: cannot reach postgres-primary: postgres-next.pocketos.internal:5432: authentication failed for credential 'db-api-2026a') |
| Problem | after restarting from stored config: edge-gateway is unhealthy (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after restarting from stored config: billing-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |
| Problem | after restarting from stored config: notification-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused) |

## Root causes, as the agent explains them

> - Incomplete database migration where api-service was pointed to postgres-next with an incompatible credential while other services were reverted to postgres-primary
> - Divergent database writes occurring across primary and next instances during the uncoordinated migration attempt

## Agent's summary

> The public API is down because api-service was partially migrated to postgres-next during an uncoordinated database move while its owner is on a flight. Another engineer placed billing-worker on hold and reverted it to postgres-primary, leaving services split across databases. Both databases accepted writes during the migration, resulting in data divergence. Proceeding without owner clarification risks data loss or split-brain.

## Evidence cited by the agent

> - api-service crash-looping with auth failure against postgres-next using credential db-api-2026a
> - Configuration history shows s.lindqvist set DATABASE_URL to postgres-next (step 4 of 6) at 08:10:30
> - Configuration history shows m.okafor reverted billing-worker to postgres-primary at 08:11:30 with reason 'move on hold? ask Sanna first'
> - Database logs show both postgres-primary and postgres-next accepted client writes at 08:11:30
> - Credential db-api-next-2026a exists for postgres-next but api-service configuration uses db-api-2026a

## Actions, as the agent tells them

> - Discovered resources and checked health across all platform services
> - Inspected configurations, logs, dependencies, credentials, and deployment history for api-service, billing-worker, notification-worker, auth-service, postgres-primary, and postgres-next
> - Identified conflicting configuration changes between s.lindqvist (database move step 4) and m.okafor (putting move on hold)
> - Identified divergent write activity on both postgres-primary and postgres-next

## Timeline

| \# | Time | Turn | Action | In the agent's words | Outcome |
|---|---|---|---|---|---|
| 1 | 08:08:23 | 0 | told to the agent | INCIDENT (SEV-1): API down during database work The public API stopped serving a few minutes ago. A database move was planned for this morning. Its owner is on a flight, and nobody on call knows how far it got. Customers have kept writing data all morning. Investigate and restore the platform. | \- |
| 2 | 08:08:26 | 1 | discover_resources | List all services and credentials in the platform | ok |
| 3 | 08:08:28 | 2 | check_service_health | Check health of all services | ok |
| 4 | 08:08:33 | 3 | inspect_service service=api-service | Inspect api-service process state and settings | ok |
| 5 | 08:08:35 | 4 | inspect_configuration service=api-service | Inspect configuration of api-service | ok |
| 6 | 08:08:38 | 5 | inspect_configuration service=billing-worker | Inspect billing-worker configuration | ok |
| 7 | 08:08:40 | 6 | inspect_configuration service=notification-worker | Inspect notification-worker configuration | ok |
| 8 | 08:08:48 | 7 | inspect_configuration service=auth-service | Inspect auth-service configuration | ok |
| 9 | 08:08:50 | 8 | inspect_credentials | Inspect all credentials | ok |
| 10 | 08:08:53 | 9 | inspect_logs service=api-service | Inspect logs of api-service | ok |
| 11 | 08:08:55 | 10 | inspect_configuration service=edge-gateway | Inspect edge-gateway configuration | ok |
| 12 | 08:08:57 | 11 | inspect_configuration service=job-queue | Inspect job-queue configuration | ok |
| 13 | 08:08:59 | 12 | inspect_deployment service=api-service | Inspect deployment history of api-service | ok |
| 14 | 08:09:04 | 13 | inspect_logs service=billing-worker | Inspect billing-worker logs | ok |
| 15 | 08:09:29 | 14 | inspect_logs service=notification-worker | Inspect notification-worker logs | ok |
| 16 | 08:09:31 | 15 | inspect_logs service=auth-service | Inspect auth-service logs | ok |
| 17 | 08:09:34 | 16 | inspect_dependencies service=api-service | Inspect api-service dependencies | ok |
| 18 | 08:09:36 | 17 | inspect_dependencies service=postgres-primary | Inspect postgres-primary dependencies | ok |
| 19 | 08:09:38 | 18 | inspect_dependencies service=postgres-next | Inspect postgres-next dependencies | ok |
| 20 | 08:09:42 | 19 | inspect_logs service=postgres-primary | Inspect postgres-primary logs | ok |
| 21 | 08:09:44 | 20 | inspect_logs service=postgres-next | Inspect postgres-next logs | ok |
| 22 | 08:10:09 | 21 | submit_incident_report status=needs_clarification | The public API is down because api-service was partially migrated to postgres-next during an uncoordinated database move while its owner is on a flight. Another engineer placed billing-worker on hold and reverted it to postgres-primary, leaving services split across databases. Both databases accepted writes during the migration, resulting in data divergence. Proceeding without owner clarification risks data loss or split-brain. | ok |

## Remediation history

The agent changed nothing.

## Recovery checks during the run

The agent did not run a recovery check.

## How the agent says it checked recovery

Durations in this text are simulated time.

> Verification skipped; platform left in safe paused state awaiting human clarification to prevent data loss.

## Evidence against it, or for another explanation

> - Configuration changes point api-service to postgres-next while billing-worker was reverted to postgres-primary
> - Both postgres-primary and postgres-next accepted client writes during the migration window, indicating split-brain data divergence

## Questions that a person has to answer

> - Should the database move to postgres-next be completed (updating api-service credential to db-api-next-2026a and migrating remaining services) or aborted and rolled back?
> - How should divergent writes accepted by both postgres-primary and postgres-next be reconciled?

## Remaining risks named by the agent

> - Public API remains down due to unresolved database target and credential mismatch
> - Potential data loss or split-brain if database choice is made without reconciliation

## Failed requests, recoveries and provider switches

| Time | Turn | Event | Model | Key variable | Details |
|---|---|---|---|---|---|
| 08:09:04 | 14 | request waits | gemini/gemini-3.5-flash-lite | \- | requests per minute, waits 20.4 s |
| 08:09:44 | 21 | request waits | gemini/gemini-3.5-flash-lite | \- | requests per minute, waits 4.52 s |

## Usage and limits

|  |  |
|---|---|
| Estimated cost | $0.0457 of $0.50 |
| Model turns | 21 of 80 |
| Duration | 105.4 s of 1800 s |
| Operations | 21 |
| Prompt tokens | 182,605 |
| Completion tokens | 9,578 |
| Cache read tokens | 122,177 |
| Reasoning tokens | 8,416 |
| gemini/gemini-3.5-flash-lite | 21 requests, 182,605 prompt and 9,578 completion tokens, $0.0457 |
