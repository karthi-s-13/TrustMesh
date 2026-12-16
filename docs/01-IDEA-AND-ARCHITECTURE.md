> **Historical.** Superseded by [../spec.md](../spec.md) (Confidence Evaluation Service). Plug 1/2/3 packaging is not the product.

# 01 â€” Idea & System Architecture (Deliverable 1)

## 1. Problem Statement Alignment

Language models reason fluently but lack calibrated self-doubt: they present ungrounded guesses with the same confident tone as verified facts. **TrustMesh** solves this as an **independent, closed-loop Trust Plane** that estimates explainable confidence across an agent's answers, reasoning, and planned tool callsâ€”and routes decisions accordingly:

* **High Confidence + Low Risk** â†’ Answer / execute immediately with an Explainable Trust Card.
* **Medium Confidence / Missing Evidence** â†’ Verify autonomously (search KB, run read-only tool, Factored CoVe).
* **Ambiguity Detected** â†’ Ask the user a specific clarifying question.
* **Domain / Capability Gap** â†’ Hand over to a Specialist Agent.
* **Low Confidence + High Risk (or Unresolved Verification)** â†’ Escalate to a Human with a complete decision dossier.

---

## 2. Universal Zero-Code Integration ("AI Service Mesh")

TrustMesh attaches to existing agents without altering their codebase via three boundary plugs:

| Plug | Attachment Method | Visibility & Control |
| :--- | :--- | :--- |
| **Plug 1: LLM Proxy** | Set `OPENAI_BASE_URL=http://localhost:8080/v1` | Intercepts prompts, reasoning, planned `tool_calls`, and draft answers; supports $K$-sampling and response steering. |
| **Plug 2: Tool / MCP Firewall** | Point MCP / tool API URLs to TrustMesh | Intercepts every tool call (`get_order`, `refund_payment`, `issue_credit`) before execution; logs read-only evidence and blocks/escalates risky writes. |
| **Plug 3: Outer Black-Box Gateway** | Route user traffic `User â†’ TrustMesh â†’ Agent` | Pre-flight ambiguity checks + post-flight claim verification for closed SaaS bots where Plug 1/2 cannot attach. |

---

## 3. Three-Layer Architecture (7 Core Modules)

```text
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚                 PLUG LAYER: LLM Proxy | Tool/MCP Firewall | Gateway          â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                        â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚ 1. SENSING & SCORING LAYER                                                   â”‚
â”‚  â”œâ”€â”€ Uncertainty Engine: Discrete Semantic Entropy (SE) + RÂ²C Perturbation   â”‚
â”‚  â”œâ”€â”€ Evidence Analyzer : Atomic Claims (FActScore) + Batched API Bidir NLI   â”‚
â”‚  â””â”€â”€ Confidence Engine : Logistic Fusion + Platt Scaling + Conformal (CRC)   â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                        â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚ 2. CONTROL & ADAPTATION LAYER                                                â”‚
â”‚  â”œâ”€â”€ Verification Planner: CRAG Tri-State + Factored CoVe (max_steps <= 2)   â”‚
â”‚  â”œâ”€â”€ Risk & Policy Engine: PAP/PDP/PEP (Progent Rules + Contextual Policy)   â”‚
â”‚  â””â”€â”€ Trust Memory        : Time-Decaying Bayesian Beta + Reflexion Memory    â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                                        â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚ 3. ASSURANCE LAYER                                                           â”‚
â”‚  â””â”€â”€ Decision & Audit Engine: Proof-Carrying Certificates + SHA-256 Chain    â”‚
â”‚      (Persisted in Supabase + OpenTelemetry GenAI semantic conventions)      â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
```

---

## 4. Module-by-Module Technical Design

### Layer 1: Sensing & Scoring

#### 1. Uncertainty Engine
* **Algorithm:** **Discrete Semantic Entropy (SE)** for single-step outputs, extended with **Reasoning-Path Perturbation ($R^2C$)** for multi-step tool/RAG workflows.
* **How it works:**
  1. Triggered selectively (on medium/high-risk turns or missing evidence) to keep latency and API usage lean.
  2. Sample $K = 3$ candidate outputs via parallel async calls (`asyncio.gather`â€”since Groq requires `n=1` and Gemini OpenAI-compat does not reliably support `n > 1`).
  3. Cluster semantically equivalent outputs using our fast batched API bidirectional equivalence check (e.g., `"Refund eligible"` and `"Order qualifies for a full refund"` merge into cluster $c$).
  4. Compute Shannon entropy over meaning clusters:
     $$H[C \mid x] = -\sum_{c} p(c \mid x) \log p(c \mid x)$$
* **Why:** Does not require token `logprobs` (which Groq and Gemini OpenAI-compat do not expose) or model hidden states, making it universally compatible with black-box APIs and Mode B.

#### 2. Evidence Analyzer
* **Algorithm:** **Atomic Claim Decomposition (FActScore)** + **Batched API Bidirectional NLI Scoring**.
* **How it works:**
  1. Decompose the agent's draft answer or tool arguments into atomic claims $\{a_1, \dots, a_l\}$ (e.g., *"Order #1042 status is delivered"*, *"Order total is $850"*).
  2. Score all claims against session tool/RAG evidence $r$ in **one batched structured JSON call** to a fast verifier model (Groq fast tier with Gemini Flash fallback), avoiding $l \times r$ sequential API calls.
  3. Compute bidirectional support to prevent over-generalization hallucinations:
     $$s_{\text{bidir}} = \alpha \cdot s_{\text{rev}}(r, c) + (1 - \alpha) \cdot s_{\text{fwd}}(c, r)$$
     where $s_{\text{fwd}}$ measures **Relevance** and $s_{\text{rev}}$ measures **Strict Coverage**, while tracking explicit **Contradiction** probability separately.

#### 3. Confidence Engine
* **Algorithm:** **Multi-Signal Logistic Fusion + Platt Scaling + Conformal Risk Control (CRC)**.
* **How it works:**
  1. Fuse normalized signals into scalar risk $R_t$:
     $$R_t = w_1 (1 - \text{Consistency}_t) + w_2 \text{Contradiction}_t + w_3 (1 - \text{Evidence}_t) + w_4 \text{Ambiguity}_t - w_5 \text{TrustPrior}_t$$
     $$c_t^{\text{raw}} = \sigma(-R_t) = \frac{1}{1 + e^{R_t}}$$
  2. Calibrate $c_t^{\text{raw}} \rightarrow c_t^{\text{cal}}$ using **Platt Scaling** fitted on a labeled calibration split (upgradable to sliding-window Isotonic Regression as verified outcomes grow), tracked via **Expected Calibration Error (ECE)**.
  3. Apply **Conformal Risk Control (CRC)** on the calibration split to select cutoff $\tau$ bounding false-acceptance risk at target $\alpha$ (e.g., $\alpha = 0.10$).
  4. Emit human-readable penalty reasons for the **Explainable Trust Card**.

---

### Layer 2: Control & Adaptation

#### 4. Verification Planner
* **Algorithm:** **CRAG (Corrective RAG) Tri-State Gating + Factored Chain-of-Verification (CoVe)**.
* **How it works:**
  1. Classify evidence sufficiency into **Correct**, **Ambiguous**, or **Incorrect**.
  2. **Incorrect / Missing Evidence:** Rewrite query or inject a mandatory read-only verification tool step (e.g., requiring `get_order` / `search_policy` before `refund_payment`).
  3. **Ambiguous:** Strip noisy context and either run a targeted supplemental lookup or route to **Clarify with User**.
  4. **Factored CoVe:** Generate verification sub-questions from unverified draft claims and answer each in a **clean, factored prompt** (without the original draft answer, preventing sycophancy/anchoring bias).
  5. **Hard Loop Guard:** `max_verify_steps <= 2`. Unresolved uncertainty routes straight to Specialist Handoff or Human Escalation.

#### 5. Risk & Policy Engine
* **Algorithm:** **PAP / PDP / PEP Architecture** combining **Progent-style deterministic privilege rules** with **ShieldAgent-style contextual policy checks**.
* **How it works:**
  * **PAP (Policy Administration):** Versioned YAML/JSON policies stored in repo & synced to Supabase.
  * **PDP (Policy Decision Point):**
    * *Layer 1 â€” Deterministic Lock (Progent):* Hard preconditions on tools, dollar limits, and required prior evidence nodes (e.g., `refund_payment` > `$100` requires verified `get_order` + `check_refund_eligibility` in session).
    * *Layer 2 â€” Contextual Safety:* Evaluates multi-turn trajectory rules (e.g., prompt-injection / account-takeover signals).
  * **PEP (Policy Enforcement Point):** Enforces 6 canonical decision obligations: `ALLOW`, `ALLOW_WITH_CAVEAT`, `REQUIRE_VERIFICATION`, `ASK_CLARIFICATION`, `HANDOFF_SPECIALIST`, or `ESCALATE_HUMAN`.

#### 6. Trust Memory
* **Algorithm:** **Time-Decaying Bayesian Beta Reputation + Confidence-Gated Updates + Reflexion Memory**.
* **How it works:**
  * Maintains $\text{Beta}(\alpha_d, \beta_d)$ per `(agent_id, tool_name, domain)` tuple in Supabase:
    $$\alpha_{t+1} = \lambda \alpha_t + s_t, \qquad \beta_{t+1} = \lambda \beta_t + (1 - s_t), \qquad \rho = \frac{\alpha}{\alpha + \beta}$$
  * High Beta variance on new/untested tools flags cold-start caution.
  * Self-evaluated updates are weighted by calibrated confidence so uncertain judgments ($c_t \approx 0.5$) cause near-zero drift.
  * Human overrides/rejections store short **Reflexion** lessons retrieved on future similar tasks.

---

### Layer 3: Assurance & Security

#### 7. Decision & Audit Engine
* **Algorithm:** **Proof-Carrying Decision Certificates (RFC 8785 canonical JSON)** persisted in a **SHA-256 Hash-Chained Append-Only Log** aligned with **OpenTelemetry GenAI (`gen_ai.*`)**.
* **How it works:**
  * Every gate decision produces a certificate storing `policy_id`, `provider/model`, decomposed scores (`SE`, `evidence`, `contradiction`, `trust_prior`, `calibrated_confidence`), `decision`, `reasons`, and SHA-256 hashes of redacted payloads:
    $$H_n = \text{SHA256}(H_{n-1} \parallel \text{CanonicalJSON}(\text{Record}_n))$$
  * Stored in Supabase Postgres with batch Merkle root support for tamper detection.

#### Enterprise Key Security Modes
* **Mode A â€” Zero-Trust Sidecar + Stateless Header Pass-Through:** TrustMesh runs inside the customer's VPC/host. Incoming `Authorization` keys pass through in RAM only and are **redacted before audit logging** (with optional KMS/Vault key injection).
* **Mode B â€” Zero-Key Observer + Tool Gate:** When LLM traffic cannot be proxied (e.g., private Azure OpenAI), the agent calls its own LLM directly while TrustMesh connects via **Plug 2 (Tool Gate) + Sanitized Telemetry** using its own verification relay key.

