# TrustMesh — Confidence Evaluation Service

TrustMesh scores an existing AI agent at natural checkpoints and returns a **calibrated confidence**, an explainable **Trust Card**, and a **route**: `answer` | `verify` | `clarify` | `handoff` | `escalate`.

Your organization keeps its own agent LLM and API keys. TrustMesh is called over HTTP from agent hooks (or an optional Action Firewall for irreversible tools).

> **Source of truth:** [`spec.md`](spec.md)  
> Historical proxy / “three plugs” docs under `docs/01`–`06` are superseded.

---

## Quick start (Windows — tomorrow)

```powershell
# From repo root, with .env already filled (DATABASE_URL + optional Gemini/Groq)
.\scripts\start_tomorrow.ps1
```

Manual equivalent:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/apply_neon_schema.py
python scripts/smoke_ready.py
uvicorn trustmesh.main:app --host 127.0.0.1 --port 8080
```

Dashboard (second terminal):

```bash
cd dashboard
npm install
npm run dev -- --port 5173
```

Open `http://127.0.0.1:5173` → **Admin** (metrics) · **Lab** (Run all probes).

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

Python hook client: `trustmesh.adapters.http_client.EvaluateClient`.

---

## Frontend

Landing, Docs, Install, Console, **Admin**, **Lab**. Set `VITE_TRUSTMESH_URL` if the API is not on `http://127.0.0.1:8080`.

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
trustmesh/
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
