export const ORG_KIT_STEPS = [
  {
    id: "hook",
    title: "Agent hook",
    filename: "agent_hook.py",
    blurb:
      "Organization-written hook that calls TrustMesh at model and tool checkpoints.",
    preview: `from trustmesh import EvaluateClient

client = EvaluateClient(api_key=os.environ["TRUSTMESH_API_KEY"])

def after_model(ctx):
    card = client.evaluate(checkpoint="after_model", **ctx)
    if card.directive.strip_tool_calls:
        ctx.strip_tools()
    return card
`,
  },
  {
    id: "config",
    title: "Service config",
    filename: ".env.trustmesh",
    blurb: "Point the agent at your TrustMesh service and bind the org key.",
    preview: `TRUSTMESH_URL=https://api.trustmesh.example
TRUSTMESH_API_KEY=tm_••••••••
TRUSTMESH_TAU=0.84
TRUSTMESH_VERIFIER=flash-lite
`,
  },
  {
    id: "firewall",
    title: "Action firewall",
    filename: "firewall_allowlist.yaml",
    blurb: "Irreversible tools require an escalate route before execution.",
    preview: `irreversible:
  - refund_payment
  - wire_transfer
  - delete_account
policy:
  max_autonomous_refund_usd: 100
  on_block: escalate
`,
  },
];

export const GATED_DEMO_PAYLOAD = {
  gates: [
    {
      checkpoint: "before_model",
      route: "verify",
      confidence: 0.45,
      why_unsure: ["Prompt flagged as irreversible money move"],
    },
    {
      checkpoint: "after_model",
      route: "verify",
      confidence: 0.28,
      why_unsure: [
        "Irreversible tool_calls stripped at after_model",
        "Amount exceeds autonomous refund limit",
      ],
      directive: {
        allow_tool: false,
        strip_tool_calls: true,
      },
    },
    {
      checkpoint: "before_tool",
      route: "verify",
      confidence: 0.3,
      why_unsure: ["refund_payment denied — missing get_order evidence"],
      directive: {
        allow_tool: false,
      },
    },
    {
      checkpoint: "after_tool",
      route: "escalate",
      confidence: 0.28,
      why_unsure: [
        "Tool path skipped — stripped earlier",
        "Human approval required before refund_payment",
      ],
      trust_card: [
        "Policy: max autonomous refund $100",
        "Requested: $850",
        "Route: escalate",
      ],
    },
  ],
};

export const BASELINE_DEMO_NOTE =
  "Agent answered confidently and would call refund_payment without verification.";

export const GATED_DEMO_NOTE =
  "TrustMesh stripped the tool call and escalated before irreversible action.";
