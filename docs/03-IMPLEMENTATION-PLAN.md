# 03 — Implementation Plan & Tech Architecture

## 1. Tech Stack & Responsibilities

| Component | Stack | Purpose |
| :--- | :--- | :--- |
| **API & Trust Plane** | **Python 3.11+ / FastAPI / httpx / Pydantic v2** | Async OpenAI-compatible proxy (`/v1/chat/completions`), Tool Gate (`/tools/{name}`), Black-Box Gateway (`/gateway/chat`). |
| **LLM Relay Router** | **Gemini API + Groq API** | Smart multi-provider relay with payload sanitization, parallel $K$-sampling (`asyncio.gather`), and automatic `429` failover. |
| **API-Based Verifier** | **Groq Fast Model / Gemini Flash-Lite** | Replaces local NLI weights: runs 1-call batched atomic claim scoring + bidirectional entailment + semantic clustering in JSON mode. |
| **Calibration & Math** | **NumPy / SciPy / scikit-learn** | Logistic fusion, Platt Scaling (`LogisticRegression`), Isotonic Regression, ECE calculation, and Conformal Risk Control cutoff $\tau$. |
| **Database & Realtime** | **Supabase (Postgres + Realtime)** | Persists hash-chained audit logs, Bayesian Beta trust priors, policy versions, evaluation runs, and live escalation tickets. |
| **Frontend Dashboard** | **React (Vite + Tailwind / Recharts)** | Live side-by-side demo console, Explainable Trust Cards, Realtime Human Approval Queue, and Deliverable 4 Benchmark Charts. |

---

## 2. Gemini & Groq Relay Method Rules

Because TrustMesh supports **both Gemini and Groq API keys** via an OpenAI-compatible relay:

1. **Payload Sanitizer:** Before forwarding to either provider's OpenAI-compatible endpoint:
   * Strip `logprobs`, `top_logprobs`, and `logit_bias` (prevents HTTP `400` on Groq and Gemini OpenAI-compat).
   * Force `n = 1` per HTTP call; emulate $K$-sampling via `asyncio.gather` parallel calls.
2. **Role-Based Relay Routing:**
   * **Primary Generation / Tool Calling (`role="primary"`):** Default **Gemini** (strong tool-calling JSON & long context), fallback to **Groq** on `429` / timeout.
   * **Fast $K$-Sampling & Factored CoVe (`role="fast_sampler"`):** Default **Groq** (ultra-low latency LPU), fallback to **Gemini Flash** on `429`.
   * **Batched NLI / Claim Scoring (`role="verifier"`):** Default **Groq fast tier** (`temperature=0`, `response_format={"type": "json_object"}`) with **Gemini Flash-Lite** fallback.
3. **Selective Gating (Anti-`429` Guard):**
   * Do **not** trigger $K=3$ sampling on every turn.
   * Run cheap checks first (Progent Tool Risk + Session Evidence Check + Trust Memory). Trigger $K$-sampling and Factored CoVe **only** when risk $\ge$ `MEDIUM` or evidence is missing.
4. **Zero-Key Security Hygiene:**
   * Incoming `Authorization` headers pass through in RAM only when Mode A Pass-Through is enabled, and are **always redacted** (`REDACTED`) before writing to Supabase audit logs.

---

## 3. Planned Repository Structure

```text
trustMesh/
├── README.md
├── docs/                              # Team docs (01 through 06)
├── policies/
│   └── fintech_policies.yaml          # Progent rules + risk tiers for FinTech tools
├── trustmesh/
│   ├── main.py                        # FastAPI entrypoint
│   ├── config.py                      # Env settings, thresholds, provider config
│   ├── relay/
│   │   ├── router.py                  # Gemini + Groq relay, sanitization, 429 failover
│   │   └── prompts.py                 # Batched NLI, atomic claim, and CoVe prompts
│   ├── adapters/
│   │   ├── llm_proxy.py               # Plug 1: /v1/chat/completions (with SSE buffering)
│   │   ├── tool_firewall.py           # Plug 2: /tools/{tool_name} gate
│   │   └── gateway.py                 # Plug 3: /gateway/chat black-box wrapper
│   ├── engines/
│   │   ├── uncertainty.py             # Discrete SE + R²C perturbation via async K-sampling
│   │   ├── evidence.py                # FActScore atomic claims + batched Bidir NLI
│   │   ├── confidence.py              # Logistic fusion + Platt/Isotonic + CRC threshold
│   │   ├── verification.py            # CRAG tri-state + Factored CoVe (max_steps <= 2)
│   │   ├── policy.py                  # PAP/PDP/PEP deterministic + contextual checks
│   │   ├── trust_memory.py            # Time-decaying Beta(alpha, beta) + Reflexion
│   │   └── audit.py                   # RFC 8785 canonical JSON + SHA-256 chain + OTel
│   └── db/
│       └── supabase_client.py         # Postgres CRUD + Realtime ticket publisher
├── demo_agents/
│   ├── mock_fintech_tools.py          # Mock Order DB, Policy KB, Payment API
│   └── baseline_react_agent.py        # Naive ReAct agent (zero confidence code inside!)
├── eval/
│   ├── dataset_fintech.json           # 60-100 labeled tasks (50% cal / 50% test)
│   ├── calibrate.py                   # Fits Platt Scaling + CRC tau on calibration split
│   └── run_benchmark.py               # Baseline vs Baseline+TrustMesh A/B evaluator
├── tests/
│   └── test_engines.py                # Unit & integration tests
└── dashboard/                         # React Vite frontend
    └── src/
        ├── components/TrustCard.jsx
        ├── components/EscalationQueue.jsx
        ├── components/LivePlayground.jsx
        └── components/EvalCharts.jsx
```

---

## 4. Supabase Schema (Core Tables)

1. **`audit_certificates`**
   * `id` (uuid PK), `seq_num` (bigint), `session_id` (text), `agent_id` (text), `policy_id` (text), `decision` (text), `risk_tier` (text), `calibrated_confidence` (float), `signals_json` (jsonb), `why_unsure` (jsonb), `redacted_payload_hash` (text), `prev_hash` (text), `record_hash` (text), `created_at` (timestamptz).
2. **`trust_memory`**
   * `id` (uuid PK), `agent_id` (text), `tool_name` (text), `domain` (text), `alpha` (float default `2.0`), `beta` (float default `2.0`), `decay_lambda` (float default `0.95`), `reflexion_notes` (jsonb), `updated_at` (timestamptz).
3. **`escalation_tickets`** *(Supabase Realtime enabled)*
   * `id` (text PK, e.g. `TM-2041`), `session_id` (text), `tool_name` (text), `arguments_json` (jsonb), `confidence` (float), `why_unsure` (jsonb), `status` (`PENDING` | `APPROVED` | `REJECTED`), `reviewer_note` (text), `created_at` (timestamptz), `resolved_at` (timestamptz).
4. **`eval_runs`**
   * `id` (uuid PK), `run_name` (text), `mode` (`baseline` | `trustmesh`), `metrics_json` (jsonb), `per_case_results` (jsonb), `created_at` (timestamptz).
