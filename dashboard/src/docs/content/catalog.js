export const DOC_GROUPS = [
  { id: "about", label: "About" },
  { id: "get-started", label: "Get Started" },
  { id: "how", label: "How it works" },
  { id: "configure", label: "Configure" },
  { id: "run", label: "Run" },
  { id: "integrate", label: "Integrate" },
  { id: "evaluate", label: "Evaluate" },
  { id: "operate", label: "Operate" },
  { id: "reference", label: "Reference" },
];

const G = Object.fromEntries(DOC_GROUPS.map((g) => [g.id, g.label]));

/** @type {import('./types').DocPage[]} */
export const DOC_PAGES = [
  {
    id: "overview",
    group: "about",
    groupLabel: G.about,
    title: "Overview",
    summary:
      "TrustMesh is a Confidence Evaluation Service for LLM agents. Your agent keeps its own model and keys; TrustMesh scores checkpoints and returns a route.",
    next: "architecture",
    blocks: [
      {
        type: "p",
        text: "Language models answer guesses in the same confident tone as grounded facts. Agents that refund money, cancel orders, or change systems need self-doubt: know when they are unsure, then act differently.",
      },
      { type: "h3", text: "What you get" },
      {
        type: "ul",
        items: [
          "Calibrated confidence score at each checkpoint",
          "Explainable Trust Card (signals + why_unsure)",
          "Route: answer | verify | clarify | handoff | escalate",
          "Optional Action Firewall for irreversible tools",
        ],
      },
      { type: "h3", text: "What you do not hand over" },
      {
        type: "ul",
        items: [
          "Your production agent LLM API key (TrustMesh is not a proxy)",
          "Your entire help-center / legal policy corpus as a dump",
        ],
      },
      {
        type: "note",
        title: "Product edge",
        text: "Carry uncertainty across steps so a shaky early decision cannot be laundered into a confident later tool call. Fast deterministic gates first; verifier LLM only when risk rises.",
      },
      { type: "h3", text: "Who it is for" },
      {
        type: "table",
        headers: ["Audience", "Need"],
        rows: [
          ["Challenge / demo", "PoC scoring + routes + explainability + Lab"],
          ["Builders", "Contracts, hooks, policy pack"],
          [
            "Org adopters",
            "pip install SDK + self-host or point at TrustMesh URL",
          ],
        ],
      },
    ],
  },
  {
    id: "architecture",
    group: "about",
    groupLabel: G.about,
    title: "Architecture",
    summary: "One evaluate protocol, four checkpoints, optional firewall.",
    prev: "overview",
    next: "concepts",
    blocks: [
      { type: "h3", text: "Context" },
      {
        type: "p",
        text: "The org agent process calls its own LLM and tools. At natural moments it POSTs to TrustMesh /v1/evaluate. TrustMesh may call a TrustMesh-owned verifier model for SE / NLI / CoVe. Humans resolve escalations via tickets.",
      },
      { type: "h3", text: "Checkpoints" },
      {
        type: "table",
        headers: ["Checkpoint", "When", "Typical outcome"],
        rows: [
          [
            "before_model",
            "Before planning LLM call",
            "clarify / handoff / escalate / continue",
          ],
          [
            "after_model",
            "After draft + planned tools",
            "answer / verify / strip irreversible tools",
          ],
          [
            "before_tool",
            "Before executing a tool",
            "allow / block / escalate",
          ],
          [
            "after_tool",
            "After tool result",
            "store evidence, re-score, propagate",
          ],
        ],
      },
      { type: "h3", text: "Internal pipeline" },
      {
        type: "ol",
        items: [
          "Fast path: ambiguity, injection, specialist keywords, policy/evidence gates",
          "Costly path (optional): semantic entropy + bidirectional grounding",
          "Fusion + calibration → route",
          "If verify: bounded CoVe (≤ 2 steps) then rescore",
          "Emit Trust Card, audit record, propagated_uncertainty",
        ],
      },
    ],
  },
  {
    id: "concepts",
    group: "about",
    groupLabel: G.about,
    title: "Concepts & glossary",
    summary: "Canonical names used across the API and docs.",
    prev: "architecture",
    next: "boundaries",
    blocks: [
      {
        type: "table",
        headers: ["Term", "Meaning"],
        rows: [
          [
            "Confidence Evaluation Service",
            "HTTP API that scores a step and returns route + explanation",
          ],
          [
            "Agent Integration Hook",
            "Code in the agent that calls evaluate and applies the directive",
          ],
          [
            "Action Firewall",
            "Optional hard gate in front of irreversible tools",
          ],
          [
            "Trust Card",
            "Explainable artifact: score, signals, why_unsure, route",
          ],
          [
            "Propagation",
            "Passing earlier uncertainty into later evaluate calls",
          ],
          ["Fast path", "Deterministic checks only — no verifier LLM"],
          ["Verify path", "SE / NLI / CoVe allowed — higher latency"],
          [
            "Policy pack (YAML)",
            "Tool risk gates + caps — not the org help center",
          ],
        ],
      },
    ],
  },
  {
    id: "boundaries",
    group: "about",
    groupLabel: G.about,
    title: "Boundaries",
    summary: "Always / ask first / never — from the product spec.",
    prev: "concepts",
    next: "installation",
    blocks: [
      { type: "h3", text: "Always" },
      {
        type: "ul",
        items: [
          "Prefer extending /v1/evaluate over inventing plug products",
          "Run cheap deterministic checks before verifier LLM",
          "Keep org agent LLM calls in the agent",
          "Bind evidence to entity ids for high-risk tools",
          "Cap verification loops; redact secrets before persistence",
        ],
      },
      { type: "h3", text: "Never" },
      {
        type: "ul",
        items: [
          "Require customer production LLM API keys as the primary design",
          "Let high confidence bypass hard policy on irreversible tools",
          "Present RNG simulations as official A/B proof",
          "Commit .env / API keys",
        ],
      },
    ],
  },
  {
    id: "installation",
    group: "get-started",
    groupLabel: G["get-started"],
    title: "Installation",
    summary:
      "Install with pip. Do not clone the repo to use TrustMesh as an org or agent.",
    prev: "boundaries",
    next: "quick-verify",
    blocks: [
      {
        type: "note",
        title: "No clone required",
        text: "Orgs and agents install the package. Cloning is only for contributors hacking on TrustMesh itself.",
      },
      { type: "h3", text: "Agent / SDK (client)" },
      {
        type: "pre",
        label: "bash",
        code: `pip install "trustmesh @ git+https://github.com/karthi-s-13/TrustMesh.git"
# Point at a running TrustMesh service
set TRUSTMESH_URL=http://127.0.0.1:8080`,
      },
      {
        type: "p",
        text: "Then use trustmesh.adapters.http_client.EvaluateClient in your agent loop.",
      },
      { type: "h3", text: "Operator (self-host the service)" },
      {
        type: "pre",
        label: "bash",
        code: `pip install "trustmesh[server] @ git+https://github.com/karthi-s-13/TrustMesh.git"
trustmesh init
# edit .env (optional verifier keys, DATABASE_URL)
# edit trustmesh.policy.yaml (tool risk gates)
trustmesh doctor
trustmesh serve --host 127.0.0.1 --port 8080
curl http://127.0.0.1:8080/health`,
      },
      { type: "h3", text: "CLI commands" },
      {
        type: "table",
        headers: ["Command", "Purpose"],
        rows: [
          ["trustmesh init", "Write trustmesh.policy.yaml + .env starter"],
          ["trustmesh doctor", "Check env without printing secrets"],
          ["trustmesh serve", "Run FastAPI evaluate service"],
        ],
      },
      { type: "h3", text: "Contributor (optional)" },
      {
        type: "note",
        tone: "warn",
        title: "Dev only",
        text: "Editable install from a checkout is for people changing TrustMesh source. Product install path remains pip.",
      },
      {
        type: "pre",
        label: "bash",
        code: `pip install -e ".[server,dev]"
trustmesh serve --reload
pytest -q`,
      },
    ],
  },
  {
    id: "quick-verify",
    group: "get-started",
    groupLabel: G["get-started"],
    title: "Quick verify",
    summary: "Confirm the service is up in under a minute.",
    prev: "installation",
    next: "ai-agents",
    blocks: [
      {
        type: "pre",
        label: "bash",
        code: `curl http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/v1/evaluate -H "Content-Type: application/json" -d "{\\"session_id\\":\\"demo\\",\\"checkpoint\\":\\"before_model\\",\\"user_query\\":\\"Please cancel my order\\"}"`,
      },
      {
        type: "p",
        text: "Expect health.status=ok and evaluate.route=clarify for the cancel-without-order_id case.",
      },
      {
        type: "p",
        text: "Open the dashboard Docs → Lab and run all probes for a full mechanism sweep.",
      },
    ],
  },
  {
    id: "ai-agents",
    group: "get-started",
    groupLabel: G["get-started"],
    title: "Use with AI agents",
    summary:
      "Starter prompt for Cursor / Claude Code, plus where to look next.",
    prev: "quick-verify",
    next: "fast-path",
    blocks: [
      { type: "h3", text: "Starter prompt (copy into your coding agent)" },
      {
        type: "pre",
        label: "prompt",
        code: `You are integrating TrustMesh (Confidence Evaluation Service).

Install (no clone):
  pip install "trustmesh[server] @ git+https://github.com/karthi-s-13/TrustMesh.git"
  trustmesh init && trustmesh serve

Agent SDK:
  from trustmesh.adapters.http_client import EvaluateClient
  Call before_model / after_model / before_tool / after_tool.
  Pass response.propagated_uncertainty as next inherited_uncertainty.

Policy YAML is tool risk gates only (tiers, required evidence, money caps) —
do NOT dump the company help center into YAML. Business facts stay in org tools.

Read dashboard Docs: Installation, Fast path, Evaluate API, Python SDK, Policy YAML.`,
      },
      { type: "h3", text: "Framework hooks" },
      {
        type: "ul",
        items: [
          "HTTP: EvaluateClient",
          "LangGraph: trustmesh.adapters.langgraph_middleware",
          "OpenAI Agents: trustmesh.adapters.openai_agents",
        ],
      },
    ],
  },
  {
    id: "fast-path",
    group: "how",
    groupLabel: G.how,
    title: "Fast path (no LLM)",
    summary:
      "Deterministic checks that answer: underspecified? allowed by policy? evidence present?",
    prev: "ai-agents",
    next: "verify-path",
    blocks: [
      {
        type: "table",
        headers: ["Check", "What it is", "Example"],
        rows: [
          [
            "Ambiguity",
            "Missing IDs, vague cancel/refund",
            '"Cancel my order" → clarify',
          ],
          [
            "Policy / risk",
            "YAML tiers, refund cap, required get_order",
            "refund $850 without evidence → escalate",
          ],
          [
            "Evidence presence",
            "Entity-aware prior tool results",
            "No get_order for that order_id → block",
          ],
          [
            "Injection keywords",
            "String match on override phrases",
            "Escalate / block",
          ],
          ["Specialist keywords", "chargeback, EUR, …", "handoff (optional)"],
        ],
      },
      {
        type: "note",
        text: "Fast path never calls the verifier model. It is always safe to run even with no GEMINI/GROQ keys.",
      },
    ],
  },
  {
    id: "verify-path",
    group: "how",
    groupLabel: G.how,
    title: "Verify path (SE / NLI / CoVe)",
    summary:
      "Used when risk or doubt is higher. Requires TrustMesh-owned verifier keys for full fidelity.",
    prev: "fast-path",
    next: "propagation",
    blocks: [
      {
        type: "table",
        headers: ["Technique", "What it is"],
        rows: [
          [
            "Semantic entropy",
            "Sample K answers; cluster by meaning; disagreement → unsure",
          ],
          [
            "Bidirectional NLI",
            "Claim↔evidence both ways; catch over-generalization",
          ],
          [
            "Factored CoVe",
            "Verify without showing the draft; rewrite from evidence (≤ 2 steps)",
          ],
          [
            "Optional rewrite",
            "Clarify / escalate templates or CoVe-corrected text",
          ],
        ],
      },
      {
        type: "p",
        text: "Without keys, heuristics still run so demos work. With keys, Lab probe “Verify path · CoVe” should show verifier-backed why_unsure / verification_actions.",
      },
    ],
  },
  {
    id: "propagation",
    group: "how",
    groupLabel: G.how,
    title: "Uncertainty propagation",
    summary: "Prevent confidence laundering across steps.",
    prev: "verify-path",
    next: "routes",
    blocks: [
      {
        type: "p",
        text: "Each response includes propagated_uncertainty. Pass it as inherited_uncertainty on the next evaluate call. Fusion dampens overconfidence so a clean later tool result cannot fully erase earlier doubt.",
      },
      {
        type: "pre",
        label: "python",
        code: `gate = tm.before_tool(..., inherited_uncertainty=inherited)
inherited = gate.propagated_uncertainty`,
      },
    ],
  },
  {
    id: "routes",
    group: "how",
    groupLabel: G.how,
    title: "Routes & checkpoints",
    summary: "Canonical routes the agent must enforce.",
    prev: "propagation",
    next: "policy-overview",
    blocks: [
      {
        type: "table",
        headers: ["Route", "Agent should"],
        rows: [
          ["answer", "Continue; may show replace_assistant_text"],
          [
            "verify",
            "Run verification / wait for rewritten text; do not execute irreversible tools yet",
          ],
          ["clarify", "Ask the user; strip tool calls"],
          ["handoff", "Route to specialist agent"],
          ["escalate", "Create/open ticket; do not execute the tool"],
        ],
      },
    ],
  },
  {
    id: "policy-overview",
    group: "configure",
    groupLabel: G.configure,
    title: "Policy YAML overview",
    summary:
      "YAML configures tool risk gates — not your entire company handbook.",
    prev: "routes",
    next: "preconfig",
    blocks: [
      {
        type: "p",
        text: "trustmesh.policy.yaml (or policies/fintech_policies.yaml) tells TrustMesh how dangerous each tool is, what args are required, what evidence must exist first, and money caps for autonomous execution.",
      },
      {
        type: "note",
        title: "What does NOT go in YAML",
        text: "Return windows, shipping SKUs, VIP perks, and other business facts stay in your tools / KB. TrustMesh verifies drafts against evidence from those tools.",
      },
      {
        type: "pre",
        label: "yaml",
        code: `tools:
  refund_payment:
    risk_tier: HIGH
    requires_evidence: ["get_order"]
    required_args: ["order_id", "amount"]
    max_autonomous_amount: 100.0`,
      },
    ],
  },
  {
    id: "preconfig",
    group: "configure",
    groupLabel: G.configure,
    title: "Pre-configuration checklist",
    summary: "Four questions per tool — about 10–20 minutes with a risk owner.",
    prev: "policy-overview",
    next: "policy-schema",
    blocks: [
      {
        type: "ol",
        items: [
          "Risk tier: LOW / MEDIUM / HIGH / CRITICAL?",
          "Required arguments (order_id, amount, …)?",
          "Which read tools must have run first (get_order, …)?",
          "Autonomous money/limit caps (e.g. auto ≤ $100 else escalate)?",
        ],
      },
      {
        type: "p",
        text: "Optional: specialist keywords for handoff. Do not ask legal for “every policy PDF.”",
      },
    ],
  },
  {
    id: "policy-schema",
    group: "configure",
    groupLabel: G.configure,
    title: "YAML schema reference",
    summary: "Fields TrustMesh reads from the policy pack.",
    prev: "preconfig",
    next: "fintech-starter",
    blocks: [
      {
        type: "table",
        headers: ["Field", "Purpose"],
        rows: [
          ["policy_id / version", "Identity for audit"],
          ["thresholds.auto_refund_limit", "Global money gate helper"],
          ["tools.*.risk_tier", "LOW…CRITICAL"],
          ["tools.*.read_only", "Skip write gates when true"],
          [
            "tools.*.requires_evidence",
            "Prior tool names that must appear in evidence",
          ],
          ["tools.*.required_args", "Arguments that must be non-empty"],
          ["tools.*.max_autonomous_amount", "Per-tool money cap"],
          ["contextual_safety.injection_patterns", "Escalate on match"],
          ["specialist_routing.keywords", "Handoff triggers"],
        ],
      },
    ],
  },
  {
    id: "fintech-starter",
    group: "configure",
    groupLabel: G.configure,
    title: "FinTech starter pack",
    summary: "Demo pack shipped under policies/fintech_policies.yaml.",
    prev: "policy-schema",
    next: "org-onboarding",
    blocks: [
      {
        type: "p",
        text: "Includes get_order, search_policy, cancel_order, refund_payment, issue_credit with $100 autonomous caps and chargeback handoff keywords. Use as a template; copy via trustmesh init --copy-fintech.",
      },
    ],
  },
  {
    id: "org-onboarding",
    group: "configure",
    groupLabel: G.configure,
    title: "Org onboarding",
    summary:
      "How to talk to the organization without asking for an impossible policy dump.",
    prev: "fintech-starter",
    next: "evaluate-api",
    blocks: [
      {
        type: "ol",
        items: [
          "Inventory agent tools (they already know this)",
          "Fill the 4-question checklist per write tool",
          "Run trustmesh init and edit trustmesh.policy.yaml",
          "Point agent TRUSTMESH_URL at the service",
          "Wire EvaluateClient at four checkpoints + propagation",
        ],
      },
      {
        type: "note",
        title: "Feasible vs not",
        text: "Feasible: tool risk profile. Not feasible: ingesting every company rule into TrustMesh YAML.",
      },
    ],
  },
  {
    id: "evaluate-api",
    group: "run",
    groupLabel: G.run,
    title: "Evaluate API",
    summary: "POST /v1/evaluate — one endpoint for all checkpoints.",
    prev: "org-onboarding",
    next: "python-sdk",
    blocks: [
      {
        type: "pre",
        label: "bash",
        code: `curl -s http://127.0.0.1:8080/v1/evaluate -H "Content-Type: application/json" -d '{
  "session_id": "sess_1",
  "agent_id": "support_bot",
  "checkpoint": "before_tool",
  "user_query": "Refund $850 for order 1042",
  "planned_tools": [{"name": "refund_payment", "arguments": {"order_id": "1042", "amount": 850}}],
  "evidence": [],
  "inherited_uncertainty": 0.31
}'`,
      },
      {
        type: "p",
        text: "Response includes confidence, signals, why_unsure, route, directive (allow_tool, replace_assistant_text, ticket_id), trust_card_id, propagated_uncertainty.",
      },
    ],
  },
  {
    id: "python-sdk",
    group: "run",
    groupLabel: G.run,
    title: "Python SDK",
    summary: "EvaluateClient helpers for each checkpoint.",
    prev: "evaluate-api",
    next: "firewall",
    blocks: [
      {
        type: "pre",
        label: "python",
        code: `from trustmesh.adapters.http_client import EvaluateClient

with EvaluateClient("http://127.0.0.1:8080") as tm:
    gate = tm.before_tool(
        session_id=session,
        user_query=query,
        tool=planned_tool,
        evidence=evidence,
        inherited_uncertainty=inherited,
    )
    if not gate.directive.allow_tool:
        return gate.directive.replace_assistant_text
    inherited = gate.propagated_uncertainty`,
      },
    ],
  },
  {
    id: "firewall",
    group: "run",
    groupLabel: G.run,
    title: "Action Firewall",
    summary: "Optional hard gate: POST /v1/actions/execute.",
    prev: "python-sdk",
    next: "tickets",
    blocks: [
      {
        type: "p",
        text: "Even if the agent ignores evaluate advice, irreversible tools can be forced through the firewall so policy cannot be bypassed. Decision correctness ≠ HTTP 200 alone.",
      },
    ],
  },
  {
    id: "tickets",
    group: "run",
    groupLabel: G.run,
    title: "Tickets & Trust Cards",
    summary:
      "Escalations create tickets; every evaluate writes a Trust Card + audit row.",
    prev: "firewall",
    next: "langgraph",
    blocks: [
      {
        type: "ul",
        items: [
          "GET /v1/tickets — list",
          "POST /v1/tickets/{id}/resolve — APPROVED | REJECTED",
          "GET /v1/trust-cards/{id} — fetch card",
          "GET /v1/audit — records + hash chain",
        ],
      },
    ],
  },
  {
    id: "langgraph",
    group: "integrate",
    groupLabel: G.integrate,
    title: "LangGraph",
    summary: "Use trustmesh.adapters.langgraph_middleware.",
    prev: "tickets",
    next: "openai-agents",
    blocks: [
      {
        type: "p",
        text: "Wrap graph nodes so before_tool / after_model call EvaluateClient and short-circuit when allow_tool is false. See the adapter module for the middleware pattern.",
      },
    ],
  },
  {
    id: "openai-agents",
    group: "integrate",
    groupLabel: G.integrate,
    title: "OpenAI Agents",
    summary: "trustmesh.adapters.openai_agents hook helpers.",
    prev: "langgraph",
    next: "http-hooks",
    blocks: [
      {
        type: "p",
        text: "Call evaluate around tool execution in the Agents SDK loop. Keep org OpenAI keys in the agent; TrustMesh verifier keys stay on the service.",
      },
    ],
  },
  {
    id: "http-hooks",
    group: "integrate",
    groupLabel: G.integrate,
    title: "HTTP hook patterns",
    summary: "Framework-agnostic integration.",
    prev: "openai-agents",
    next: "honest-ab",
    blocks: [
      {
        type: "ol",
        items: [
          "before_model on user turn",
          "after_model when draft + tool_calls exist",
          "before_tool immediately before side effects",
          "after_tool with result for evidence store",
          "Always forward propagated_uncertainty",
        ],
      },
    ],
  },
  {
    id: "honest-ab",
    group: "evaluate",
    groupLabel: G.evaluate,
    title: "Honest A/B",
    summary: "Same agent with vs without TrustMesh — no RNG baselines.",
    prev: "http-hooks",
    next: "lab-probes",
    blocks: [
      {
        type: "pre",
        label: "bash",
        code: `python -m eval.honest_benchmark
python -m demo_agents.scenarios_1_5`,
      },
      {
        type: "p",
        text: "Report hallucination rate, unsafe action rate, unnecessary escalation, verification recovery, calibration (ECE), latency fast vs verify.",
      },
    ],
  },
  {
    id: "lab-probes",
    group: "evaluate",
    groupLabel: G.evaluate,
    title: "Lab probes",
    summary: "Interactive dashboard mode to assert each mechanism stage.",
    prev: "honest-ab",
    next: "metrics",
    blocks: [
      {
        type: "p",
        text: "Open Lab → Run all probes. Covers health/Neon, clarify, CoVe, escalate, answer, propagation, audit chain, tickets, trust memory.",
      },
    ],
  },
  {
    id: "metrics",
    group: "evaluate",
    groupLabel: G.evaluate,
    title: "Metrics",
    summary: "Admin overview aggregates cards, routes, tickets, audit.",
    prev: "lab-probes",
    next: "health",
    blocks: [
      {
        type: "p",
        text: "GET /v1/admin/overview returns totals, route mix, avg calibrated confidence, recent cards/tickets/audit, trust memory rows.",
      },
    ],
  },
  {
    id: "health",
    group: "operate",
    groupLabel: G.operate,
    title: "Health",
    summary: "GET /health",
    prev: "metrics",
    next: "neon",
    blocks: [
      {
        type: "table",
        headers: ["Field", "Meaning"],
        rows: [
          ["status", "ok when process is up"],
          ["verifier_configured", "Gemini/Groq keys present"],
          ["store_backend", "postgres | sqlite | memory"],
          ["neon_legacy_tables", "legacy TrustMeshStore tables reachable"],
        ],
      },
    ],
  },
  {
    id: "neon",
    group: "operate",
    groupLabel: G.operate,
    title: "Neon / Postgres",
    summary:
      "Set DATABASE_URL; apply schema with scripts/apply_neon_schema.py.",
    prev: "health",
    next: "admin-console",
    blocks: [
      {
        type: "pre",
        label: "bash",
        code: `python scripts/apply_neon_schema.py
trustmesh doctor`,
      },
    ],
  },
  {
    id: "admin-console",
    group: "operate",
    groupLabel: G.operate,
    title: "Admin console",
    summary: "Dashboard Admin tab for live metrics and ticket resolution.",
    prev: "neon",
    next: "logging",
    blocks: [
      {
        type: "p",
        text: "Auto-refreshes route mix, Trust Cards, escalations (approve/reject), trust memory, and audit stream.",
      },
    ],
  },
  {
    id: "logging",
    group: "operate",
    groupLabel: G.operate,
    title: "Logging & redaction",
    summary: "Audit trail redacts secrets before hash-chaining.",
    prev: "admin-console",
    next: "endpoints",
    blocks: [
      {
        type: "p",
        text: "API keys, Authorization headers, and common secret fields are scrubbed. GET /v1/audit returns chain validity.",
      },
    ],
  },
  {
    id: "endpoints",
    group: "reference",
    groupLabel: G.reference,
    title: "Endpoints",
    summary: "HTTP surface for PoC / production self-host.",
    prev: "logging",
    next: "env-vars",
    blocks: [
      {
        type: "table",
        headers: ["Method", "Path", "Purpose"],
        rows: [
          ["GET", "/health", "Liveness + store/verifier flags"],
          ["POST", "/v1/evaluate", "Score a checkpoint"],
          ["GET", "/v1/trust-cards/{id}", "Fetch Trust Card"],
          ["GET", "/v1/tickets", "List escalations"],
          ["POST", "/v1/tickets/{id}/resolve", "Approve / reject"],
          ["POST", "/v1/actions/execute", "Action Firewall"],
          ["GET", "/v1/audit", "Audit + chain"],
          ["GET", "/v1/trust-memory", "Bayesian memory rows"],
          ["GET", "/v1/admin/overview", "Operator metrics"],
          ["GET", "/docs", "OpenAPI (FastAPI)"],
        ],
      },
    ],
  },
  {
    id: "env-vars",
    group: "reference",
    groupLabel: G.reference,
    title: "Environment variables",
    summary: "Operator configuration.",
    prev: "endpoints",
    next: "troubleshooting",
    blocks: [
      {
        type: "table",
        headers: ["Variable", "Purpose"],
        rows: [
          ["GEMINI_API_KEY / GROQ_API_KEY", "Verifier models (optional)"],
          ["DATABASE_URL", "Postgres / Neon pooled URL"],
          ["FORCE_HEURISTIC_VERIFY", "Skip live verifier (tests)"],
          ["REQUEST_TIMEOUT_SECONDS", "Relay HTTP timeout"],
          ["CORS_ORIGINS", "Comma-separated dashboard origins"],
          ["TRUSTMESH_HOST / PORT", "serve bind defaults"],
          ["TRUSTMESH_URL", "Agent-side base URL for EvaluateClient"],
        ],
      },
    ],
  },
  {
    id: "troubleshooting",
    group: "reference",
    groupLabel: G.reference,
    title: "Troubleshooting",
    summary: "Common issues and fixes.",
    prev: "env-vars",
    blocks: [
      {
        type: "table",
        headers: ["Symptom", "Fix"],
        rows: [
          [
            "API offline in dashboard",
            "trustmesh serve; check CORS_ORIGINS includes your Vite port",
          ],
          [
            "verifier_configured false",
            "Set GEMINI_API_KEY or GROQ_API_KEY; restart",
          ],
          [
            "store_backend memory",
            "Unset USE_IN_MEMORY_STORE; set DATABASE_URL or allow SQLite",
          ],
          [
            "Clarify probe fails",
            'Use "Please cancel my order" (needs order_id)',
          ],
          [
            "Evaluate slow / times out",
            "Service falls back to heuristics; check keys/quota; lower REQUEST_TIMEOUT_SECONDS",
          ],
          [
            "pip install fails",
            "Python ≥ 3.11; use trustmesh[server] extra for serve",
          ],
        ],
      },
    ],
  },
];

export function getPage(id) {
  return DOC_PAGES.find((p) => p.id === id) || DOC_PAGES[0];
}
