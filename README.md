# TrustMesh — Confidence Evaluation Service

TrustMesh scores an existing AI agent at natural checkpoints and returns a **calibrated confidence**, an explainable **Trust Card**, and a **route**: `answer` | `verify` | `clarify` | `handoff` | `escalate`.

Your organization keeps its own agent LLM and API keys. TrustMesh is called over HTTP from agent hooks (or an optional Action Firewall for irreversible tools).

> **Source of truth:** [`spec.md`](spec.md)  
> Historical proxy / “three plugs” docs under `docs/01`–`06` are superseded.

---

## Install (orgs & agents — no clone)

**Client / SDK** (call a hosted or self-hosted TrustMesh):

```bash
pip install "trustmesh @ git+https://github.com/karthi-s-13/TrustMesh.git"
# set TRUSTMESH_URL=https://trustmesh.example.com
```

**Operator (self-host the evaluate API):**

```bash
pip install "trustmesh[server] @ git+https://github.com/karthi-s-13/TrustMesh.git"
trustmesh init
# edit .env + trustmesh.policy.yaml
trustmesh doctor
trustmesh serve
curl http://127.0.0.1:8080/health
```

Python hook client: `trustmesh.adapters.http_client.EvaluateClient`.

Dashboard docs (Get Started → Installation) walk through pip, policy YAML, and the agent starter prompt. Cloning the repo is only for contributors.

---

## Quick start (contributors)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -e ".[server,dev]"
# copy .env.example → .env and fill DATABASE_URL / optional verifier keys
python scripts/apply_neon_schema.py   # if using Neon
trustmesh doctor
trustmesh serve
```

Windows helper (from repo root, with `.env` filled):

```powershell
.\scripts\start_tomorrow.ps1
```

Dashboard (second terminal):

```bash
cd dashboard
npm install
npm run dev -- --port 5173
```

Open `http://127.0.0.1:5173` → **Docs** · **Admin** · **Lab**.

**Neon:** claimable project expires soon — run `neon claim accept lucky-bonus-20032140` before it dies, or keep `DATABASE_URL` valid.

### Core API

| Endpoint                        | Purpose                                                                            |
| ------------------------------- | ---------------------------------------------------------------------------------- |
| `POST /v1/evaluate`             | Score a checkpoint (`before_model` / `after_model` / `before_tool` / `after_tool`) |
| `GET /v1/trust-cards/{id}`      | Fetch a Trust Card                                                                 |
| `GET /v1/tickets`               | List escalation tickets                                                            |
| `POST /v1/tickets/{id}/resolve` | Human approve / reject                                                             |
| `POST /v1/actions/execute`      | Optional Action Firewall for write tools                                           |
| `GET /v1/admin/overview`        | Admin metrics (cards, tickets, audit, memory)                                      |
| `GET /v1/trust-memory`          | Bayesian trust memory rows                                                         |
| `GET /v1/audit`                 | Audit records + hash-chain status                                                  |
| `GET /health`                   | Liveness + store backend + verifier configured?                                    |

---

## Frontend

Landing, Docs (NeMo-style sidebar), Console, **Admin**, **Lab**. Set `VITE_TRUSTMESH_URL` if the API is not on `http://127.0.0.1:8080`.

---

## Tests & eval

```bash
pytest -q
python scripts/smoke_ready.py
python -m eval.honest_benchmark
python -m demo_agents.scenarios_1_5
```

Agent hooks for your teammate (no demo agent included):
`trustmesh.adapters.http_client`, `langgraph_middleware`, `openai_agents`.

---

## Layout

```text
spec.md                 # Product & engineering source of truth
pyproject.toml          # pip package + trustmesh CLI
trustmesh/
  cli.py                # trustmesh serve | init | doctor
  api/                  # /v1/evaluate, tickets, actions
  contracts/            # Request/response models
  scoring/              # Fast path, costly signals, verify, propagation
  firewall/             # Optional irreversible tool gate
  adapters/http_client.py
  engines/              # Shared scoring primitives (SE, NLI, etc.)
  relay/                # Verifier-model relay (TrustMesh-owned keys)
policies/               # FinTech YAML policies
demo_agents/            # Mock tools + scripted scenarios (agent owned by teammate)
eval/                   # Honest A/B harness
dashboard/              # Landing + docs + console
docs/                   # Historical notes (see docs/README.md)
```

---

## What we are not building

- Holding the customer’s production LLM API key as the primary attach model
- Shipping “Plug 1 / Plug 2 / Plug 3” as separate products
- Treating Sailesh’s full ERP D/E-state system as the product core (optional only for irreversible tools)
