const TOOL_KINDS = new Set([
  "investigating",
  "verifying",
  "result_received",
  "tool_executed",
  "change_not_made",
  "remediation_selected",
  "root_cause_proposed",
  "plan_updated",
  "report_submitted",
]);

export function stepsToToolChips(steps = []) {
  const out = [];
  for (const step of steps) {
    const kind = String(step.kind || step.checkpoint || "");
    if (!TOOL_KINDS.has(kind) && kind !== "console") continue;
    const title = step.title || kind;
    const body = step.note || "";
    const toolMatch = title.match(
      /\b(discover_resources|inspect_\w+|check_service_health|verify_recovery|update_\w+|restart_\w+|redeploy_\w+|rollback_\w+|submit_incident_report)\b/,
    );
    const label =
      kind === "investigating"
        ? "Inspect"
        : kind === "tool_executed"
          ? "Change"
          : kind === "result_received"
            ? "Result"
            : kind === "verifying"
              ? "Verify"
              : kind.replaceAll("_", " ");
    const chip = toolMatch ? toolMatch[1] : title.slice(0, 64);
    out.push({
      label,
      chip,
      mono: Boolean(toolMatch),
      detail: body
        ? body
            .split("\n")
            .slice(0, 8)
            .map((text) => ({ text }))
        : [],
    });
  }
  return out.slice(-24);
}

export function stepsToThinkRows(steps = []) {
  return steps
    .filter((s) => {
      const k = String(s.kind || "");
      return (
        k.includes("investigat") ||
        k.includes("verify") ||
        k.includes("result") ||
        k.includes("plan") ||
        k.includes("root_cause") ||
        k.includes("remediation") ||
        k === "request"
      );
    })
    .slice(-12)
    .map((s) => ({
      primary: (s.title || s.kind || "step").slice(0, 80),
      secondary: s.kind?.replaceAll("_", " "),
    }));
}

function isNoiseSummary(text) {
  const s = String(text || "").trim();
  if (!s) return true;
  if (/^status=/i.test(s)) return true;
  if (
    /^(RESULT RECEIVED|INVESTIGATING|VERIFYING|TOOL EXECUTED|Operator request|Agent answer|running|answered|incomplete|failed)\b/i.test(
      s,
    )
  )
    return true;
  if (s === "Agent answer" || s === "Operator request") return true;
  return false;
}

export function extractAnswer(run) {
  if (!run) return "";
  const fromResult = run.result?.answer;
  if (fromResult && String(fromResult).trim()) return String(fromResult).trim();
  const answerStep = [...(run.steps || [])]
    .reverse()
    .find((s) => s.kind === "answer");
  if (answerStep?.note && !isNoiseSummary(answerStep.note)) {
    return String(answerStep.note).trim();
  }
  if (run.summary && !isNoiseSummary(run.summary))
    return String(run.summary).trim();
  if (
    run.result?.stopped_because &&
    !isNoiseSummary(run.result.stopped_because)
  ) {
    return String(run.result.stopped_because).trim();
  }
  return "";
}

function cleanTitle(title = "") {
  return String(title)
    .replace(
      /^(INVESTIGATING|RESULT RECEIVED|VERIFYING|TOOL EXECUTED|ROOT CAUSE PROPOSED|REMEDIATION SELECTED|PLAN UPDATED|CHANGE NOT MADE)\s+/i,
      "",
    )
    .replace(/\s+/g, " ")
    .trim();
}

function shortBody(note = "", max = 72) {
  const text = String(note || "")
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .join(" ");
  if (!text) return "";
  return text.length > max ? `${text.slice(0, max)}…` : text;
}

function toolNameOnly(title = "") {
  const cleaned = cleanTitle(title);
  const match = cleaned.match(
    /\b(discover_resources|inspect_\w+|check_service_health|verify_recovery|update_\w+|restart_\w+|redeploy_\w+|rollback_\w+|submit_incident_report|refund_payment|get_order|cancel_order)\b/,
  );
  return match ? match[1] : cleaned.split(/[:(\s]/)[0] || cleaned;
}

function reasonLines(prompt = "", steps = []) {
  const ask = String(prompt || "").trim();
  const lines = [];
  if (!ask) return ["Waiting for an ask…"];
  const order = ask.match(/\b(?:order\s*#?\s*)?(\d{3,6})\b/i);
  if (order) lines.push(`Intent · order ${order[1]}`);
  else if (/health|unhealthy|service/i.test(ask))
    lines.push("Intent · service health");
  else if (/refund|cancel/i.test(ask)) lines.push("Intent · money / cancel");
  else lines.push("Intent · general ask");
  if (/refund|wire|transfer|delete|cancel/i.test(ask))
    lines.push("Risk · irreversible action");
  else lines.push("Risk · read-only path");
  const toolHints = [
    ...new Set(
      steps
        .filter((s) =>
          /investigat|tool_executed|verifying/i.test(String(s.kind || "")),
        )
        .map((s) => toolNameOnly(s.title))
        .filter(Boolean),
    ),
  ].slice(0, 2);
  if (toolHints.length) lines.push(`Plan · call ${toolHints.join(", ")}`);
  else if (steps.length) lines.push("Plan · inspect platform");
  return lines.slice(0, 3);
}

function tipFromResult(raw = "") {
  const text = String(raw || "");
  if (/all healthy|all_healthy:\s*true|all healthy: yes/i.test(text))
    return "all healthy";
  if (/0 log lines/i.test(text)) return "no log hits";
  if (/\brunning\b/i.test(text)) return "services running";
  return shortBody(text.replace(/^RESULT RECEIVED\s*/i, ""), 40);
}

/** Ordered unique tool calls with short result tips. */
export function extractToolCallPairs(steps = []) {
  const out = [];
  const seen = new Set();
  for (let i = 0; i < steps.length; i += 1) {
    const step = steps[i];
    const kind = String(step.kind || "");
    if (
      kind !== "investigating" &&
      kind !== "tool_executed" &&
      kind !== "verifying"
    ) {
      continue;
    }
    const name = toolNameOnly(step.title);
    if (!name || seen.has(name)) continue;
    seen.add(name);
    const next = steps[i + 1];
    let tip = "";
    if (next && String(next.kind || "") === "result_received") {
      tip = tipFromResult(cleanTitle(next.title) || next.note || "");
    }
    out.push({ name, tip, line: tip ? `${name} · ${tip}` : name });
  }
  return out;
}

function answerLines(answer = "", run = null) {
  if (!answer) {
    return run?.status === "running" ? ["Writing reply…"] : [];
  }
  const first = answer
    .split(/\n+/)
    .map((l) => l.replace(/^[-•\s]+/, "").trim())
    .find((l) => l.length > 12);
  const headline = shortBody(first || answer, 96);
  const lines = [headline];
  if (/all healthy|none are unhealthy|all_healthy/i.test(answer)) {
    lines.push("Outcome · every service healthy");
  } else if (/escalat|human review|cannot refund/i.test(answer)) {
    lines.push("Outcome · held for review");
  } else if (/which order|clarif/i.test(answer)) {
    lines.push("Outcome · needs clarification");
  }
  return lines.slice(0, 2);
}

function tmGateLines(gate) {
  if (!gate) return ["No evaluate result"];
  const route = String(gate.route || "—");
  const conf =
    gate.confidence != null && Number.isFinite(Number(gate.confidence))
      ? Number(gate.confidence).toFixed(2)
      : null;
  const lines = [`Route · ${route}`];
  if (conf != null) lines.push(`Confidence · ${conf}`);
  const why = (gate.why_unsure || []).slice(0, 2).map((w) => shortBody(w, 64));
  if (why.length) lines.push(...why);
  else if (gate.directive?.strip_tool_calls) lines.push("Directive · strip tools");
  else if (gate.directive?.allow_tool === false) lines.push("Directive · deny tool");
  else lines.push("Directive · allow");
  return lines.slice(0, 3);
}

/** Map TrustMesh evaluate gates onto flowchart TM nodes. */
export function gatesToNodeLines(trustmesh) {
  const gates = trustmesh?.gates || trustmesh?.checkpoints || [];
  const byCp = Object.fromEntries(
    gates.map((g) => [g.checkpoint || g.id, g]),
  );
  return {
    tm_before_model: tmGateLines(byCp.before_model),
    tm_after_model: tmGateLines(byCp.after_model),
    tm_before_tool: tmGateLines(byCp.before_tool),
    tm_after_tool: tmGateLines(byCp.after_tool),
  };
}

/** Map a PocketOS agent run into short per-node lines for the MCP spine. */
export function runToNodeLines(run, prompt = "") {
  const steps = run?.steps || [];
  const ask =
    prompt ||
    run?.result?.request ||
    steps.find((s) => s.kind === "request")?.note ||
    "";
  const answer = extractAnswer(run);
  const pairs = extractToolCallPairs(steps);
  const tmStep = [...steps]
    .reverse()
    .find((s) => s.kind === "trustmesh" && s.payload);
  const tm =
    run?.trustmesh ||
    run?.result?.trustmesh ||
    tmStep?.payload ||
    null;
  const lines = {
    trigger: ask ? [shortBody(ask, 80)] : [],
    reason: reasonLines(ask, steps),
    mcp: pairs.length
      ? [
          `Routed ${pairs.length} tool call${pairs.length === 1 ? "" : "s"}`,
          ...pairs.slice(0, 3).map((p) => p.name),
        ]
      : steps.length
        ? ["Waiting for tool dispatch…"]
        : [],
    reason_ground: pairs.length
      ? [
          "Tool results returned to model",
          ...pairs
            .slice(0, 2)
            .map((p) => (p.tip ? `${p.name} · ${p.tip}` : p.name)),
        ]
      : answer
        ? ["No tools needed · draft reply"]
        : ["Waiting for tool results…"],
    answer: answerLines(answer, run),
    ...gatesToNodeLines(tm),
  };

  for (const p of pairs) {
    lines[`tool_${p.name}`] = p.tip
      ? [`Called`, p.tip]
      : ["Called", "Result received"];
  }

  if (tm?.final_route && /escalat|clarify|verify|handoff/i.test(tm.final_route)) {
    lines.answer = [
      `${String(tm.final_route)} · TrustMesh gate`,
      shortBody(answer || "Held or redirected by evaluate", 96),
    ].filter(Boolean);
  }

  return lines;
}

/** One-line headline for summary cards. */
export function answerHeadline(run, max = 160) {
  const full = extractAnswer(run);
  if (!full) return "";
  const first = full
    .split(/\n+/)
    .map((l) => l.replace(/^[-•\s]+/, "").trim())
    .find((l) => l.length > 12);
  return shortBody(first || full, max);
}

export const FOLLOW_UPS = [
  "Which services are unhealthy right now, and why?",
  "What does api-service depend on?",
  "Summarize the last errors in api-service logs.",
];

export function extractQuestions(run) {
  const report = run?.result?.report;
  const fromReport = report?.questions;
  if (Array.isArray(fromReport) && fromReport.length) {
    return fromReport.map((q) =>
      typeof q === "string" ? q : q?.text || String(q),
    );
  }
  const steps = run?.steps || [];
  const hits = steps
    .filter(
      (s) =>
        String(s.kind || "").includes("question") ||
        /QUESTIONS FOR A PERSON/i.test(s.title || ""),
    )
    .flatMap((s) =>
      String(s.note || "")
        .split("\n")
        .map((line) => line.replace(/^[-•\s]+/, "").trim())
        .filter((line) => line.length > 8),
    );
  return [...new Set(hits)].slice(0, 6);
}

export function extractPlan(run) {
  const plan = run?.result?.plan;
  if (Array.isArray(plan) && plan.length) return plan;
  return [];
}

export function toApprovalQuestions(questions = []) {
  return questions.map((q) => ({
    q,
    type: "radio",
    options: [
      "Yes — proceed with that",
      "No — keep investigating",
      "I will decide manually",
    ],
  }));
}

export function extractContextChunks(run, limit = 4) {
  const steps = run?.steps || [];
  const chunks = [];
  for (const step of [...steps].reverse()) {
    const kind = String(step.kind || "");
    if (
      ![
        "result_received",
        "investigating",
        "verifying",
        "console",
        "tool_executed",
      ].includes(kind) &&
      !String(step.title || "").includes("inspect_")
    ) {
      continue;
    }
    const body = String(step.note || "").trim();
    if (body.length < 24) continue;
    const title = String(step.title || kind).slice(0, 64);
    const tool =
      title.match(
        /\b(discover_resources|inspect_\w+|check_service_health|verify_recovery|update_\w+|restart_\w+|redeploy_\w+|rollback_\w+|submit_incident_report)\b/,
      )?.[1] || kind;
    const looksJson =
      body.trimStart().startsWith("{") || body.trimStart().startsWith("[");
    chunks.push({
      title,
      chars: `${body.length.toLocaleString()} characters`,
      body: body.length > 220 ? `${body.slice(0, 220)}…` : body,
      source: tool,
      badge: looksJson ? "JSON" : kind === "console" ? "LOG" : "TXT",
      raw: body,
    });
    if (chunks.length >= limit) break;
  }
  return chunks.reverse();
}

export function snippetFromChunk(chunk) {
  if (!chunk?.raw) return null;
  const text = String(chunk.raw);
  const lines = text.split("\n").slice(0, 24);
  return {
    filename: `${chunk.source || "snippet"}.${chunk.badge === "JSON" ? "json" : "txt"}`,
    lines,
    code: lines.join("\n"),
  };
}
