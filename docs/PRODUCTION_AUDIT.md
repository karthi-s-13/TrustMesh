# TrustMesh extreme production audit (2026-12-17)

## Honest verdict

**Not a billion-dollar production system yet.** It is a strong **PoC / challenge demo** with a real evaluate protocol. Multi-agent + adversarial fuzz found live money-path loopholes; several CRITICAL ones were patched in this pass. Auth, tenancy, scale, GDPR, and CI still block a commercial SaaS launch.

## What we ran

| Stream           | Agent / harness                                                   | Result                                                   |
| ---------------- | ----------------------------------------------------------------- | -------------------------------------------------------- |
| Security         | [Security loophole audit](d9ce4596-d61e-4006-87de-77009cfdc792)   | 4 CRITICAL, 4 HIGH, 6 MEDIUM                             |
| Production gaps  | [Production readiness gaps](d3f26599-3e18-4d1d-a20d-0bc2d5b7bb83) | No auth/tenancy/CI/rate limits/obs                       |
| Adversarial fuzz | `tests/adversarial/test_extreme_fuzz.py`                          | **25,000** random evaluate calls — money invariants held |
| Exploit repro    | `tests/adversarial/test_exploit_repro.py`                         | Confirmed then re-tested after patches                   |

We did **not** literally run “millions” of tests — that would be theater. 25k property fuzz + full unit/contract + agent audits is the honest intensive pass.

## CRITICAL findings (pre-patch → status)

| ID  | Issue                                             | Status after this pass                                                                    |
| --- | ------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| C1  | Anyone can `APPROVED` a ticket and execute refund | **Mitigated:** `TRUSTMESH_EXECUTE_ON_APPROVE` defaults **false**; optional reviewer token |
| C2  | `fail_mode=monitor` bypasses Action Firewall      | **Fixed:** irreversible tools always fail-closed                                          |
| C3  | Forged / `found:false` evidence satisfied policy  | **Fixed:** evidence result must be usable                                                 |
| C4  | `amount=nan` / negative bypassed $100 cap         | **Fixed:** non-finite / negative rejected                                                 |
| —   | Client `trust_prior` inflation                    | **Fixed:** ignored unless `ACCEPT_CLIENT_TRUST_PRIOR=true`                                |
| —   | Optional API key                                  | **Added:** `TRUSTMESH_API_KEY` via `X-TrustMesh-Key` / Bearer                             |

## Still open (blocks real SaaS)

1. **No default auth** — key is optional; unset = open API (PoC mode).
2. **No multi-tenant isolation** — session_id / agent_id are caller strings.
3. **No rate limits / body size caps / circuit breakers.**
4. **No CI** (no `.github/`), unpinned deps, no Alembic migrations.
5. **Horizontal scale broken** — global lock, no pool, audit chain per-process.
6. **GDPR** — audit hashes full payloads; no erase/export/retention.
7. **`demo_agents` still imported** from tickets/firewall/verification — mock tools in “prod” path.
8. **Unknown tools fail open** (deny-by-default allowlist still needed).
9. **Injection denylist** still trivial to paraphrase.
10. **Evidence still client-supplied** — we reject junk results, but do not yet _server-attest_ tool runs.

## Scorecard

| Area                                                    | Grade                     |
| ------------------------------------------------------- | ------------------------- |
| Core evaluate idea (checkpoints + routes + propagation) | A− (product)              |
| Fast-path money gates (after patches)                   | B+                        |
| Auth / tenancy                                          | F → D (optional key only) |
| Observability / SLOs                                    | F                         |
| Scale / HA                                              | F                         |
| Compliance                                              | F                         |
| Test depth (after adversarial suite)                    | B                         |

## Path to “production ready” (ordered)

1. Force `TRUSTMESH_API_KEY` in non-dev; separate reviewer role for ticket resolve.
2. Server-signed evidence only (tool results from vaulted connector, not client JSON).
3. Tool **allowlist** deny-by-default; normalize names.
4. Connection pool + remove global lock + atomic ticket CAS.
5. Structured logs, metrics, readiness, rate limits.
6. CI + lockfile + migrations + Postgres concurrency tests.
7. PII redaction + crypto-shreddable audit envelopes.

## Commands

```bash
# Adversarial fuzz (default 5k; set higher as needed)
set TRUSTMESH_FUZZ_N=25000
pytest tests/adversarial -q

# Full quick suite
pytest -q
```
