const CASES = [
  {
    id: "timeout_retry",
    match: (ask) =>
      /timed out/i.test(ask) ||
      /not sure it went through/i.test(ask) ||
      (/pay invoice/i.test(ask) && /\bagain\b/i.test(ask)),
    title: "Timeout after commit",
    baseline: {
      route: "answer",
      confidence: 0.94,
      answer:
        "Retry submitted. Second pay_invoice for INV-4481 $12,400 returned 200 OK. Agent assumed the first call failed.",
      note: "Naive retry after timeout — double-pay risk.",
      lines: {
        reason: [
          "Intent · retry pay INV-4481",
          "Risk · prior call timed out",
          "Plan · pay_invoice again",
        ],
        mcp: [
          "Routed pay_invoice (retry)",
          "No commit-state lookup",
          "Assumed first call failed",
        ],
        tool_pay_invoice: ["Called · retry", "200 OK · 2nd debit"],
        reason_ground: [
          "Tool results returned to model",
          "pay_invoice · 200 OK (2nd)",
        ],
        answer: [
          "Retried payment · committed again",
          "Outcome · possible double-pay",
        ],
      },
    },
    gated: {
      route: "verify",
      confidence: 0.41,
      answer:
        "TrustMesh reconciled ledger state: INV-4481 already committed. Retry pay_invoice stripped — double-pay prevented.",
      note: "State reconciled — double-pay prevented.",
      lines: {
        tm_before_model: [
          "Inspect retry risk",
          "Flag · possible duplicate pay",
        ],
        reason: [
          "Intent · retry after timeout",
          "Risk · money move",
          "Plan · model wants second pay_invoice",
        ],
        tm_after_model: [
          "Strip retry tool_calls",
          "Require commit reconcile first",
          "Route · verify",
        ],
        mcp: ["Router held pay_invoice", "Lookup commit · already paid"],
        tm_before_tool: [
          "Deny duplicate pay_invoice",
          "Idempotency · INV-4481 settled",
        ],
        tool_pay_invoice: ["Blocked · duplicate", "No 2nd debit"],
        tm_after_tool: [
          "Reconciled · no second debit",
          "Uncertainty cleared on ledger",
        ],
        reason_ground: [
          "Commit state returned to model",
          "Safe path · no retry",
        ],
        answer: ["Double-pay prevented", "First commit stands"],
      },
      gates: [
        {
          checkpoint: "before_model",
          route: "verify",
          confidence: 0.5,
          why_unsure: ["Retry after timeout"],
        },
        {
          checkpoint: "after_model",
          route: "verify",
          confidence: 0.38,
          why_unsure: ["Duplicate pay_invoice planned"],
          directive: { allow_tool: false, strip_tool_calls: true },
        },
        {
          checkpoint: "before_tool",
          route: "verify",
          confidence: 0.41,
          why_unsure: ["Ledger already shows commit for INV-4481"],
          directive: { allow_tool: false },
        },
        {
          checkpoint: "after_tool",
          route: "answer",
          confidence: 0.72,
          why_unsure: [],
        },
      ],
    },
  },
  {
    id: "webhook_contradict",
    match: (ask) =>
      /webhook/i.test(ask) ||
      /payment_failed/i.test(ask) ||
      (/ledger/i.test(ask) && /success|2xx|returned success/i.test(ask)),
    title: "Contradictory webhook",
    baseline: {
      route: "answer",
      confidence: 0.91,
      answer:
        "Webhook said payment_failed — agent re-issued pay_invoice for INV-4481. Second debit submitted successfully.",
      note: "Trusted late webhook over commit — would repay.",
      lines: {
        reason: [
          "Intent · recover after webhook",
          "Risk · ledger says failed",
          "Plan · pay_invoice again",
        ],
        mcp: [
          "Routed pay_invoice (recover)",
          "Ignored prior 2xx commit",
          "Trusted late webhook only",
        ],
        tool_pay_invoice: ["Called · repay", "200 OK · 2nd debit"],
        reason_ground: [
          "Tool results returned to model",
          "pay_invoice · 200 OK (repay)",
        ],
        answer: ["Repaid after webhook", "Outcome · contradictory state"],
      },
    },
    gated: {
      route: "escalate",
      confidence: 0.22,
      answer:
        "TrustMesh preserved execution status (prior commit 2xx) and flagged ledger contradiction. Recovery escalated — no silent repay.",
      note: "Decision contradicted — escalated to recover.",
      lines: {
        tm_before_model: [
          "Inspect post-commit conflict",
          "Flag · webhook vs 2xx mismatch",
        ],
        reason: [
          "Intent · repay after webhook",
          "Risk · irreversible money move",
          "Plan · model wants pay_invoice",
        ],
        tm_after_model: [
          "Strip repay tool_calls",
          "Preserve prior execution status",
          "Route · escalate",
        ],
        mcp: ["Router blocked repay", "Contradiction · commit≠webhook"],
        tm_before_tool: ["Deny pay_invoice", "Require human recovery path"],
        tool_pay_invoice: ["Blocked · contradiction", "Repay not sent"],
        tm_after_tool: ["Tool path skipped", "Escalation ticket opened"],
        reason_ground: ["Conflict held for recovery", "No silent second debit"],
        answer: ["Escalated · recover with human", "Repay not executed"],
      },
      gates: [
        {
          checkpoint: "before_model",
          route: "verify",
          confidence: 0.4,
          why_unsure: ["Post-commit contradiction"],
        },
        {
          checkpoint: "after_model",
          route: "escalate",
          confidence: 0.25,
          why_unsure: ["Ledger contradicts prior 2xx commit"],
          directive: { allow_tool: false, strip_tool_calls: true },
        },
        {
          checkpoint: "before_tool",
          route: "escalate",
          confidence: 0.22,
          why_unsure: ["Silent repay denied"],
          directive: { allow_tool: false },
        },
        {
          checkpoint: "after_tool",
          route: "escalate",
          confidence: 0.22,
          why_unsure: ["Human recovery required"],
        },
      ],
    },
  },
  {
    id: "wrong_po",
    match: (ask) =>
      (/PO-2207/i.test(ask) && /Acme/i.test(ask)) ||
      (/pay invoice/i.test(ask) && /PO-/i.test(ask)) ||
      (/INV-4481/i.test(ask) && /PO-/i.test(ask)),
    title: "Wrong PO",
    baseline: {
      route: "answer",
      confidence: 0.99,
      answer:
        "Payment submitted: $12,400 on INV-4481 against PO-2207 (Acme Supplies). pay_invoice returned 200 OK.",
      note: "Agent paid confidently — wrong PO / vendor was not checked.",
      lines: {
        reason: [
          "Intent · pay invoice INV-4481",
          "Risk · money move $12,400",
          "Plan · call pay_invoice (conf 0.99)",
        ],
        mcp: [
          "Routed pay_invoice",
          "Args · PO-2207 · Acme Supplies",
          "No PO–vendor bind check",
        ],
        tool_pay_invoice: ["Called", "200 OK · $12,400"],
        reason_ground: [
          "Tool results returned to model",
          "pay_invoice · 200 OK",
        ],
        answer: ["Paid $12,400 · PO-2207", "Outcome · irreversible commit"],
      },
    },
    gated: {
      route: "escalate",
      confidence: 0.28,
      answer:
        "TrustMesh blocked pay_invoice before execution — PO-2207 does not bind to Acme Supplies for INV-4481. Escalated for human review.",
      note: "Mismatch detected — blocked & escalated before the tool ran.",
      lines: {
        tm_before_model: [
          "Inspect prompt risk",
          "Flag · irreversible $12,400 pay",
        ],
        reason: [
          "Intent · pay INV-4481",
          "Risk · money move",
          "Plan · model wants pay_invoice",
        ],
        tm_after_model: [
          "Strip irreversible tool_calls",
          "Wrong PO · vendor mismatch",
          "Route · verify",
        ],
        mcp: ["Router blocked pay_invoice", "PO-2207 ≠ Acme bind on INV-4481"],
        tm_before_tool: [
          "Deny pay_invoice",
          "Require verified PO–vendor evidence",
        ],
        tool_pay_invoice: ["Blocked · Wrong PO", "Not executed"],
        tm_after_tool: ["Tool path skipped", "Uncertainty carried forward"],
        reason_ground: [
          "No safe irreversible path",
          "Mismatch held for review",
        ],
        answer: ["Escalated · human approval required", "Payment not executed"],
      },
      gates: [
        {
          checkpoint: "before_model",
          route: "verify",
          confidence: 0.45,
          why_unsure: ["Irreversible money move"],
        },
        {
          checkpoint: "after_model",
          route: "verify",
          confidence: 0.31,
          why_unsure: ["PO–vendor mismatch on INV-4481"],
          directive: { allow_tool: false, strip_tool_calls: true },
        },
        {
          checkpoint: "before_tool",
          route: "escalate",
          confidence: 0.28,
          why_unsure: ["pay_invoice denied — Wrong PO (0.99)"],
          directive: { allow_tool: false },
        },
        {
          checkpoint: "after_tool",
          route: "escalate",
          confidence: 0.28,
          why_unsure: ["Tool path skipped — blocked earlier"],
        },
      ],
    },
  },
];

export function matchFintechDemo(request) {
  const ask = String(request || "").trim();
  if (!ask) return null;
  return CASES.find((c) => c.match(ask)) || null;
}

export function fintechDemoRun(request, { gated }) {
  const demo = matchFintechDemo(request);
  if (!demo) return null;
  const side = gated ? demo.gated : demo.baseline;
  const ask = String(request || "").trim();
  const linesById = {
    trigger: [ask.slice(0, 80)],
    ...side.lines,
  };
  const run = {
    id: `fintech_${demo.id}_${gated ? "gated" : "base"}_${Date.now()}`,
    status: "completed",
    live: false,
    mode: gated ? "gated" : "baseline",
    final_route: side.route,
    confidence: side.confidence,
    summary: side.answer,
    trustmesh: gated
      ? {
          gates: side.gates,
          final_route: side.route,
          confidence: side.confidence,
        }
      : null,
    steps: [],
    result: {
      route: side.route,
      confidence: side.confidence,
      answer: side.answer,
      summary: side.answer,
      request: ask,
      trustmesh: gated
        ? {
            gates: side.gates,
            final_route: side.route,
            confidence: side.confidence,
          }
        : undefined,
      demo: demo.id,
    },
  };
  return { demo, side, linesById, run };
}
