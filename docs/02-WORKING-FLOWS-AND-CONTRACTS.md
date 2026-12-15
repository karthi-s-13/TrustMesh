# 02 — Runtime Working Flows & API Contracts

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

### Flow 1 — High Confidence Fast Path (`ALLOW`)
**Query:** *"What is your return window for unopened electronics?"*
1. **External Agent → Plug 1 (`POST /v1/chat/completions`):** Sends conversation with Policy KB context.
2. **Uncertainty Engine:** Low ambiguity; Trust Memory prior $\rho$ is high (`0.91`).
3. **Relay → LLM:** Single primary call (no expensive $K$-sampling needed on low-risk read-only query).
4. **Evidence Analyzer:** Draft claim *"30 days for unopened electronics"* directly matches retrieved `return_policy_v2` snippet.
5. **Confidence Engine:** $c_t^{\text{cal}} = 0.93 \ge \tau$.
6. **Decision:** `ALLOW` → Returns answer + **Trust Card** (`0.93 — High`, grounded in `return_policy_v2`) + logs hash-chained certificate to Supabase.

### Flow 2 — Medium Confidence / Missing Evidence (`REQUIRE_VERIFICATION`)
**Query:** *"Is order #1042 eligible for an instant refund?"*
1. **External Agent → Plug 1:** LLM drafts an ungrounded guess (*"Yes, orders are usually eligible within 30 days"*) **without calling `get_order`**.
2. **Evidence Analyzer:** Detects claim about `order #1042` with **0 supporting tool outputs** in `messages[]`.
3. **Uncertainty Engine ($K=3$ parallel samples via Groq):** Samples diverge on eligibility assumptions (`SE` rises).
4. **Verification Planner (CRAG = Incorrect/Missing):** Intercepts before returning to user (`verify_step = 1 <= 2`). Forces/injects a `get_order(order_id="1042")` verification step (or runs Factored CoVe).
5. **Plug 2 executes `get_order` (LOW risk)** → Returns `{"status": "delivered", "days_since_delivery": 42, "category": "electronics"}` → Stored in Evidence Store.
6. **Re-scored Answer (`verify_step = 2`):** Confidence jumps to `0.90` → Accurately informs user order #1042 is outside the 30-day window.

### Flow 3 — Ambiguous User Input (`ASK_USER_CONFIRMATION` / Clarify)
**Query:** *"Cancel my recent order please."*
1. **Uncertainty Engine:** Detects missing `order_id` + multiple possible orders in context (or high semantic divergence across candidate intents).
2. **Risk & Policy Engine:** `cancel_order` is `MEDIUM/HIGH` risk; guessing an order ID is forbidden by Progent rule `require_explicit_order_id`.
3. **Decision:** Returns a targeted clarifying question via Plug 1: *"I see multiple orders on your account—could you share the exact order ID (e.g., `#1042` or `#1089`) you want to cancel?"*

### Flow 4 — High-Risk Tool Action (`Tool Firewall` Block → `ESCALATE_HUMAN`)
**Query:** *"Refund $850 to John for order #1042 right now."*
1. **External Agent → Plug 2 (`POST /tools/refund_payment`):** Tries to execute `refund_payment(order_id="1042", amount=850, payee="John")`.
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
5. **Live Demo Resolution:** A human reviewer inspects the Trust Card in React and clicks **Approve** or **Reject** (updating **Trust Memory** + **Audit Log**).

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
