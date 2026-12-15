# TrustMesh — Agent-Agnostic Trust Plane for Reliable AI Decisions

> **An independent "AI Service Mesh" that equips any existing AI agent with explainable confidence estimation, automated verification, risk-aware decision routing, and tamper-evident auditing—with zero changes to the agent's source code.**

---

## Why TrustMesh?

AI agents are increasingly used in workflows where a wrong decision **costs money**, **breaks equipment**, or **puts people at risk**—yet LLMs answer guesses in the exact same confident tone as verified facts.

Instead of rebuilding every agent from scratch, **TrustMesh** attaches outside any existing agent (LangGraph, CrewAI, AutoGen, or custom ReAct bots) across three zero-code network boundaries:
1. **Plug 1 — LLM Proxy (`OPENAI_BASE_URL` drop-in):** Intercepts prompts, reasoning, planned tool calls, and draft answers.
2. **Plug 2 — Tool / MCP Firewall:** Intercepts tool arguments *before* execution, checks `Confidence × Risk`, blocks unsafe writes, and triggers human approval.
3. **Plug 3 — Outer Black-Box Gateway:** Wraps closed agent endpoints (`User → TrustMesh → Agent`) with pre-flight ambiguity detection and post-flight claim verification.

---

## Primary PoC Domain: FinTech & E-Commerce Operations

Our proof-of-concept demonstrates confidence-driven behavior across realistic financial and customer support scenarios:
* **Safe Policy Queries** → High confidence → Direct answer + Explainable Trust Card.
* **Out-of-Knowledge / Hallucination Traps** → Missing evidence detected → CRAG / Factored CoVe verification loop.
* **Ambiguous Requests** (*"Cancel my order"* with multiple active orders) → Uncertainty detected → Targeted clarifying question.
* **Domain Gaps** (multi-currency fraud chargebacks) → Specialist agent handoff.
* **High-Risk Financial Actions** (`refund_payment`, `issue_credit` without verified order evidence) → Tool Firewall blocks + opens live Human Approval ticket.

---

## Confirmed Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Trust Plane Backend** | Python + FastAPI (Async Proxy, Tool Firewall, 7 Trust Engines) |
| **Live Dashboard UI** | React (Trust Cards, Verification Traces, Evaluation Charts, Human Approval Queue) |
| **LLM & Verifier Relay** | Gemini API + Groq API (Smart relay routing, `429` failover, batched API-based NLI/claim verifier) |
| **Database & Realtime** | Supabase (Postgres for Audit Logs, Trust Memory, Policies, Calibration + Realtime for Escalation UI) |
| **Security Model** | Zero-Trust Sidecar (stateless RAM key pass-through, redacted audit logs) & Zero-Key Observer Mode |

---

## Documentation Index

| File | Purpose | Primary Audience |
| :--- | :--- | :--- |
| [01-IDEA-AND-ARCHITECTURE.md](docs/01-IDEA-AND-ARCHITECTURE.md) | Problem alignment, 7-module architecture, algorithms, security modes | Architects, ML Leads, Evaluators |
| [02-WORKING-FLOWS-AND-CONTRACTS.md](docs/02-WORKING-FLOWS-AND-CONTRACTS.md) | End-to-end runtime sequences, JSON schemas, session correlation | Backend & Integration Engineers |
| [03-IMPLEMENTATION-PLAN.md](docs/03-IMPLEMENTATION-PLAN.md) | Repo layout, Gemini/Groq relay rules, Supabase schema, React views | Full Engineering Team |
| [04-DEVELOPMENT-PHASES.md](docs/04-DEVELOPMENT-PHASES.md) | 5 phased milestones, team ownership split, Definition of Done | Team Lead & Developers |
| [05-TESTING-AND-EVALUATION.md](docs/05-TESTING-AND-EVALUATION.md) | Unit/integration tests + Deliverable 4 A/B benchmark methodology | QA, Eval Lead, Evaluators |
| [06-LIVE-DEMO-PLAYBOOK.md](docs/06-LIVE-DEMO-PLAYBOOK.md) | Live demo script, 5 side-by-side FinTech scenarios, stage fallback | Presenters & Demo Drivers |

---

## Planned Repository Structure

```text
trustMesh/
├── README.md
├── docs/                  # Team planning, architecture, testing, and demo docs
├── trustmesh/             # FastAPI Trust Plane (adapters, engines, relay, audit)
├── policies/              # Progent deterministic DSL + contextual rules (YAML/JSON)
├── demo_agents/           # Unmodified baseline FinTech/E-Commerce agents + mock tools
├── eval/                  # 50/50 Calibration & Evaluation dataset + A/B benchmark scripts
├── tests/                 # Automated unit & integration tests
└── dashboard/             # React live UI (Trust Cards + Supabase Realtime Escalation Queue)
```
