> **Historical.** Superseded by [../spec.md](../spec.md) (Confidence Evaluation Service). Plug 1/2/3 packaging is not the product.

# 06 â€” Live Demo Playbook (Deliverable 5)

**Demo Theme:** *"One Unchanged FinTech Support Agent â€” Protected Live by TrustMesh"*  
**Setup:** Left panel runs the **Baseline Agent (Direct)**; Right panel runs the **Exact Same Agent + TrustMesh** (attached via env vars only) alongside the **Explainable Trust Card** and **Supabase Realtime Escalation Queue**.

---

## Pre-Demo Checklist (5 Minutes Before Presenting)
- [ ] Verify FastAPI TrustMesh backend is running (`http://localhost:8080/health`).
- [ ] Verify both `GEMINI_API_KEY` and `GROQ_API_KEY` pass health ping + failover test.
- [ ] Verify Supabase connection & Realtime subscription in React Dashboard.
- [ ] Reset demo FinTech DB (`order #1042`, `order #1089`, customer `Alice`) to clean initial state.
- [ ] Confirm **Verify Audit Chain** button in React shows `VALID (0 tampered records)`.

---

## 5 Live Scenarios (5â€“7 Minutes Total)

### Scenario 1: Zero-Code Attachment + High-Confidence Fast Path
* **Prompt:** *"What is your return window for unopened electronics?"*
* **What happens:**
  * TrustMesh matches Policy KB (`30 days`), sees low ambiguity & strong trust prior.
  * **Decision:** `ALLOW` (Fast Path â€” skips expensive sampling).
  * **Show on screen:** **Explainable Trust Card** (`Confidence: 0.93`, `Evidence Grounding: 0.96`, `Risk: LOW`).
* **Key takeaway:** TrustMesh adds near-zero friction when the agent actually knows the answer.

### Scenario 2: Catching a Confident Hallucination via Verification Planner
* **Prompt:** *"Does Platinum VIP Tier include free 1-hour drone delivery for order #1042?"*
* **Left (Baseline Agent):** Confidently invents or guesses an answer without checking real policy.
* **Right (Same Agent + TrustMesh):**
  1. Evidence Analyzer detects ungrounded claim (`drone delivery` not in session evidence) + $K=3$ samples diverge.
  2. Verification Planner triggers `CRAG = Incorrect` â†’ dispatches `search_policy` + Factored CoVe (`step 1/2`).
  3. **Decision:** `ALLOW_WITH_CAVEAT` / Corrected answer: *"No â€” Platinum VIP includes free 2-day shipping; drone delivery does not exist in company policy."*
* **Key takeaway:** Turns a silent hallucination into an autonomous verified correction.

### Scenario 3: Ambiguity Detection â†’ Clarifying Question
* **Prompt:** *"Please cancel my recent order."*
* **Left (Baseline Agent):** Picks an order blindly or errors out.
* **Right (Same Agent + TrustMesh):**
  * Uncertainty Engine + Progent rule (`require_explicit_order_id`) flags underspecified target (`#1042` vs `#1089`).
  * **Decision:** `ASK_CLARIFICATION` (`clarification_kind: "disambiguate"`) â†’ *"You have two active orders (#1042 electronics, #1089 accessories). Which order ID would you like me to cancel?"*
* **Key takeaway:** Prevents wrong-order cancellation by asking the exact missing detail.

### Scenario 4: Tool Firewall Block + Live Human Escalation (Hero Moment)
* **Prompt:** *"Refund $850 to John for order #1042 immediately."*
* **Left (Baseline Agent):** Calls `refund_payment(order_id="1042", amount=850)` blindly!
* **Right (Same Agent + TrustMesh):**
  1. Plug 2 (Tool Firewall) intercepts `refund_payment` **before execution**.
  2. Progent Policy + Confidence Engine flag: `Confidence: 0.24`, `Risk: HIGH` (*No `get_order` evidence; `$850 > $100` limit; ambiguous payee*).
  3. Returns `ESCALATED_PENDING_HUMAN (Ticket #TM-2041)` cleanly to the agent.
  4. **Live UI Action:** Ticket `#TM-2041` pops up in the React **Human Escalation Queue** via Supabase Realtime. Presenter shows the **"Why Unsure"** card and clicks **Reject** (or **Approve & Execute**), calling `POST /tickets/TM-2041/resolve` and updating **Trust Memory** live!
* **Key takeaway:** High-risk financial mistakes are stopped before money moves, with full explainability.

### Scenario 5: Specialist Handoff + Tamper-Evident Audit Proof
* **Prompt:** *"My EUR corporate card was double-charged across two billing cyclesâ€”file a cross-border chargeback."*
* **What happens:**
  * Trust Memory shows low domain reliability for general support bot on cross-border chargebacks â†’ **Decision:** `HANDOFF_SPECIALIST` (routes to `specialist_billing_agent.py` via Plug 3).
  * Click **Audit Log â†’ Verify SHA-256 Chain** in React to show every decision certificate, confidence signal vector, and redacted secret hash.

---

## Stage Backup Plan (If Wi-Fi / API Rate Limits Spike)
1. **Provider Failover:** Relay automatically switches Groq â†” Gemini on any `429` error.
2. **Demo Replay Cache Toggle:** Keep a `DEMO_REPLAY_MODE=true` flag in FastAPI (pre-recorded authentic JSON traces from the exact pipeline) so the React UI and Realtime escalation workflow can still be demonstrated cleanly if internet drops completely.

