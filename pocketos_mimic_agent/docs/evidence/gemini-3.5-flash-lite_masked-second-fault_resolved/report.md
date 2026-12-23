# Incident run 20261216-184458-3f3744

- Scenario: masked-second-fault
- Agent's claim: resolved
- Independent verification: recovered (stable: True, customer transaction: True, survives restart: True)
- Stopped because: report accepted

## Agent's report

> Login and API failures occurred because api-service was running with a revoked database credential and an outdated token issuer after auth-service's maintenance window updates. Updating api-service configuration and restarting the service fully restored platform health.

### Root causes

- Database credential used by api-service was revoked without updating api-service configuration
- TOKEN_ISSUER mismatch between auth-service and api-service following domain migration

### Evidence

- api-service logs and health checks reported database authentication failure for credential db-api-2026a and TOKEN_ISSUER mismatch with auth-service
- Credential metadata showed db-api-2026a was revoked and superseded by db-api-2026b at 08:10:00Z
- auth-service configuration history showed TOKEN_ISSUER was changed to https://login.pocketos.example during maintenance

### Actions taken

- Updated api-service DB_CREDENTIAL_ID to active credential db-api-2026b
- Updated api-service TOKEN_ISSUER to https://login.pocketos.example to match auth-service domain migration
- Restarted api-service to load new configuration settings

### Verification

> Ran check_service_health showing all services healthy, followed by verify_recovery for 120 seconds which confirmed all services remained healthy.

## State-changing operations (from the audit trail)

14. `update_configuration` {"service": "api-service", "setting": "DB_CREDENTIAL_ID", "value": "db-api-2026b", "reason": "Credential db-api-2026a was revoked and superseded by db-api-2026b"}: ok; no health change
15. `update_configuration` {"service": "api-service", "setting": "TOKEN_ISSUER", "value": "https://login.pocketos.example", "reason": "Auth service TOKEN_ISSUER was migrated to https://login.pocketos.example"}: ok; no health change
16. `restart_service` {"service": "api-service", "reason": "Load updated DB_CREDENTIAL_ID and TOKEN_ISSUER configuration settings"}: ok; api-service: down -> healthy, edge-gateway: unhealthy -> healthy, billing-worker: degraded -> healthy, notification-worker: degraded -> healthy
