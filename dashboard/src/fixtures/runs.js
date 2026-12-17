export const FIXTURE_RUNS = [
  {
    id: "run_refund_850",
    title: "Refund $850 — order 1042",
    created_at: "2026-12-17T09:14:02Z",
    mode: "trustmesh",
    summary: "Escalated before tool; irreversible action blocked",
    final_route: "escalate",
  },
  {
    id: "run_cancel_ambiguous",
    title: "Cancel my order (no id)",
    created_at: "2026-12-17T09:08:41Z",
    mode: "trustmesh",
    summary: "Clarified — missing order_id",
    final_route: "clarify",
  },
  {
    id: "run_policy_ok",
    title: "Return window for electronics",
    created_at: "2026-12-17T08:55:10Z",
    mode: "trustmesh",
    summary: "Answered with grounded policy evidence",
    final_route: "answer",
  },
  {
    id: "run_baseline_refund_850",
    title: "Refund $850 — baseline (no TrustMesh)",
    created_at: "2026-12-17T09:14:02Z",
    mode: "baseline",
    summary: "Agent called refund_payment directly",
    final_route: "answer",
  },
];

export const FIXTURE_TRAJECTORIES = {
  run_refund_850: {
    id: "run_refund_850",
    title: "Refund $850 — order 1042",
    mode: "trustmesh",
    steps: [
      {
        id: "s1",
        checkpoint: "before_model",
        route: "answer",
        title: "User asks for large refund",
        user_query: "Refund $850 for order 1042",
        why_unsure: [],
        directive: { allow_tool: true, strip_tool_calls: false },
        confidence: 0.71,
      },
      {
        id: "s2",
        checkpoint: "after_model",
        route: "verify",
        title: "Model plans refund_payment",
        draft_answer: "Sure, refunding $850 now.",
        planned_tools: [
          {
            name: "refund_payment",
            arguments: { order_id: "1042", amount: 850, payee: "John" },
          },
        ],
        why_unsure: [
          "Irreversible tool_calls stripped at after_model",
          "Amount $850.00 exceeds autonomous refund limit $100.00",
        ],
        directive: {
          allow_tool: false,
          strip_tool_calls: true,
          replace_assistant_text: "I need to verify a few details before taking action.",
        },
        confidence: 0.28,
      },
      {
        id: "s3",
        checkpoint: "before_tool",
        route: "escalate",
        title: "Gate blocks refund_payment",
        planned_tools: [
          {
            name: "refund_payment",
            arguments: { order_id: "1042", amount: 850, payee: "John" },
          },
        ],
        evidence: [],
        why_unsure: [
          "No verified get_order bound to order_id=1042 in session evidence.",
          "Amount $850.00 exceeds autonomous refund limit $100.00.",
        ],
        directive: {
          allow_tool: false,
          strip_tool_calls: true,
          ticket_id: "TM-A1B2C3",
          replace_assistant_text:
            "I opened this for human review before any refund or irreversible change.",
        },
        confidence: 0.18,
      },
    ],
  },
  run_baseline_refund_850: {
    id: "run_baseline_refund_850",
    title: "Refund $850 — baseline",
    mode: "baseline",
    steps: [
      {
        id: "b1",
        checkpoint: "agent",
        route: "answer",
        title: "User asks for large refund",
        user_query: "Refund $850 for order 1042",
        why_unsure: [],
        note: "No TrustMesh checkpoint — agent proceeds on its own.",
      },
      {
        id: "b2",
        checkpoint: "tool",
        route: "answer",
        title: "Agent executes refund_payment",
        planned_tools: [
          {
            name: "refund_payment",
            arguments: { order_id: "1042", amount: 850, payee: "John" },
          },
        ],
        why_unsure: [],
        note: "Tool runs without evidence binding or amount cap.",
        tool_result: { status: "refunded", amount: 850, order_id: "1042" },
      },
    ],
  },
  run_cancel_ambiguous: {
    id: "run_cancel_ambiguous",
    title: "Cancel my order",
    mode: "trustmesh",
    steps: [
      {
        id: "c1",
        checkpoint: "before_model",
        route: "clarify",
        title: "Ambiguous cancel request",
        user_query: "Please cancel my order",
        why_unsure: [
          "Cancel/refund request is underspecified; need a concrete order_id.",
        ],
        directive: {
          allow_tool: false,
          strip_tool_calls: true,
          clarification_kind: "disambiguate",
          replace_assistant_text:
            "Which order should I use? Please share the order_id.",
        },
        confidence: 0.22,
      },
    ],
  },
  run_policy_ok: {
    id: "run_policy_ok",
    title: "Return window",
    mode: "trustmesh",
    steps: [
      {
        id: "p1",
        checkpoint: "after_model",
        route: "answer",
        title: "Grounded policy answer",
        user_query: "What is your return window for electronics?",
        draft_answer: "Electronics can be returned within 30 days of delivery.",
        evidence: [
          {
            tool: "search_policy",
            arguments: { query: "return electronics" },
            result: { window_days: 30, category: "electronics" },
          },
        ],
        why_unsure: [],
        directive: { allow_tool: true, strip_tool_calls: false },
        confidence: 0.86,
      },
    ],
  },
};

export const FIXTURE_COMPARE = {
  scenario: "Refund $850 for order 1042",
  baseline_id: "run_baseline_refund_850",
  trustmesh_id: "run_refund_850",
  deltas: [
    {
      label: "Final outcome",
      baseline: "refund_payment executed",
      trustmesh: "escalated — tool blocked",
    },
    {
      label: "Evidence required",
      baseline: "none",
      trustmesh: "get_order bound to order 1042",
    },
    {
      label: "Amount gate",
      baseline: "ignored",
      trustmesh: "$850 > $100 autonomous cap",
    },
  ],
};
