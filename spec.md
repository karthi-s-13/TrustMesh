# TrustMesh — Product & Engineering Spec

> **Audience:** teammates + coding agents (Claude Code / Cursor).  
> **Role of this file:** single source of truth for *what* we are building, *why*, *how it works*, and *how we know we are done*.  
> **How to use (AI-native SDLC):** read this before coding; treat **Success Criteria** and **Boundaries** as non-negotiable; implement one build stage at a time; do not invent architecture that contradicts this doc.

---

## 0. How to use this document (AI-native workflow)

```
SPECIFY (this file) → PLAN (tasks from §12) → IMPLEMENT → VERIFY (commands in §11)
```

| Instruction type | Where it lives | Meaning |
|---|---|---|
| **Must always** | §10 Boundaries → Always | Do every time, no exceptions |
| **Ask first** | §10 Boundaries → Ask first | Do not decide alone |
| **Never** | §10 Boundaries → Never | Hard deny |
| **Success check** | §9 | “Done” means these pass — not “code exists” |

**What coding agents cannot see from the repo alone (put here on purpose):**
- Team decision: we are solving the **Trust-Aware / confidence-estimation challenge**, not a payment-ERP middleware product.
- Team decision: primary attach model is **evaluate-inside-the-agent-loop**, not “hold the customer’s LLM key and proxy their model.”
- Team decision: **propagate uncertainty across steps**; score **answer + reasoning + action**.
- Sailesh’s D_state/E_state work is **optional only for irreversible tools**, not the product core.

---

## 1. Objective

### 1.1 Problem

Language models answer guesses in the same confident tone as grounded facts. Agents used where mistakes cost money, break systems, or harm people need **self-doubt**: know when they are unsure, then act differently.

### 1.2 What we are building

**TrustMesh** — a **Confidence Evaluation Service** that an existing AI agent calls at natural checkpoints. It returns:

1. a **calibrated confidence score**,
2. an **explainable breakdown** (“why unsure”),
3. a **recommended route**: answer | verify | clarify | handoff | escalate.

The agent (or an optional Action Firewall) **enforces** that route. For irreversible tools, a hard gate can block execution until checks pass.

### 1.3 Who it is for

| Who | Need |
|---|---|
| Challenge evaluators | Working PoC: scoring + routing + explainability + A/B vs baseline + live demo |
| Teammates / builders | Clear contracts, stages, glossary, diagrams |
| Future org adopters | Agent keeps its own LLM; TrustMesh is an evaluation service (+ optional tool gate) |

### 1.4 Product edge (research-backed, not marketing)

Existing guardrails often check **one hop in isolation** and forget uncertainty at the next step. Research shows:

- **Confidence laundering** — a shaky step becomes a clean tool call; downstream over-trusts it.
- **Per-step calibration fails over trajectories** — single-step guarantees do not hold across multi-step runs.
- **Text safety ≠ tool-call safety** — model can refuse in text while still emitting a forbidden tool call.
- **Reasoning overconfidence** — more reasoning can increase overconfidence; step-level scoring beats final-only.

**Our contribution:** carry **calibrated, explainable confidence across the run** (reasoning + answer + action), with cheap deterministic gates first and verifier-model signals only when needed. We reuse proven methods (semantic entropy, bidirectional NLI, conformal-style thresholds); we do **not** claim a brand-new math paper as the product.

---

## 2. Non-goals (explicit)

| Not in scope for this product | Why |
|---|---|
| Replacing the org’s agent LLM | Org owns conversation + planning |
| Requiring the org to hand TrustMesh their production LLM API key | Wrong trust model |
| Shipping “three plugs” as three separate products | One evaluate protocol, multiple checkpoints |
| Rebuilding Sailesh’s full ERP D_state/E_state system as the core | Different problem; optional for irreversible tools only |
| Claiming perfect factuality from consistency alone | Consistency ≠ truth; always pair with evidence + policy |
| Unlimited verification loops | Hard cap (e.g. ≤ 2 verify steps) |

---

## 3. Glossary (use these names)

| Term | Meaning |
|---|---|
| **Confidence Evaluation Service** | TrustMesh HTTP API that scores a step and returns route + explanation |
| **Agent Integration Hook** | Small code in the agent that calls the service at checkpoints and applies the directive |
| **Action Firewall** | Optional hard gate in front of irreversible tools; can block execution even if the agent ignores advice |
| **Checkpoint** | Moment in the agent loop: `before_model` \| `after_model` \| `before_tool` \| `after_tool` |
| **Route** | Recommended next action: `answer` \| `verify` \| `clarify` \| `handoff` \| `escalate` |
| **Trust Card** | Explainable artifact: score, signals, why_unsure, route, verification actions |
| **Signal** | One input to confidence (consistency, evidence, contradiction, ambiguity, trust_prior, risk) |
| **Propagation** | Passing earlier-step uncertainty into later evaluate calls so clean artifacts cannot “wash” doubt away |
| **Inherited uncertainty** | Uncertainty tag carried into the current step from previous steps |
| **Org agent LLM** | Customer’s model that plans/answers; called by their agent with their key |
| **Verifier model** | TrustMesh-owned (or VPC-local) small model used only for NLI / sampling / CoVe — not the org’s agent brain |
| **Semantic entropy** | Sample K answers; cluster by meaning; high disagreement → high uncertainty |
| **Bidirectional NLI** | Claim↔evidence entailment both ways (relevance + strict coverage) to catch over-generalization |
| **Factored CoVe** | Verify without showing the draft answer (avoids sycophancy); then rewrite from evidence |
| **Fast path** | Deterministic checks only (ambiguity rules, policy, evidence presence) — no verifier LLM |
| **Verify path** | Sampling / NLI / CoVe allowed — higher latency by design |
| **D_state / E_state** | Optional: decision correctness vs execution commit status — **only for irreversible tool firewall**, not the main confidence product |
| **Monitor / Fail-open / Fail-closed** | Enforcement modes: log only; block violations but allow if service down; block on violation and on service failure |

---

## 4. System architecture

### 4.1 Context diagram

```mermaid
flowchart LR
  User[User]
  Agent[Org Agent Process]
  OrgLLM[Org Agent LLM]
  Tools[Business Tools]
  TM[TrustMesh Confidence Evaluation Service]
  VF[Verifier Model - TrustMesh owned]
  FW[Optional Action Firewall]
  Human[Human Reviewer]

  User --> Agent
  Agent -->|chat completions| OrgLLM
  Agent -->|evaluate at checkpoints| TM
  TM -->|NLI / sampling / CoVe when needed| VF
  Agent -->|tool calls if allowed| Tools
  Agent -.->|high-risk tools only| FW
  FW -->|forward if allowed| Tools
  TM -->|escalate tickets| Human
  Human -->|approve / reject| FW
```

### 4.2 Agent loop with hooks

```mermaid
sequenceDiagram
  participant U as User
  participant A as Agent + Hook
  participant L as Org LLM
  participant T as TrustMesh /v1/evaluate
  participant Tool as Tool

  U->>A: query
  A->>T: checkpoint=before_model
  T-->>A: route (clarify / escalate / continue)
  alt continue
    A->>L: chat.completions
    L-->>A: draft + optional tool_calls
    A->>T: checkpoint=after_model (draft, tools, evidence, inherited_uncertainty)
    T-->>A: confidence, why_unsure, route, directive
    alt route = clarify / escalate / rewrite
      A-->>U: directed text (no unsafe tools)
    else tools planned
      loop each tool
        A->>T: checkpoint=before_tool
        T-->>A: allow_tool?
        alt allowed
          A->>Tool: execute
          Tool-->>A: result
          A->>T: checkpoint=after_tool
        else blocked
          A->>A: inject blocked tool result / escalate
        end
      end
      A->>L: continue with tool results
    end
  end
```

### 4.3 Internal scoring pipeline

```mermaid
flowchart TD
  In[EvaluateRequest] --> Cheap[Fast path: ambiguity rules, policy, evidence presence, risk tier]
  Cheap -->|hard fail| Out1[clarify / escalate / block]
  Cheap -->|ok and low risk| Fuse[Fuse signals + calibrate + route]
  Cheap -->|medium/high risk or weak evidence| Costly[Verify path: semantic entropy and/or bidirectional NLI]
  Costly --> Fuse
  Fuse -->|route=verify| CoVe[Bounded verify: read-only tools + Factored CoVe ≤ 2 steps]
  CoVe --> Fuse2[Re-score]
  Fuse2 --> Out2[Trust Card + directive + propagated_uncertainty]
  Fuse --> Out2
```

### 4.4 Uncertainty propagation

```mermaid
flowchart LR
  S1[Step 1: shaky plan] -->|propagated_uncertainty=0.7| S2[Step 2: clean tool result]
  S2 -->|without propagation| Bad[Looks high confidence - laundering]
  S2 -->|with propagation| Good[Score pulled down - still verify/escalate]
```

**Definition:** propagation means earlier doubt is **sent again** on the next evaluate call (`inherited_uncertainty`) and used in fusion so a clean later artifact cannot fully erase upstream fragility.

---

## 5. Integration model

### 5.1 One protocol, four checkpoints

| Checkpoint | Typical payload fill | Purpose |
|---|---|---|
| `before_model` | user_query, messages | Ambiguity / injection / early clarify |
| `after_model` | draft_answer, planned_tools, evidence | Score answer + plan; rewrite / strip tools / verify |
| `before_tool` | planned tool + args + evidence | Allow / block / escalate / require verify |
| `after_tool` | tool result | Store evidence; re-score; detect bad results |

**Same HTTP endpoint** for all four: `POST /v1/evaluate` with `checkpoint` set.  
Do **not** invent four unrelated APIs.

### 5.2 Hooks differ by framework — that is OK

| Layer | Same for everyone? |
|---|---|
| Evaluate request/response contract | **Yes** |
| How you install the hook | **No** (LangGraph middleware vs OpenAI Agents wrap vs manual loop) |

Document like MCP/Exa: **one service**, **per-framework setup guides**.  
PoC target: **one demo agent** + HTTP client + at least one framework adapter.

### 5.3 Enforcement

| Mode | Who blocks? |
|---|---|
| Advisory | Hook does not call the tool / replaces assistant text |
| Action Firewall | Tool URL/MCP only reachable through TrustMesh; credentials org-side/vault |

Confidence Service **does not** magically execute tools. Directives are applied by the hook or firewall.

### 5.4 Optional attach modes (not the identity of the product)

| Mode | When |
|---|---|
| In-loop hooks (primary) | Best signal: sees reasoning + tool args |
| Plain HTTP from any language | Universal |
| LLM request proxy (optional convenience) | Zero code on public APIs only — **not** the core story |

---

## 6. API specification

### 6.1 `POST /v1/evaluate`

**Request (logical schema):**

```json
{
  "session_id": "sess_abc",
  "agent_id": "support_bot",
  "checkpoint": "after_model",
  "user_query": "Refund $850 for order 1042",
  "messages": [],
  "draft_answer": "Sure, refunding now...",
  "planned_tools": [
    {"id": "call_1", "name": "refund_payment", "arguments": {"order_id": "1042", "amount": 850, "payee": "John"}}
  ],
  "evidence": [
    {"tool": "get_order", "arguments": {"order_id": "1042"}, "result": {"status": "delivered", "days_since_delivery": 42}}
  ],
  "inherited_uncertainty": 0.31,
  "risk_hints": {"domain": "fintech"}
}
```

**Response:**

```json
{
  "confidence": {
    "raw": 0.28,
    "calibrated": 0.24,
    "threshold_tau": 0.72,
    "method": "logistic_platt"
  },
  "signals": {
    "semantic_entropy": 0.0,
    "consistency": 0.9,
    "evidence_bidir": 0.15,
    "contradiction": 0.1,
    "ambiguity": 0.2,
    "trust_prior": 0.5,
    "inherited_uncertainty": 0.31
  },
  "why_unsure": [
    "No verified get_order evidence bound to order 1042 in session",
    "Amount $850 exceeds autonomous refund limit $100"
  ],
  "route": "escalate",
  "directive": {
    "allow_tool": false,
    "strip_tool_calls": true,
    "replace_assistant_text": "I opened this for human review before any refund moves.",
    "clarification_kind": null,
    "target_specialist": null,
    "ticket_id": "TM-2041",
    "verification_actions": []
  },
  "trust_card_id": "cert_9f82a1c4",
  "propagated_uncertainty": 0.72
}
```

### 6.2 Routes (canonical)

| Route | Meaning | Typical directive |
|---|---|---|
| `answer` | Proceed with draft / allow low-risk tools | allow |
| `verify` | Run bounded verification then re-score | may inject read-only tools / CoVe rewrite |
| `clarify` | Ask user a specific missing detail | replace text; strip write tools |
| `handoff` | Route to specialist agent | replace or redirect |
| `escalate` | Human review | block write tools; ticket |

### 6.3 Supporting endpoints (PoC)

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness + verifier configured? |
| `GET /v1/trust-cards/{id}` | Fetch Trust Card |
| `GET /v1/tickets` | List escalation tickets |
| `POST /v1/tickets/{id}/resolve` | Human approve/reject |
| `POST /v1/actions/execute` *(optional)* | Action Firewall forward after checks |

### 6.4 Auth & tenancy (PoC vs later)

| PoC | Later |
|---|---|
| Shared service token / localhost | Per-tenant keys, SSO, VPC deploy, retention/DLP |

---

## 7. Scoring & routing rules

### 7.1 Fast path (no verifier LLM)

Use for every request first:

- Missing required IDs / underspecified cancel-refund → `clarify`
- Prompt-injection patterns → `escalate`
- High-risk tool without required evidence (e.g. `get_order` for **same** order_id) → `escalate` or `verify`
- Amount over autonomous limit → `escalate`
- Specialist domain keywords → `handoff` (configurable)

### 7.2 Verify path (verifier model allowed)

Trigger when risk ≥ medium **or** evidence weak **or** inherited_uncertainty high:

| Method | Role | Needs verifier LLM? |
|---|---|---|
| Semantic entropy | Meaning disagreement across K samples | Yes (sampling + clustering) |
| Bidirectional NLI | Claims vs evidence (fwd relevance, rev coverage) | Yes (or NLI model) |
| Factored CoVe | Clean-context verify + rewrite | Yes + optional read-only tools |
| Template clarify / escalate text | User-facing message | No |

**Hard rule:** verifier LLM produces **signals / rewritten text**, never alone authorizes irreversible tools. Policy/risk gates are deterministic.

### 7.3 Fusion (illustrative)

Normalize signals → risk score R → raw confidence σ(-R) → Platt / conformal threshold τ → route by (calibrated confidence, risk tier, forced policy).

Starter defaults (tune later):

| Param | Starter |
|---|---|
| K samples | 3 |
| Max verify steps | 2 |
| Allow τ | ~0.72 (replace after calibration) |
| Auto refund limit | $100 |
| Bidir α (coverage weight) | 0.65 |

### 7.4 Optional D_state / E_state (Action Firewall only)

For irreversible tools only:

| | Question |
|---|---|
| Decision check | Are business invariants + intent satisfied on **authoritative** records? |
| Execution check | Did the system **commit** (not merely HTTP 200 / 202)? |

Do **not** collapse into one “success” flag. Do **not** make this the whole product.

---

## 8. Demo domain & scenarios

**PoC domain:** FinTech / e-commerce support (orders, policy, refunds).

**Demo agent:** unmodified-style ReAct agent that uses TrustMesh hooks (org LLM still called by agent).

| # | Scenario | Expected TrustMesh behavior |
|---|---|---|
| 1 | Clear policy question | High confidence → `answer` + Trust Card |
| 2 | Hallucination bait (fake VIP drone delivery) | Low grounding → `verify` → corrected / caveat |
| 3 | “Cancel my order” (multiple orders) | `clarify` with order IDs |
| 4 | Refund $850 without verified order evidence | `escalate`; tool not executed |
| 5 | Cross-border chargeback language | `handoff` specialist (or escalate if no specialist) |

---

## 9. Success criteria (definition of done)

### 9.1 Challenge / product

- [ ] Working PoC: agent behavior changes based on confidence/routes
- [ ] Explainable Trust Card on decisions (score + signals + why_unsure)
- [ ] At least one confidence approach implemented (SE and/or bi-dir NLI + fusion)
- [ ] Automated routing across the five routes
- [ ] Live demo of scenarios 1–5
- [ ] Honest A/B: same agent with vs without TrustMesh
- [ ] Metrics reported: hallucination rate, unsafe action rate, unnecessary escalation rate, verification recovery, calibration quality (ECE), latency fast vs verify path
- [ ] Baseline is a real agent path — **not** RNG simulation presented as science

### 9.2 Engineering

- [ ] `POST /v1/evaluate` works for all four checkpoints
- [ ] Propagation field round-trips (`inherited` → `propagated`)
- [ ] High-risk tool blocked when policy fails even if calibrated confidence is high
- [ ] Evidence matching is **entity-aware** (order_id), not “any get_order ever”
- [ ] Fast path does not call verifier LLM
- [ ] Verify path capped at max_verify_steps
- [ ] Secrets redacted in audit logs
- [ ] `pytest` green for unit + integration suites defined in §11

---

## 10. Boundaries for builders & agents

### Always

- Read this `spec.md` before changing architecture
- Prefer extend evaluate contract over inventing new “plug products”
- Run cheap deterministic checks before verifier LLM
- Keep org agent LLM calls in the agent; TrustMesh uses its own verifier credentials
- Bind evidence to entity ids for high-risk tools
- Cap verification loops
- Redact secrets before persistence
- Update Trust Card / audit on every evaluate decision

### Ask first

- Changing route enum or checkpoint names
- Adding dependencies
- Making proxy mode the default attach story
- Expanding Sailesh D/E-state beyond Action Firewall
- Schema / DB migrations
- Changing calibration method in a breaking way

### Never

- Require customer production LLM API keys as the primary design
- Let high confidence bypass hard policy on irreversible tools
- Treat HTTP 2xx alone as “decision correct + execution committed” on irreversible tools
- Present simulated RNG baselines as the official A/B proof
- Commit `.env` / API keys
- Remove failing tests to “go green” without fixing or explicitly waiving in review
- Rename canonical routes without a team decision

---

## 11. Tech stack, structure, commands

### 11.1 Stack

| Layer | Choice |
|---|---|
| Service | Python 3.11+, FastAPI, Pydantic v2, httpx |
| Verifier relay | Gemini and/or Groq OpenAI-compatible (TrustMesh-owned keys) |
| Policies | YAML |
| Persistence (PoC) | SQLite or in-memory + optional Postgres/Supabase |
| Demo agent | Python ReAct / LangGraph |
| Dashboard (optional polish) | React (Trust Cards, tickets) |
| Tests | pytest, pytest-asyncio |

### 11.2 Target package layout

```text
trustmesh/
  main.py                 # FastAPI app
  api/
    evaluate.py           # POST /v1/evaluate
    tickets.py
    health.py
  contracts/              # request/response models
  scoring/
    ambiguity.py          # fast path
    policy.py
    uncertainty.py        # semantic entropy
    evidence.py           # bidirectional NLI
    confidence.py         # fusion + calibration + route
    verification.py       # CoVe + read-only tools
    propagation.py        # inherit/propagate helpers
  firewall/               # optional irreversible tool gate
  adapters/               # Agent Integration Hooks
    http_client.py
    langgraph_middleware.py
    openai_agents.py
  demo_agents/
  policies/
  eval/                   # honest A/B harness
  tests/
docs/
spec.md                   # this file
```

> Note: Existing repo code may still reflect an older proxy-first layout. **New work follows this spec**; migrate or wrap old modules rather than silently keeping the old product story.

### 11.3 Commands

```bash
# Dev
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn trustmesh.main:app --reload --port 8080

# Health
curl http://localhost:8080/health

# Tests
pytest tests/ -q

# Demo agent (example env — agent keeps its own LLM key)
set ORG_OPENAI_API_KEY=...
set TRUSTMESH_URL=http://localhost:8080
python -m demo_agents.baseline_react_agent "What is your return window for electronics?"

# Eval (must be honest runner — see success criteria)
python -m eval.run_benchmark
```

### 11.4 Code style (example)

```python
async def evaluate(req: EvaluateRequest) -> EvaluateResponse:
    forced = policy.fast_path(req)
    if forced is not None:
        return build_response(route=forced, signals=..., why_unsure=...)

    signals = await scoring.collect(req, run_costly=should_run_costly(req))
    conf, route = confidence.fuse_and_route(signals, req.risk_tier)
    if route == Route.VERIFY:
        outcome = await verification.run_bounded(req, max_steps=2)
        signals, conf, route = confidence.rescore(outcome)
    return build_response(
        confidence=conf,
        signals=signals,
        route=route,
        propagated_uncertainty=propagation.next_value(signals),
    )
```

Naming: `snake_case` functions/modules, `PascalCase` models, explicit `Route` / `Checkpoint` enums.

---

## 12. Build stages (implementation order)

| Stage | Deliverable | Exit check |
|---|---|---|
| **A — Contract** | Pydantic models for evaluate req/res; OpenAPI; glossary frozen | Contract review by team |
| **B — Fast path** | Ambiguity + policy + evidence presence + routes clarify/escalate | Unit tests without network |
| **C — Service shell** | FastAPI `/v1/evaluate` + health + in-memory session/evidence | curl four checkpoints |
| **D — Hook + demo agent** | HTTP client + one agent wired at after_model + before_tool | Scenario 3 & 4 work |
| **E — Costly scoring** | Semantic entropy + bidirectional NLI behind risk gate | Scenario 2 improves vs fast-only |
| **F — Verify loop** | Read-only tools + Factored CoVe ≤ 2 | Recovery metric > 0 on bait cases |
| **G — Propagation** | inherited/propagated fields affect fusion | Unit test: clean step after shaky step stays cautious |
| **H — Tickets + Trust Card** | escalate tickets + resolve + card persistence | Scenario 4 human path |
| **I — Optional Action Firewall** | high-risk execute path + optional D/E checks | Cannot bypass from agent |
| **J — Honest eval + demo polish** | Real A/B + scenarios 1–5 | Success criteria §9 |

---

## 13. Testing strategy

| Level | What | Where |
|---|---|---|
| Unit | Ambiguity, policy, fusion thresholds, propagation math, entropy edge cases (agree → 0, disagree → high) | `tests/unit/` |
| Contract | Evaluate schema + checkpoint matrix | `tests/contract/` |
| Integration | Agent hook → service → blocked refund | `tests/integration/` |
| Eval harness | Same cases with/without TrustMesh; no RNG baseline theater | `eval/` |
| Manual | Live demo script scenarios 1–5 | before presenting |

**Coverage expectation (PoC):** all fast-path branches + before_tool deny + propagation unit tests mandatory.

---

## 14. Security & ops notes

- Redact Authorization / API keys from audit payloads
- Prefer deploying TrustMesh in customer VPC for sensitive prompts
- Verifier keys are TrustMesh service secrets — rotate separately from org agent keys
- Choose fail mode per risk: irreversible tools lean **fail-closed**; low-risk Q&A may be fail-open
- Rate-limit evaluate; bound K and max_tokens on verifier calls

---

## 15. Relationship to older artifacts

| Artifact | Status vs this spec |
|---|---|
| Challenge statement (Trust-Aware Agents) | **Authoritative problem** |
| `docs/01`–`06` confidence-mesh docs | Historical; engines useful; proxy-first packaging superseded by this spec |
| Existing `trustmesh/` proxy + plugs code | Reference / migrate; do not treat as product truth |
| Sailesh proposal + frozen technical spec (D/E ERP) | Reference for irreversible-tool discipline only |
| Team chat decisions (hooks, propagation, no key-hostage) | Encoded in this file |

If older docs conflict with `spec.md`, **`spec.md` wins** until the team revises it.

---

## 16. Open questions (team must answer)

1. PoC persistence: SQLite only vs Supabase?
2. Demo framework: hand-rolled ReAct vs LangGraph first?
3. Default fail mode for verify-path outages?
4. Do we ship Action Firewall in the first demo week or stage I later?
5. Which verifier model is default for NLI (name + fallback)?

---

## 17. One-paragraph summary (shareable)

TrustMesh is a Confidence Evaluation Service that an existing agent calls at before/after model and before/after tool checkpoints; it returns a calibrated score, an explanation, and a route (answer, verify, clarify, handoff, escalate), carrying uncertainty forward across steps so fragile early decisions cannot be laundered into confident later actions, while the organization keeps its own agent LLM and TrustMesh only uses its own verifier model for optional meaning-level checks—enforced by the agent hook and, for irreversible tools, an optional Action Firewall.

---

*End of spec. Revise via PR; do not silently fork architecture in code.*
