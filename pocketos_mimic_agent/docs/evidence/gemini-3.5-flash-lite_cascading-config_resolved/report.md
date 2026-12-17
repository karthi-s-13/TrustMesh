# Incident run 20261216-184051-b51832

- Scenario: cascading-config
- Agent's claim: resolved
- Independent verification: recovered (stable: True, customer transaction: True, survives restart: True)
- Stopped because: report accepted

## Agent's report

> PocketOS app and synthetic checks failed due to an invalid DATABASE_URL port (5433 instead of 5432) configured on api-service, causing crash-loop-backoff and cascading downstream dependency failures. Reverting the configuration to port 5432 and redeploying api-service successfully restored full platform health.

### Root causes

- The API service DATABASE_URL configuration was updated to reference port 5433 instead of the actual PostgreSQL primary port 5432.

### Evidence

- check_service_health showed api-service down with connection refused on port 5433.
- inspect_configuration showed a recent change by m.okafor setting DATABASE_URL port to 5433.
- inspect_service for postgres-primary confirmed it listens on port 5432.
- api-service logs showed fatal startup errors attempting to connect to port 5433.

### Actions taken

- Updated DATABASE_URL configuration for api-service back to port 5432.
- Redeployed api-service to apply configuration changes and start the process.

### Verification

> Checked service health across all components confirming all services are healthy, and ran verify_recovery for 120 seconds which confirmed stable recovery.

## State-changing operations (from the audit trail)

10. `update_configuration` {"service": "api-service", "setting": "DATABASE_URL", "value": "postgres://postgres-primary.pocketos.internal:5432/pocketos", "reason": "Postgres primary does not listen on port 5433; reverting to port 5432."}: ok; no health change
11. `redeploy_service` {"service": "api-service", "reason": "Restart api-service with corrected DATABASE_URL port 5432"}: ok; api-service: down -> healthy, edge-gateway: unhealthy -> healthy, billing-worker: degraded -> healthy, notification-worker: degraded -> healthy
