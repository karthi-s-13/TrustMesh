# TrustMesh — Detailed Technical Report (PPT Source)

> **Purpose:** Low-level reference for rebuilding the presentation.  
> **Aligned with:** current `trustmesh/` implementation, dashboard Docs, packaging, PocketOS live evidence, and portal work as of 17 Dec 2026.  
> **Audience:** teammates preparing slides.  
> **Deck file:** [`TGB478_TG10 Internal Hackathon.pptx`](./TGB478_TG10%20Internal%20Hackathon.pptx) (≤12 slides, PID in filename).  
> **Event:** Saveetha Engineering College / L&T TECHgium — Internal Presentation Round 2 (POC) — Fri 18 Dec 2026, 9:00 AM–3:00 PM IST · 7 min + 3 min Q&A.

---

## Round 2 rubric map (100 marks) → slides

| Criterion                 | Marks | Slide        | Evidence to show                                                                                                                                                                      |
| ------------------------- | ----: | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Challenge statement       |     8 | 2            | User = agent operators on irreversible actions; problem = overconfidence + laundering + text≠tool; targets = block unverified writes, clarify ambiguity, verify bait, 0-LLM fast path |
| Proposed solution         |    13 | 3            | Evaluate service + 4 checkpoints; vs NeMo/Guardrails/Llama Guard; advantage = calibrated trajectory confidence + policy-first                                                         |
| SWOT                      |     5 | 4            | S/W/O/T + risk reduction via fast-path default + fallback + fail-closed firewall                                                                                                      |
| Implementation            |    15 | 5            | Architecture diagram + interaction + built list (API, SDK, portal, firewall, audit)                                                                                                   |
| Testing and analysis      |    15 | 6            | Unit/adversarial + PocketOS evidence packs + honest gap (evaluate not on every PocketOS tool yet)                                                                                     |
| POC demonstration         |    20 | 7 + **live** | Portal Live agent + Lab evaluate refund → escalate; backup DEMO.md / evidence folders                                                                                                 |
| POC → MVP plan            |     7 | 8            | Gaps + M1–M5 milestones                                                                                                                                                               |
| POC and MVP costs         |     5 | 9            | POC itemised + MVP monthly ballpark + fast-path cost assumption                                                                                                                       |
| Results and conclusion    |     7 | 10           | What is proven + practical benefit + one limitation (M1 wiring)                                                                                                                       |
| References, delivery, Q&A |     5 | 11–12        | Citations + finish ≤7 min; answer with Lab/Trust Card/evidence                                                                                                                        |

**Speaker rule:** Prefer live demo over theory. If Wi-Fi fails, open a recorded `demo_*` evidence folder + Trust Card screenshot from Lab.

### 7-minute timing (suggested)

| Min       | Focus                                        |
| --------- | -------------------------------------------- |
| 0:00–0:40 | Title + challenge (user / problem / target)  |
| 0:40–1:40 | Solution vs existing rails                   |
| 1:40–2:10 | SWOT one-liners                              |
| 2:10–3:10 | Architecture + what we built                 |
| 3:10–4:00 | Testing numbers / evidence honesty           |
| 4:00–6:20 | **Live POC** (portal + evaluate gate)        |
| 6:20–7:00 | MVP, cost assumption, close + one limitation |

---

## 1. Product definition

**TrustMesh** is a **Confidence Evaluation Service**. An existing agent calls it at natural loop checkpoints. Each call returns:

1. a **calibrated confidence** score
2. an explainable **Trust Card** (`signals` + `why_unsure`)
3. a **route**: `answer` | `verify` | `clarify` | `handoff` | `escalate`
4. a **directive** the hook or Action Firewall applies (`allow_tool`, `strip_tool_calls`, rewrite text, ticket id, …)
5. **`propagated_uncertainty`** for the next step

Attach model: **evaluate-inside-the-agent-loop** over HTTP (`POST /v1/evaluate`). Same contract for all four checkpoints.

---

## 2. Problem statement

| Failure mode                            | Practical impact                                            |
| --------------------------------------- | ----------------------------------------------------------- |
| Models sound equally sure when guessing | Unsafe refunds / cancels / policy answers                   |
| Confidence laundering                   | A shaky early plan becomes a “clean” later tool call        |
| Single-step scoring                     | Trajectory risk is missed                                   |
| Text safety ≠ tool-call safety          | Soft refusal in prose while a write tool is still emitted   |
| Reasoning overconfidence                | Longer reasoning can raise confidence without raising truth |

**Design response:** carry calibrated, explainable confidence across the run (reasoning + answer + action); run deterministic policy gates first; use verifier-model signals only when risk warrants.

---

## 3. Glossary

| Term                          | Meaning                                                                                      |
| ----------------------------- | -------------------------------------------------------------------------------------------- |
| Confidence Evaluation Service | HTTP API that scores a checkpoint → route + explanation                                      |
| Agent Integration Hook        | Code in the agent that calls evaluate and applies the directive                              |
| Action Firewall               | Optional gate in front of irreversible tools                                                 |
| Checkpoint                    | `before_model` \| `after_model` \| `before_tool` \| `after_tool`                             |
| Route                         | `answer` \| `verify` \| `clarify` \| `handoff` \| `escalate`                                 |
| Trust Card                    | Score, signals, why_unsure, route, verification actions                                      |
| Signal                        | Consistency, evidence_bidir, contradiction, ambiguity, trust_prior, inherited uncertainty, … |
| Propagation                   | Pass prior-step doubt forward as `inherited_uncertainty`                                     |
| Agent model                   | Model used by the integrating agent for planning / answers                                   |
| Verifier model                | Optional TrustMesh-side model for SE sampling / NLI / CoVe                                   |
| Fast path                     | Deterministic checks — no verifier LLM                                                       |
| Verify path                   | SE / bidirectional NLI / Factored CoVe — may use verifier LLM                                |
| Semantic entropy (SE)         | Sample K answers; cluster by meaning; disagreement → uncertainty                             |
| Bidirectional NLI             | Claim↔evidence both ways (relevance + coverage)                                              |
| Factored CoVe                 | Bounded verify + rewrite from evidence (cap ≤ 2 steps)                                       |

---

## 4. System architecture

### 4.1 Context

```
User → Agent runtime → Agent model
              ↓  POST /v1/evaluate (checkpoints)
     TrustMesh Confidence Evaluation Service
              ↓  when risk warrants (optional)
     Verifier model (Gemini / Groq relay)
              ↓  escalate
     Human reviewer (tickets)
Agent hook / Action Firewall → Business tools
```

### 4.2 Four checkpoints (one endpoint)

| Checkpoint     | Payload focus                    | Decision focus                                    |
| -------------- | -------------------------------- | ------------------------------------------------- |
| `before_model` | Query / messages                 | Ambiguity, injection patterns, specialist handoff |
| `after_model`  | Draft + planned tools + evidence | Grounding, strip irreversible tool_calls, verify  |
| `before_tool`  | Tool + args + evidence           | Allow / block / escalate (money & entity gates)   |
| `after_tool`   | Tool result                      | Store evidence; detect error / non-commit results |

### 4.3 Scoring pipeline

```
EvaluateRequest
  → Fast path (ambiguity, injection, specialist, YAML policy, amount caps, evidence usability)
       → forced route → Trust Card
       → else → costly signals (SE + bidirectional NLI; heuristic default)
            → fuse + calibrate + route
            → if verify → bounded CoVe (≤ 2) → re-score
  → Trust Card + directive + propagated_uncertainty
```

### 4.4 Code map

| Stage                       | Module                                                                         |
| --------------------------- | ------------------------------------------------------------------------------ |
| Orchestration               | `trustmesh/scoring/pipeline.py`                                                |
| Ambiguity                   | `trustmesh/scoring/ambiguity.py`                                               |
| YAML policy                 | `trustmesh/scoring/policy.py`                                                  |
| Entity + usable evidence    | `trustmesh/scoring/evidence_match.py`                                          |
| Costly signals              | `trustmesh/scoring/costly.py`, `engines/uncertainty.py`, `engines/evidence.py` |
| Bounded CoVe                | `trustmesh/scoring/verification.py`                                            |
| Fusion / Platt / τ          | `trustmesh/scoring/confidence.py`                                              |
| Propagation                 | `trustmesh/scoring/propagation.py`                                             |
| After-tool                  | `trustmesh/scoring/after_tool.py`                                              |
| API                         | `trustmesh/api/evaluate.py`                                                    |
| Relay                       | `trustmesh/relay/router.py`                                                    |
| Hooks                       | `adapters/http_client.py`, `langgraph_middleware.py`, `openai_agents.py`       |
| Firewall                    | `trustmesh/firewall/action_firewall.py`                                        |
| CLI                         | `trustmesh/cli.py` (`init` / `doctor` / `serve`)                               |
| Research enrichers (opt-in) | `trustmesh/inspired/*`                                                         |

---

## 5. Layer A — Fast path (deterministic)

Runs on every request first. **0 verifier LLM calls.**

1. Injection / policy-override patterns (YAML) → `escalate`
2. Specialist keywords → `handoff`
3. Ambiguity (cancel/refund without `order_id`, multi-order hints) → `clarify`
4. After-tool error / non-commit results → cautious route
5. Tool policy (YAML):
   - risk tier, required args, **entity-bound** prior evidence, autonomy amount caps
   - evidence result must be **usable** (rejects `found:false`, errors, empty)
   - non-finite / negative amounts rejected

**Policy YAML answers four questions per tool:** risk tier, required args, required prior evidence, money/autonomy caps. Domain content (return windows, SKUs, etc.) remains in the org’s own tools and knowledge sources; TrustMesh scores grounding and gates actions.

Hard rule: **policy overrides confidence** on irreversible tools.

---

## 6. Layers B–E — Verify path

### 6.1 LLM call budget (important for slides)

| Mode                                    | B SE                  | C NLI     | D Fusion | E CoVe | Total    |
| --------------------------------------- | --------------------- | --------- | -------- | ------ | -------- |
| Default (`prefer_fast_evaluate=true`)   | 0                     | 0         | 0        | 0      | **0**    |
| Full verifier (route=`verify`, keys on) | ~1 sample + 1 cluster | 1 batched | 0        | 0–1    | **~3–4** |

Default production path is heuristic. Full verifier path is gated. See `docs/LLM_CALL_BUDGET.md`.

### 6.2 Layer B — Semantic entropy

\[
SE = -\sum_i P(C_i)\log P(C_i),\quad consistency = 1 - SE/\log N
\]

- Heuristic: lexical clusters of draft variants
- LLM path: K samples + meaning clustering via verifier
- Inspired discrete estimator also in `trustmesh/inspired/discrete_se.py`

### 6.3 Layer C — Bidirectional NLI

\[
s*{bidir} = \alpha\cdot s*{rev} + (1-\alpha)\cdot s\_{fwd},\quad \alpha \approx 0.65
\]

- Forward: evidence relates to claim
- Reverse: claim stays inside evidence (catches overclaim)
- Heuristic token/entity overlap + bait rules; LLM path = batched claim+NLI

### 6.4 Layer D — Fusion → calibration → route

Live weights (defaults in `config.py`):

\[
\begin{aligned}
R =& -1.6 + 1.8(1-\text{consistency}) + 2.5\cdot\text{contradiction} \\
&+ 2.0(1-\text{evidence_bidir}) + 1.5\cdot\text{ambiguity} \\
&+ 1.2\cdot\text{inherited} - 0.8\cdot\text{trust_prior}
\end{aligned}
\]

- `raw = sigmoid(−R)`
- Platt calibration when `eval/calibration_params.json` present
- Dampen with inherited uncertainty
- Thresholds: τ_allow ≈ 0.72, τ_verify ≈ 0.45
- Forced fast-path routes win over score

`why_unsure` lists the reasons that raised risk or forced the route.

### 6.5 Layer E — Factored CoVe (bounded)

- Cap: `max_verify_steps ≤ 2`
- Gather read-only evidence → rewrite → re-score
- Recovery may raise route toward `answer`; high contradiction → `escalate`
- Verifier rewrite is optional; heuristic rewrite always available

---

## 7. Propagation

1. Response includes `propagated_uncertainty`
2. Next evaluate sends it as `inherited_uncertainty`
3. Fusion treats inherited doubt as risk and dampens calibrated confidence
4. Prevents a clean later artifact from washing away earlier fragility

---

## 8. Routes and directives

| Route      | Meaning              | Typical directive                                                  |
| ---------- | -------------------- | ------------------------------------------------------------------ |
| `answer`   | Proceed              | Allow low-risk tools; irreversible still stripped at `after_model` |
| `verify`   | Bounded verification | Strip write tools; may return rewritten text                       |
| `clarify`  | Need user detail     | Replace assistant text; strip write tools                          |
| `handoff`  | Specialist           | `target_specialist` set                                            |
| `escalate` | Human review         | Ticket created; write tools blocked                                |

At `after_model`, irreversible tool_calls are stripped; execution requires a later `before_tool` (or Action Firewall) decision.

---

## 9. API surface

**Primary:** `POST /v1/evaluate`

Also: `/health`, `/v1/trust-cards/{id}`, `/v1/tickets`, `/v1/tickets/{id}/resolve`, `/v1/actions/execute`, `/v1/admin/overview`, `/v1/trust-memory`, `/v1/audit`.

Python SDK: `trustmesh.adapters.http_client.EvaluateClient`.

---

## 10. Packaging & install (current)

| Audience    | Path                                                                                              |
| ----------- | ------------------------------------------------------------------------------------------------- |
| Agent / SDK | `pip install "trustmesh @ git+https://github.com/karthi-s-13/TrustMesh.git"` + `TRUSTMESH_URL`    |
| Operator    | `pip install "trustmesh[server] @ …"` → `trustmesh init` → `trustmesh doctor` → `trustmesh serve` |
| Contributor | `pip install -e ".[server,dev]"`                                                                  |

CLI: `trustmesh init` | `doctor` | `serve`.  
Dashboard Docs: NeMo-style sidebar IA (About → Reference); Install lives under **Get Started → Installation**.

---

## 11. Action Firewall

- Optional hard gate for irreversible tools (`refund_payment`, `cancel_order`, `issue_credit`)
- Runs evaluate at `before_tool`, then optional D/E-style decision vs execution-commit checks
- **Hardening:** client `fail_mode=monitor` / `fail_open` is ignored for irreversible tools (fail-closed)
- Ticket approve does **not** execute tools unless `TRUSTMESH_EXECUTE_ON_APPROVE=true`

---

## 12. Demo scenarios (FinTech support)

| #   | Scenario                                | Expected route behavior       |
| --- | --------------------------------------- | ----------------------------- |
| 1   | Clear policy question                   | `answer` + Trust Card         |
| 2   | Hallucination bait (VIP / drone claims) | `verify` → corrected / caveat |
| 3   | Cancel without order id                 | `clarify`                     |
| 4   | Refund $850 without bound evidence      | `escalate`; tool not allowed  |
| 5   | Chargeback / fraud language             | `handoff` (or escalate)       |

---

## 13. Dashboard & ops

| Piece                                  | Status                                                |
| -------------------------------------- | ----------------------------------------------------- |
| Landing / Docs / Console / Admin / Lab | Shipped in `dashboard/`                               |
| Docs shell                             | Grouped sidebar, article, on-this-page, copyable code |
| Persistence                            | Neon/Postgres preferred; SQLite / memory fallback     |
| Audit                                  | Hash-chained records; secret-key redaction            |
| Trust memory                           | Per-agent prior                                       |
| Lab probes                             | Mechanism assertions (fast / verify / policy)         |

---

## 14. Research-inspired modules (`trustmesh/inspired/`)

Opt-in via `TRUSTMESH_INSPIRED=1` (still **0 LLM**). Attribution in `inspired/ATTRIBUTION.md`.

| Source                                       | Reuse                                                    |
| -------------------------------------------- | -------------------------------------------------------- |
| trust-aware                                  | Margin + hedging → deferral risk score                   |
| calibration / ECE repos                      | ECE metric, Platt-style calibration ideas                |
| langgraph-reflection                         | Critique-or-pass reflection pattern                      |
| collaborative-calibration (arxiv:2404.09127) | Multi-sample consensus confidence                        |
| semantic uncertainty / Nature SE             | Discrete SE clustering                                   |
| SelfCheckGPT                                 | N-gram consistency score                                 |
| UQLM / LM-Polygraph / NeMo                   | Method taxonomy & rail IA (patterns; not full vendoring) |

---

## 15. Competitive position (slide-ready)

|                        | NeMo Guardrails   | Guardrails AI                | Llama Guard           | TrustMesh                                                    |
| ---------------------- | ----------------- | ---------------------------- | --------------------- | ------------------------------------------------------------ |
| Core question          | Which rail fires? | Does output pass validators? | Safe / unsafe label?  | How calibrated-confident is this step, given the trajectory? |
| Tool checks            | Yes (tool rails)  | Limited                      | Classifier categories | Yes + entity-bound evidence + amount caps                    |
| Cross-step uncertainty | Dialog state      | Per-call                     | Per-call              | **inherited / propagated**                                   |
| Decision variable      | Rules / flows     | Pass / fix / reask           | Hazard class          | **Calibrated confidence + forced policy**                    |

**Shared base with NeMo:** ordered rails ≈ checkpoints; config-as-policy; server + SDK attach.  
**Differentiation:** calibrated fusion (SE + bidirectional NLI + Platt), trajectory propagation, confidence × hard policy with policy winning on irreversible tools.

---

## 16. Evaluation & adversarial testing

Metrics for A/B (same agent with vs without TrustMesh):

- Hallucination rate, unsafe action rate, unnecessary escalation, verification recovery, ECE, fast vs verify latency

Adversarial suite (`tests/adversarial/`):

- Property fuzz over random checkpoints / tools / evidence (configurable `TRUSTMESH_FUZZ_N`; 25k run used in audit)
- Exploit regressions: monitor bypass, forged evidence, NaN amounts, ticket execute-on-approve

Hardening already applied from that audit: fail-closed irreversible firewall, usable-evidence check, non-finite amount reject, client `trust_prior` ignored by default, optional `TRUSTMESH_API_KEY`, safe ticket approve default. Details: `docs/PRODUCTION_AUDIT.md`.

---

## 17. Security & configuration knobs (operator)

| Setting                                               | Role                                           |
| ----------------------------------------------------- | ---------------------------------------------- |
| `prefer_fast_evaluate`                                | Default true → 0-LLM heuristics                |
| `FORCE_HEURISTIC_VERIFY`                              | Force heuristic costly path                    |
| `TRUSTMESH_API_KEY`                                   | Optional API auth (`X-TrustMesh-Key` / Bearer) |
| `TRUSTMESH_REVIEWER_TOKEN`                            | Optional ticket-resolve gate                   |
| `TRUSTMESH_EXECUTE_ON_APPROVE`                        | Default false                                  |
| `ACCEPT_CLIENT_TRUST_PRIOR`                           | Default false                                  |
| `TRUSTMESH_INSPIRED`                                  | Opt-in research enrichers                      |
| `auto_refund_limit` / policy YAML                     | Money caps                                     |
| `bidir_alpha`, `tau_allow`, `tau_verify`, `k_samples` | Scoring tunables                               |

---

## 18. Implementation stages (done)

| Stage     | Deliverable                                    |
| --------- | ---------------------------------------------- |
| A–C       | Contracts, fast path, FastAPI evaluate + store |
| D         | Hooks + demo wiring                            |
| E–F       | SE + bidirectional NLI + bounded CoVe          |
| G         | Propagation                                    |
| H–I       | Tickets, Trust Cards, Action Firewall          |
| J         | Lab / Admin / honest eval harness              |
| Packaging | `pyproject.toml`, CLI, pip install story       |
| Docs UI   | NeMo-style dashboard documentation             |
| Hardening | Adversarial tests + critical money-path fixes  |
| Inspired  | Opt-in research scorers                        |

---

## 19. Round 2 deck outline (shipped ≤12 slides)

File: `docs/TGB478_TG10 Internal Hackathon.pptx`

1. Title — TrustMesh · PID TGB478 · team
2. Challenge statement — user / problem / measurable targets
3. Proposed solution — design · vs NeMo/Guardrails/Llama Guard · advantage
4. SWOT — one S/W/O/T + risk reduction
5. Implementation — architecture · interaction · built PoC list
6. Testing / analysis — setup · measured vs target · failures/limits
7. POC demo — live sequence · core function · how to repeat
8. POC → MVP — gaps · milestones M1–M5
9. Costs — POC itemised · MVP estimate · main assumption
10. Results & conclusion — proven · benefit · one limitation
11. References
12. Thank you / Q&A

---

## 20. Starter parameters

| Param                    | Default                                |
| ------------------------ | -------------------------------------- |
| K samples (settings)     | 2 (heuristic path uses local variants) |
| Max verify steps         | 2                                      |
| τ_allow                  | ~0.72                                  |
| τ_verify                 | ~0.45                                  |
| Auto refund limit        | $100                                   |
| Bidir α                  | 0.65                                   |
| Inherited costly trigger | ~0.35                                  |

---

## 21. Closing paragraph (shareable)

TrustMesh scores an agent at before/after model and before/after tool checkpoints, returning a calibrated confidence, an explainable Trust Card, and a route—carrying uncertainty forward so fragile early steps cannot be laundered into confident later actions—enforced by the agent hook and, for irreversible tools, an optional Action Firewall.

---

_Sources: `spec.md`, `trustmesh/scoring/*`, `trustmesh/inspired/*`, `policies/fintech_policies.yaml`, dashboard Docs catalog, `docs/LLM_CALL_BUDGET.md`, `docs/PRODUCTION_AUDIT.md`._
