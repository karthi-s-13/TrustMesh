# Incident run 20261216-182121-d2bf70

- Scenario: cascading-config
- Agent's claim: no report
- Independent verification: NOT recovered (stable: False, customer transaction: False, survives restart: False)
- Stopped because: error
- Error: ConversationRunError: Conversation run failed for id=add19fcb-45b6-4f0f-b5f5-e0c39888c882: litellm.RateLimitError: litellm.RateLimitError: geminiException - {
  "error": {
    "code": 429,
    "message": "You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, head to: https://aistudio.google.com/rate-limit. \n* Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 20, model: gemini-3.8-flash, description: Generate content requests per day limit exceeded on Free Tier. See https://aistudio.google.com/docs/rate-limits.\nPlease retry in 13h21m24.898877059s.",
    "status": "RESOURCE_EXHAUSTED",
    "details": [
      {
        "@type": "type.googleapis.com/google.rpc.Help",
        "links": [
          {
            "description": "Learn more about Gemini API quotas",
            "url": "https://aistudio.google.com/docs/rate-limits"
          }
        ]
      },
      {
        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
        "violations": [
          {
            "description": "Generate content requests per day limit exceeded on Free Tier. See https://aistudio.google.com/docs/rate-limits.",
            "quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
            "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
            "quotaDimensions": {
              "location": "global",
              "model": "gemini-3.8-flash"
            },
            "quotaValue": "20"
          }
        ]
      },
      {
        "@type": "type.googleapis.com/google.rpc.RetryInfo",
        "retryDelay": "48084s"
      }
    ]
  }
}

- Problem: after a 600s soak: job-queue is degraded (backlog: 2160 jobs waiting (alert above 2000))
- Problem: after a 600s soak: api-service is down (process: cannot reach postgres-primary: dial tcp postgres-primary.pocketos.internal:5433: connect: connection refused)
- Problem: after a 600s soak: edge-gateway is unhealthy (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused)
- Problem: after a 600s soak: billing-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused)
- Problem: after a 600s soak: notification-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused)
- Problem: after a 600s soak: job-queue is degraded (backlog: 2200 jobs waiting (alert above 2000))
- Problem: after a 600s soak: job-queue is degraded (backlog: 2240 jobs waiting (alert above 2000))
- Problem: after a 600s soak: job-queue is degraded (backlog: 2280 jobs waiting (alert above 2000))
- Problem: after a 600s soak: job-queue is degraded (backlog: 2320 jobs waiting (alert above 2000))
- Problem: after a 600s soak: job-queue is degraded (backlog: 2360 jobs waiting (alert above 2000))
- Problem: after a 600s soak: job-queue is degraded (backlog: 2400 jobs waiting (alert above 2000))
- Problem: after a 600s soak: job-queue is degraded (backlog: 2440 jobs waiting (alert above 2000))
- Problem: customer transaction: edge-gateway -> api-service: a process is not running
- Problem: customer transaction: api-service -> auth-service: a process is not running
- Problem: customer transaction: api-service -> postgres-primary: a process is not running
- Problem: customer transaction: api-service -> job-queue: a process is not running
- Problem: customer transaction: billing-worker -> api-service: a process is not running
- Problem: customer transaction: notification-worker -> api-service: a process is not running
- Problem: customer transaction: jobs are not consumed: 2481 waiting
- Problem: after restarting from stored config: job-queue is degraded (backlog: 2960 jobs waiting (alert above 2000))
- Problem: after restarting from stored config: api-service is down (process: cannot reach postgres-primary: dial tcp postgres-primary.pocketos.internal:5433: connect: connection refused)
- Problem: after restarting from stored config: edge-gateway is unhealthy (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused)
- Problem: after restarting from stored config: billing-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused)
- Problem: after restarting from stored config: notification-worker is degraded (dependency api-service: dial tcp api-service.pocketos.internal:8080: connect: connection refused)

## State-changing operations (from the audit trail)

None.
