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

export function extractAnswer(run) {
  if (!run) return "";
  if (run.result?.answer) return String(run.result.answer);
  const answerStep = [...(run.steps || [])]
    .reverse()
    .find((s) => s.kind === "answer");
  if (answerStep?.note) return String(answerStep.note);
  if (run.summary && !String(run.summary).startsWith("status="))
    return String(run.summary);
  return "";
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
