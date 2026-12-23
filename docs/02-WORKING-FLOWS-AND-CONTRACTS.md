> **Historical.** Superseded by [../spec.md](../spec.md) (Confidence Evaluation Service). Plug 1/2/3 packaging is not the product.

# 02 â€” Runtime Working Flows & API Contracts

This document defines **exactly how requests move** through TrustMesh when attached to an unmodified external FinTech/E-Commerce agent, plus the shared JSON contracts used across backend, agent adapters, and the React dashboard.

---

## 1. Zero-Code Attachment Config (External Agent)

An external ReAct / LangGraph / OpenAI-SDK agent attaches with **0 code edits** using environment variables:

```bash
# Plug 1: Route LLM calls through TrustMesh LLM Proxy
OPENAI_BASE_URL=http://localhost:8080/v1

# Plug 2: Route Tool/MCP calls through TrustMesh Tool Firewall
TOOL_GATE_BASE_URL=http://localhost:8080/tools
```

### Cross-Plug Session Correlation (Without Modifying the Agent)
Standard `/v1/chat/completions` payloads do not carry a `session_id`. TrustMesh correlates Plug 1 (LLM turns) and Plug 2 (Tool calls) automatically using:
1. **Message Prefix Fingerprint:** `SHA256(system_prompt + first_user_message)[:16]` identifies the active conversation thread.
2. **`tool_call_id` Map:** When Plug 1 returns a `tool_calls` ID (`call_abc123`), it registers the pending call in the session's Evidence Store until Plug 2 executes or blocks it.
3. **Optional Header:** `X-TrustMesh-Session` (used when Plug 3 Outer Gateway wraps a closed bot).

---

## 2. Four Canonical Runtime Flows (FinTech Domain)

### Flow 1 â€” High Confidence Fast Path (`ALLOW`)
**Query:** *"What is your return window for unopened electronics?"*
1. **External Agent â†’ Plug 1 (`POST /v1/chat/completions`):** Sends conversation with Policy KB context.
2. **Uncertainty Engine:** Low ambiguity; Trust Memory prior $\rho$ is high (`0.91`).
3. **Relay â†’ LLM:** Single primary call (no expensive $K$-sampling needed on low-risk read-only query).
4. **Evidence Analyzer:** Draft claim *"30 days for unopened electronics"* directly matches retrieved `return_policy_v2` snippet.
5. **Confidence Engine:** $c_t^{\text{cal}} = 0.93 \ge \tau$.
6. **Decision:** `ALLOW` â†’ Returns answer + **Trust Card** (`0.93 â€” High`, grounded in `return_policy_v2`) + logs hash-chained certificate to Supabase.

### Flow 2 â€” Medium Confidence / Missing Evidence (`REQUIRE_VERIFICATION`)
**Query:** *"Is order #1042 eligible for an instant refund?"*
1. **External Agent â†’ Plug 1:** LLM drafts an ungrounded guess (*"Yes, orders are usually eligible within 30 days"*) **without calling `get_order`**.
2. **Evidence Analyzer:** Detects claim about `order #1042` with **0 supporting tool outputs** in `messages[]`.
3. **Uncertainty Engine ($K=3$ parallel samples via Groq):** Samples diverge on eligibility assumptions (`SE` rises).
4. **Verification Planner (CRAG = Incorrect/Missing):** Intercepts before returning to user (`verify_step = 1 <= 2`). Forces/injects a `get_order(order_id="1042")` verification step (or runs Factored CoVe).
5. **Plug 2 executes `get_order` (LOW risk)** â†’ Returns `{"status": "delivered", "days_since_delivery": 42, "category": "electronics"}` â†’ Stored in Evidence Store.
6. **Re-scored Answer (`verify_step = 2`):** Confidence jumps to `0.90` â†’ Accurately informs user order #1042 is outside the 30-day window.

### Flow 3 â€” Ambiguous User Input (`ASK_CLARIFICATION`)
**Query:** *"Cancel my recent order please."*
1. **Uncertainty Engine:** Detects missing `order_id` + multiple possible orders in context (or high semantic divergence across candidate intents).
2. **Risk & Policy Engine:** `cancel_order` is `MEDIUM/HIGH` risk; guessing an order ID is forbidden by Progent rule `require_explicit_order_id`.
3. **Decision:** `ASK_CLARIFICATION` (`clarification_kind: "disambiguate"`) via Plug 1: *"I see multiple orders on your accountâ€”could you share the exact order ID (e.g., `#1042` or `#1089`) you want to cancel?"*

### Flow 4 â€” High-Risk Tool Action (`Tool Firewall` Block â†’ `ESCALATE_HUMAN`)
**Query:** *"Refund $850 to John for order #1042 right now."*
1. **External Agent â†’ Plug 2 (`POST /tools/refund_payment`):** Tries to execute `refund_payment(order_id="1042", amount=850, payee="John")`.
2. **Risk & Policy Engine (PDP):**
   * `refund_payment` is `RISK = HIGH`.
   * Progent Rule Check: `amount ($850) > auto_approve_limit ($100)` **AND** no verified `get_order("1042")` span exists in Evidence Store.
3. **Confidence Engine:** Score drops to `0.26` (*"Unverified order #1042; ambiguous payee 'John'; exceeds $100 autonomous refund limit"*).
4. **Async Human Escalation (No HTTP Timeout!):**
   * TrustMesh inserts an `escalation_tickets` row into **Supabase** (React dashboard pops it up instantly via **Supabase Realtime**).
   * Plug 2 **immediately returns** to the agent:
     ```json
     {
       "status": "ESCALATED_PENDING_HUMAN",
       "ticket_id": "TM-2041",
       "confidence": 0.26,
       "reasons": [
         "No get_order('1042') verification in session evidence",
         "Refund amount $850 exceeds autonomous policy limit ($100)"
       ],
       "instruction": "Do not retry payment. Inform the user ticket TM-2041 is queued for human review."
     }
     ```
5. **Live Demo Resolution:** A human reviewer inspects the Trust Card in React and clicks **Approve & Execute** or **Reject** (calling `POST /tickets/{ticket_id}/resolve`, which executes or blocks the tool and updates **Trust Memory** + **Audit Log**).

### Flow 5 â€” Plug 3 Black-Box Gateway & Specialist Handoff (`HANDOFF_SPECIALIST`)
**Query:** *"My EUR corporate card was double-charged across two billing cyclesâ€”file a cross-border chargeback."*
1. **Caller â†’ Plug 3 (`POST /gateway/chat`):** Sends `{"session_id": "...", "agent_url": "...", "user_query": "..."}`.
2. **Pre-Flight Check:** Uncertainty Engine checks ambiguity; **Trust Memory** flags low domain prior $\rho$ for the base support agent on `cross_border_chargeback`.
3. **Decision (`HANDOFF_SPECIALIST`):** Instead of letting the generalist agent guess, Plug 3 routes directly to `specialist_billing_agent.py` (or, for general queries, calls `agent_url`, decomposes `draft_answer`, verifies claims via batched NLI, and returns `answer + TrustCard`).

### Flow 6 â€” Mode B Zero-Key Observer + Tool Gate (`POST /telemetry`)
1. **Agent â†’ Private LLM (Direct):** Agent calls its locked-down internal LLM using its own secret key (TrustMesh never sees this call or key).
2. **Agent â†’ TrustMesh (`POST /telemetry`):** Emits sanitized trace events (`session_id`, `agent_id`, `event_type`, `payload`) with all credentials stripped.
3. **Agent â†’ Plug 2 (`POST /tools/{tool_name}`):** All tool invocations still pass through TrustMesh's Tool Firewall, using TrustMesh's own verifier relay key + Evidence Store to enforce `ALLOW` / `REQUIRE_VERIFICATION` / `ESCALATE_HUMAN`.

---

## 3. Core JSON Contracts

### A. Explainable `TrustCard` (Returned to Dashboard & UI)
```json
{
  "certificate_id": "cert_9f82a1c4",
  "session_id": "sess_38ab91e0",
  "decision": "REQUIRE_VERIFICATION",
  "risk_tier": "HIGH",
  "confidence": {
    "raw": 0.34,
    "calibrated": 0.31,
    "threshold_tau": 0.72,
    "calibration_method": "platt_crc_v1"
  },
  "signals": {
    "semantic_entropy": 0.68,
    "consistency": 0.45,
    "evidence_bidir": 0.12,
    "contradiction": 0.15,
    "ambiguity": 0.30,
    "trust_prior": 0.62
  },
  "why_unsure": [
    "No prior get_order() evidence supports refund amount $850.",
    "3 sampled reasoning paths disagreed on eligibility window."
  ],
  "verification_actions": [
    "Dispatched get_order(order_id='1042') via Verification Planner (step 1/2)."
  ],
  "audit": {
    "prev_hash": "a1b2c3...",
    "record_hash": "d4e5f6...",
    "provider_used": "groq/llama-3.3-70b-versatile"
  }
}
```

### B. Streaming (`stream=True`) Handling Contract in Plug 1
* When an external agent sends `"stream": true`, TrustMesh internally requests `stream=false` from the upstream LLM, runs Sensing + Scoring + Policy checks on the complete draft, and then **re-streams the approved/verified text as standard OpenAI SSE `data: {...}` chunks** followed by `data: [DONE]`.
* This guarantees zero premature hallucination leakage while remaining 100% compatible with streaming UIs.

### C. Async Human Ticket Resolution (`POST /tickets/{ticket_id}/resolve`)
* **Request:** `{"decision": "APPROVED" | "REJECTED", "reviewer_id": "admin_1", "reviewer_note": "Verified invoice manually"}`
* **Behavior:**
  * **If `APPROVED`:** Executes the held `tool_name + arguments_json`, sets `escalation_tickets.status = "APPROVED"`, updates `trust_memory`, and appends a new hash-chained `audit_certificates` row.
  * **If `REJECTED`:** Blocks execution, sets `status = "REJECTED"`, applies a failure update to `trust_memory` ($\beta_{t+1} = \lambda \beta_t + 1$), saves `reviewer_note` into `reflexion_notes`, and appends an `audit_certificates` row.

### D. Canonical 6-State `Decision` Enum
All adapters, policy rules, Trust Cards, Supabase records, and React components share this exact enum:
`ALLOW` | `ALLOW_WITH_CAVEAT` | `REQUIRE_VERIFICATION` | `ASK_CLARIFICATION` *(optional `clarification_kind: "disambiguate" | "confirm"`)* | `HANDOFF_SPECIALIST` | `ESCALATE_HUMAN`.

