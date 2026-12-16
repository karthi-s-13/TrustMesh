> **Historical.** Superseded by [../spec.md](../spec.md) (Confidence Evaluation Service). Plug 1/2/3 packaging is not the product.

# 04 â€” Development Phases & Team Split

This roadmap breaks the build into **5 incremental phases** so the system works end-to-end early and avoids last-minute integration surprises.

---

## Phase 1: Foundation, Relay & Zero-Code Plugs
**Goal:** Unmodified baseline FinTech agent runs through TrustMesh Proxy + Tool Gate with Supabase logging.
* **Deliverables:**
  * FastAPI skeleton + Supabase client + tables (`audit_certificates`, `trust_memory`, `escalation_tickets`).
  * **Gemini + Groq Relay Router** (`router.py`) with `n=1` enforcement, `logprobs` stripping, and `429` failover.
  * **Plug 1 (`/v1/chat/completions`)** with `stream=True` buffering and session correlation.
  * **Plug 2 (`/tools/{name}`)** wrapping mock FinTech tools (`get_order`, `search_policy`, `refund_payment`, `cancel_order`, `issue_credit`).
  * **Mode B Observer (`/telemetry`) & Ticket Resolver (`/tickets/{id}/resolve`)** wired to Supabase.
  * **Audit Engine v1:** Canonical JSON + SHA-256 hash chain persisted to Supabase.
* **Definition of Done:** Baseline ReAct agent answers a query and runs `get_order` via `OPENAI_BASE_URL=http://localhost:8080/v1` with **0 lines changed in the agent**.

---

## Phase 2: Sensing & Scoring Engines
**Goal:** Produce real, explainable multi-signal confidence scores on every turn.
* **Deliverables:**
  * **Uncertainty Engine:** Async parallel $K=3$ sampling + batched API semantic clustering + Discrete Shannon Entropy $H[C \mid x]$ + input ambiguity detector.
  * **Evidence Analyzer:** Atomic claim extraction + **1-call batched Bidirectional NLI** ($s_{\text{fwd}}, s_{\text{rev}}$, contradiction) against session tool outputs.
  * **Confidence Engine v1:** Logistic risk fusion $R_t \rightarrow c_t^{\text{raw}}$ (using `config.py` starter defaults) + human-readable `why_unsure[]` array.
* **Definition of Done:** Every request emits a populated `TrustCard` showing distinct scores for consistency, evidence grounding, contradiction, and ambiguity.

---

## Phase 3: Control, Verification, Policy & Trust Memory
**Goal:** TrustMesh actively routes decisionsâ€”verifying, clarifying, handing off, or escalating.
* **Deliverables:**
  * **Risk & Policy Engine (`fintech_policies.yaml`):** Progent deterministic preconditions (e.g., `$100` refund cap without verified `get_order`) + contextual injection/safety checks.
  * **Verification Planner:** CRAG tri-state gating + Factored CoVe + forced read-only tool verification (`max_verify_steps <= 2`).
  * **Async Human Escalation:** Creates `PENDING` ticket in Supabase `escalation_tickets`, returns `ESCALATED_PENDING_HUMAN` immediately, and executes/rejects via `POST /tickets/{id}/resolve`.
  * **Specialist Handoff Route:** Routes cross-border/fraud disputes to `specialist_billing_agent.py` via Plug 3 / router.
  * **Trust Memory:** Time-decaying `Beta(alpha, beta)` priors in Supabase + Reflexion notes on human overrides.
* **Definition of Done:** All 6 canonical routing outcomes (`ALLOW`, `ALLOW_WITH_CAVEAT`, `REQUIRE_VERIFICATION`, `ASK_CLARIFICATION`, `HANDOFF_SPECIALIST`, `ESCALATE_HUMAN`) execute automatically.

---

## Phase 4: Calibration & Benchmark Evaluation (Deliverable 4)
**Goal:** Calibrate confidence scores statistically and prove improvement over a traditional agent.
* **Deliverables:**
  * Curate `eval/dataset_fintech.json` (100 cases across 5 buckets) split **50% Calibration (50 cases) / 50% Held-Out Test (50 cases)**.
  * Run `calibrate.py` to fit **Platt Scaling** + **Conformal Risk Control (CRC)** threshold $\tau$ and record ECE.
  * Run `run_benchmark.py` comparing **Traditional Agent (Direct)** vs. **Traditional Agent + TrustMesh**.
  * Store metrics & per-case outcomes in Supabase `eval_runs`.
* **Definition of Done:** Reproducible comparison table/charts proving lower hallucinations, fewer failed risky actions, and bounded unnecessary escalations.

---

## Phase 5: React Dashboard & Live Demo Polish (Deliverable 5)
**Goal:** Clean visual UI for live demonstration and stage readiness.
* **Deliverables:**
  * **React Live Playground:** Side-by-side view (**Direct Baseline Agent** vs. **Agent + TrustMesh**).
  * **Explainable Trust Card Panel:** Confidence gauge, signal bars (`SE`, `Evidence`, `Contradiction`, `Prior`), and `"Why Unsure"` bullets.
  * **Supabase Realtime Escalation Queue:** Live popup for `PENDING` tickets with **Approve & Execute** / **Reject** buttons.
  * **Evaluation Dashboard Tab:** Visualizes Deliverable 4 metrics + Audit Hash Chain integrity verifier button (`Verify Chain`).
* **Definition of Done:** Full 5-scenario dry run completed smoothly with backup recordings/cached fallbacks ready.

---

## Suggested Team Role Split (3â€“4 Members)

| Role | Primary Ownership |
| :--- | :--- |
| **Member 1 â€” Proxy, Relay & Policy Lead** | FastAPI plugs (1, 2, 3), Gemini/Groq relay, Progent YAML policy engine, mock FinTech tools & baseline agent. |
| **Member 2 â€” Confidence & Verification ML Lead** | Discrete SE, batched API Bidirectional NLI, Logistic Fusion, CRAG + Factored CoVe, Calibration & `run_benchmark.py`. |
| **Member 3 â€” Supabase, Audit & Trust Memory Lead** | Supabase schema, SHA-256 hash-chained Audit Engine, Beta Trust Memory, Reflexion updates, unit/integration tests. |
| **Member 4 â€” React Dashboard & Demo Lead** | React UI (Side-by-side Playground, Trust Card, Realtime Human Approval Queue, Eval Charts) + Demo Playbook rehearsal. |

