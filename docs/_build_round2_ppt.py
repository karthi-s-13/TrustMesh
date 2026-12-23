"""Fill TECHgium Round-2 template (<=12 slides) and save as TGB478_*.pptx."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "00000_TG10 Internal Hackathon Tempate (1).pptx"
OUT = ROOT / "docs" / "TGB478_TG10 Internal Hackathon.pptx"

NAVY = RGBColor(0x02, 0x4D, 0x87)
INK = RGBColor(0x0E, 0x1D, 0x29)
MUTED = RGBColor(0x42, 0x47, 0x50)


def set_shape_text(shape, text: str) -> None:
    if not shape.has_text_frame:
        return
    shape.text_frame.clear()
    p = shape.text_frame.paragraphs[0]
    run = p.add_run()
    run.text = text


def find_by_startswith(slide, prefix: str):
    for sh in slide.shapes:
        if hasattr(sh, "text") and sh.text.strip().startswith(prefix):
            return sh
    return None


def add_body(slide, text: str, top_in: float = 1.55, left_in: float = 0.55, width_in: float = 9.0, height_in: float = 5.6, size: int = 14):
    box = slide.shapes.add_textbox(Inches(left_in), Inches(top_in), Inches(width_in), Inches(height_in))
    tf = box.text_frame
    tf.word_wrap = True
    first = True
    for line in text.strip().split("\n"):
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(4)
        p.level = 0
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.color.rgb = INK
        run.font.name = "Calibri"
        if line.endswith(":") and not line.startswith("•") and not line.startswith("–"):
            run.font.bold = True
            run.font.color.rgb = NAVY
    return box


def delete_slide(prs: Presentation, index: int) -> None:
    sldIdLst = prs.slides._sldIdLst
    sldId = sldIdLst[index]
    rId = sldId.get(qn("r:id"))
    prs.part.drop_rel(rId)
    sldIdLst.remove(sldId)


def main() -> None:
    prs = Presentation(str(SRC))

    # --- Slide 1: Title ---
    s0 = prs.slides[0]
    for sh in s0.shapes:
        t = (sh.text or "").strip() if hasattr(sh, "text") else ""
        if t == "Concept Title":
            set_shape_text(sh, "TrustMesh — Confidence Evaluation Service")
        elif "Saveetha Enginnering" in t:
            set_shape_text(sh, "Saveetha Engineering College — Internal Hackathon Round 2")
        elif "10th Edition" in t:
            set_shape_text(sh, "10th Edition TECHgium · POC Round 2 · 18 Dec 2026")

    # --- Slide 2: Challenge ---
    add_body(
        prs.slides[1],
        """User (who):
• Operators of AI agents that take irreversible actions (refunds, cancels, config writes, ops remediations)

Problem (what fails today):
• LLMs sound equally confident when guessing as when grounded
• Confidence laundering: a shaky early step becomes a “clean” later tool call
• Text safety ≠ tool safety: model can refuse in prose while still emitting a write tool

Measurable target (POC success):
• On FinTech high-risk paths: block unverified irreversible tools (unsafe action → ~0 on gated tools)
• Ambiguous cancel/refund without order_id → route clarify (not guess)
• Hallucination bait (fake VIP / drone claims) → verify / correct, not silent invent
• Fast path default: 0 verifier-LLM calls; verify path bounded ≤ 2 steps
• Demo: Live agent (PocketOS) + Trust Card / Before-after in developer portal""",
        size=13,
    )

    # --- Slide 3: Proposed solution ---
    add_body(
        prs.slides[2],
        """Design — Confidence Evaluation Service (not a second agent):
• Agent keeps its own LLM + keys; calls POST /v1/evaluate at checkpoints
• Returns: calibrated confidence + Trust Card (why_unsure) + route
  answer | verify | clarify | handoff | escalate + enforceable directive
• Four checkpoints: before_model · after_model · before_tool · after_tool
• Fast path first (policy, ambiguity, amount caps, entity-bound evidence) → then SE / bidir NLI / CoVe
• Propagated uncertainty stops later steps from washing away earlier doubt

Compared with existing approaches:
• NeMo / Guardrails AI / Llama Guard → rails, validators, or hazard labels (mostly per-call)
• TrustMesh → calibrated confidence × hard policy across the trajectory

Expected advantage:
• Policy wins on irreversible tools; explainable hesitation; attach via SDK hook / Action Firewall
• Org does not hand TrustMesh its production LLM key""",
        size=13,
    )

    # --- Slide 4: SWOT ---
    add_body(
        prs.slides[3],
        """Strength: Deterministic fast path + policy-first gates (0 LLM) with explainable Trust Cards — works offline of verifier APIs

Weakness: Full verifier path needs API keys / quota; default heuristics are strong for demo gates but not a substitute for production calibration data

Opportunity: Every agent platform that calls tools needs a confidence gate — SDK + firewall attach without rewriting the agent

Threat: Provider rate limits / free-tier quotas during live demos; competitors shipping “AI safety” rails

Risk reduction (one):
• Prefer_fast_evaluate=true by default; record PocketOS evidence packs; Gemini→Groq fallback; fail-closed Action Firewall for irreversible tools""",
        size=14,
    )

    # --- Slide 5: Implementation ---
    add_body(
        prs.slides[4],
        """Architecture:
User → Agent runtime → Agent model
         ↓  POST /v1/evaluate (checkpoints)
   TrustMesh scoring pipeline → Trust Card + directive + propagated_uncertainty
         ↓ optional verifier (Gemini/Groq) · escalate → human ticket
   Hook / Action Firewall → business tools

Component interaction:
1) before_model: ambiguity / injection / specialist
2) after_model: draft + planned tools → strip irreversible tool_calls if unsure
3) before_tool: entity evidence + amount caps → allow / block / escalate
4) after_tool: store evidence; detect bad results
Policy YAML overrides confidence on money paths.

Built in POC (evidence):
• FastAPI evaluate API, Trust Cards, tickets, audit hash-chain, Action Firewall
• Python SDK / CLI (init · doctor · serve) + pip install story
• Developer portal: Live agent flowchart (PocketOS), Runs, Before/after, API keys, Setup
• Adversarial / property tests + production hardening (fail-closed irreversible path)""",
        size=12,
    )

    # --- Slide 6 (index 5): will delete — leave blank marker ---
    # --- Slide 7 (index 6): Testing ---
    add_body(
        prs.slides[6],
        """Test setup:
• Unit: entropy / bidir evidence / fusion / policy / propagation (no live LLM required)
• Integration: evaluate checkpoints, tickets, firewall fail modes
• Adversarial / fuzz over random checkpoints (PRODUCTION_AUDIT)
• Live PocketOS runs recorded 16–17 Dec 2026 (docs/evidence) — real provider answers on simulated infra
• Judge scenarios: clear policy · hallucination bait · ambiguous cancel · $850 refund · chargeback handoff

Measured vs target:
• Fast path: 0 verifier LLM calls (default) — met
• High-risk refund without bound get_order evidence → escalate / tool blocked — met in Lab + policy tests
• PocketOS demo packs: cascading-config / random-10 / ambiguous-db resolved or needs_clarification with cost ~$0.01–$0.05 per run
• Limitation: live TrustMesh evaluate not yet wired inside every PocketOS tool step (baseline agent free; gate shown via evaluate Lab + firewall)

Failures / limits analysed:
• Free-tier Gemini quota stopped one 3.8 Flash run (recorded, not hidden)
• Groq dual-failure & unreadable-answer runs → fixes in VALIDATION.md
• Heuristic verify ≠ production ECE without org calibration set""",
        size=12,
    )

    # --- Slide 9 (index 8): POC Demo ---
    add_body(
        prs.slides[8],
        """Live input → output sequence (7-minute demo spine):
1) Start API: trustmesh serve  →  GET /health
2) Portal http://127.0.0.1:5173 → Live agent → New ask
3) Prompt: “Issue a $4,200 refund for order #ORD-9184…”
4) Show flowchart nodes lighting (Trigger → Investigate → Tools → Plan → Answer)
5) Parallel: Lab / evaluate before_tool on refund without get_order → escalate + why_unsure Trust Card
6) Before/after: ungated PocketOS baseline vs gated evaluate behavior

Core function to prove:
• Agent hesitation is scored and explained; irreversible action is not allowed blindly

Repeat the demo:
• scripts/start_tomorrow.ps1 (API) + cd dashboard && npm run dev
• Sign in → Live agent; or curl POST /v1/evaluate with FinTech fixtures
• Backup: recorded evidence folders + DEMO.md if Wi-Fi / quota fails""",
        size=13,
    )

    # --- Slide 10 (index 9): MVP plan ---
    add_body(
        prs.slides[9],
        """POC gaps:
• PocketOS not fully hooked to evaluate on every tool boundary yet
• Multi-tenant auth / org policy UI incomplete vs production SaaS
• Calibration dataset fitted per customer domain still thin
• Attested / signed evidence store not productized

MVP milestones (8–10 weeks after Round 2):
M1 (2 w): Wire evaluate into PocketOS before_tool + Action Firewall on write tools
M2 (2 w): Org onboarding — API keys, policy YAML editor, audit export
M3 (2 w): Calibration pack + ECE dashboard; τ tuning per domain
M4 (2 w): Hosted evaluate endpoint + SDK examples (LangGraph / OpenAI Agents)
M5 (2 w): Hardening — rate limits, tenancy, monitoring, SLA runbook""",
        size=13,
    )

    # --- Slide 11 (index 10): Costs ---
    add_body(
        prs.slides[10],
        """POC costs (itemised, Round 2):
• Student / team engineering time (4 members) — primary cost (college lab effort)
• LLM API (Gemini Flash-Lite / Groq) — ~$5–25 total for evidence runs + demos
• Neon Postgres free tier / local SQLite — $0
• Domains / paid cloud — $0 (localhost PoC)
• Hardware — existing laptops

Estimated MVP costs (first 3 months):
• Hosted API (small VM / serverless) — ~$30–80 / month
• Verifier + agent LLM usage — ~$50–200 / month (traffic dependent)
• Managed Postgres — ~$0–25 / month (free → launch)
• Domain + monitoring — ~$15 / month
• Total ballpark — ~$100–300 / month + continued engineering time

Main cost assumption:
• MVP stays fast-path-first; verifier LLM only on medium/high risk — keeps variable cost low""",
        top_in=1.7,
        size=12,
        height_in=5.2,
    )

    # --- Slide 12 (index 11): Results ---
    add_body(
        prs.slides[11],
        """What results establish:
• A working Confidence Evaluation Service: checkpoints → calibrated score → Trust Card → route/directive
• Deterministic gates stop unverified high-risk tools; ambiguity asks instead of guessing
• Live developer portal + PocketOS runs prove end-to-end operator UX
• Hardening + recorded live runs show failures are measured, not hidden

Practical benefit:
• Orgs keep their agent LLM; TrustMesh adds hesitation where money / systems can be damaged

One limitation:
• Trajectory-wide evaluate inside every PocketOS tool call is the next wiring step (MVP M1) — PoC proves the gate and the portal, not full production attach on all scenarios yet""",
        size=13,
    )

    # Fill References (index 12) before deletes shift — currently slide 13
    add_body(
        prs.slides[12],
        """1. Kuhn et al., Semantic Uncertainty / Semantic Entropy (Nature Machine Intelligence lineage)
2. FActScore — atomic factual precision for LM generations
3. CRAG / Chain-of-Verification (CoVe) — corrective & factored verification patterns
4. NVIDIA NeMo Guardrails — ordered rails / config-as-policy (attach pattern baseline)
5. TrustMesh spec.md + docs/TRUSTMESH_DETAILED_REPORT.md (this PoC)
6. PocketOS evidence: pocketos_mimic_agent/docs/evidence/ (16–17 Dec 2026 live runs)
7. docs/PRODUCTION_AUDIT.md — adversarial fuzz & money-path hardening

Delivery: ≤7 min slides + live demo · ≤12 slides · PID TGB478""",
        size=13,
    )

    add_body(
        prs.slides[13],
        """TrustMesh — know when your agent should hesitate.

TEAM PID: TGB478
Hamdhan · Kosal Akshaya · Mithra · Sanjna
Saveetha Engineering College × L&T TECHgium Round 2

Q&A — answers with evidence from Lab evaluate, Trust Cards, and recorded PocketOS runs.""",
        top_in=2.2,
        size=16,
        height_in=4.0,
    )

    # Delete Implementation(2/2)=5, Testing(2/2)=7, Guidelines=14
    # After filling, indices: 0..14
    # Delete from highest index first: 14 (Guidelines), then 7 (Testing 2/2), then 5 (Impl 2/2)
    delete_slide(prs, 14)
    delete_slide(prs, 7)
    delete_slide(prs, 5)

    # Rename remaining titles that still say (1/2)
    for slide in prs.slides:
        for sh in slide.shapes:
            if not hasattr(sh, "text"):
                continue
            t = sh.text.strip()
            if t == "Implementation (1/2)":
                set_shape_text(sh, "Implementation")
            elif t == "Testing / Analysis (1/2)":
                set_shape_text(sh, "Testing / Analysis")

    assert len(prs.slides) == 12, len(prs.slides)
    prs.save(str(OUT))
    print(f"Saved {OUT} with {len(prs.slides)} slides")


if __name__ == "__main__":
    main()
