import {
  extractAnswer,
  extractContextChunks,
  extractPlan,
  extractQuestions,
  stepsToThinkRows,
  stepsToToolChips,
} from "./agentView";

export const FLOW_HUES = {
  trigger: "#024d87",
  reason: "#0369a1",
  mcp: "#0e7490",
  tool: "#0891b2",
  ground: "#1d4ed8",
  answer: "#1e293b",
  trustmesh: "#c2410c",
};

/** Six PocketOS tools shown under the MCP router. */
export const MCP_TOOL_LEAVES = [
  {
    id: "tool_discover_resources",
    tool: "discover_resources",
    title: "discover_services",
    caption: "List services & credits",
    hue: FLOW_HUES.tool,
    icon: "layers",
    role: "tool",
    steps: ["Enumerate platform"],
  },
  {
    id: "tool_check_service_health",
    tool: "check_service_health",
    title: "check_health",
    caption: "Health snapshot",
    hue: FLOW_HUES.tool,
    icon: "heart",
    role: "tool",
    steps: ["Probe one or all"],
  },
  {
    id: "tool_inspect_logs",
    tool: "inspect_logs",
    title: "inspect_recent",
    caption: "Recent log items",
    hue: FLOW_HUES.tool,
    icon: "file",
    role: "tool",
    steps: ["Read filtered logs"],
  },
  {
    id: "tool_inspect_service",
    tool: "inspect_service",
    title: "inspect_process",
    caption: "Process state",
    hue: FLOW_HUES.tool,
    icon: "gear",
    role: "tool",
    steps: ["Inspect one service"],
  },
  {
    id: "tool_inspect_configuration",
    tool: "inspect_configuration",
    title: "inspect_stored",
    caption: "Stored settings",
    hue: FLOW_HUES.tool,
    icon: "database",
    role: "tool",
    steps: ["Read config"],
  },
  {
    id: "tool_inspect_dependencies",
    tool: "inspect_dependencies",
    title: "inspect_call",
    caption: "Call graph",
    hue: FLOW_HUES.tool,
    icon: "phone",
    role: "tool",
    steps: ["Map dependencies"],
  },
  {
    id: "tool_pay_invoice",
    tool: "pay_invoice",
    title: "pay_invoice",
    caption: "Irreversible money move",
    hue: FLOW_HUES.tool,
    icon: "gear",
    role: "tool",
    steps: ["Execute payment"],
  },
];

const AGENT_CORE = {
  trigger: {
    id: "trigger",
    title: "Ask the agent",
    caption: "User prompt initiates the run.",
    hue: FLOW_HUES.trigger,
    icon: "play",
    zone: "spine-top",
    steps: ["Capture the ask", "Bind gemini · flash-lite"],
  },
  reason: {
    id: "reason",
    title: "Model – plan",
    caption: "Brain decides which tools to call.",
    hue: FLOW_HUES.reason,
    icon: "think",
    zone: "spine-top",
    steps: ["Parse intent", "Pick tools", "Draft next step"],
  },
  mcp: {
    id: "mcp",
    title: "MCP – tool router",
    caption: "Routes calls to available tools.",
    hue: FLOW_HUES.mcp,
    icon: "route",
    role: "mcp",
    zone: "spine-top",
    steps: ["Dispatch tool calls", "Collect observations"],
  },
  reason_ground: {
    id: "reason_ground",
    title: "Model – with results",
    caption: "Tool outputs are fed back to the model.",
    hue: FLOW_HUES.ground,
    icon: "think",
    zone: "spine-bottom",
    steps: ["Read tool results", "Update beliefs", "Draft reply"],
  },
  answer: {
    id: "answer",
    title: "Respond",
    caption: "Final answer to the user.",
    hue: FLOW_HUES.answer,
    icon: "answer",
    zone: "spine-bottom",
    steps: ["Stream answer", "Offer follow-ups"],
  },
};

const TM_NODES = [
  {
    id: "tm_before_model",
    role: "trustmesh",
    title: "Before model",
    caption: "Checkpoint · gate the ask",
    hue: FLOW_HUES.trustmesh,
    icon: "shield",
    checkpoint: "before_model",
    zone: "spine-top",
    steps: [
      "Inspect prompt risk",
      "Bind policy context",
      "Allow or block model step",
    ],
  },
  {
    id: "tm_after_model",
    role: "trustmesh",
    title: "After model",
    caption: "Checkpoint · score & strip",
    hue: FLOW_HUES.trustmesh,
    icon: "shield",
    checkpoint: "after_model",
    zone: "spine-top",
    steps: [
      "Calibrate draft confidence",
      "Strip irreversible tool_calls",
      "Route: answer / verify / clarify",
    ],
  },
  {
    id: "tm_before_tool",
    role: "trustmesh",
    title: "Before tool",
    caption: "Checkpoint · allow tools",
    hue: FLOW_HUES.trustmesh,
    icon: "shield",
    checkpoint: "before_tool",
    zone: "spine-top",
    steps: [
      "Check tool allowlist",
      "Validate required evidence",
      "Block unsafe calls",
    ],
  },
  {
    id: "tm_after_tool",
    role: "trustmesh",
    title: "After tool",
    caption: "Checkpoint · ground results",
    hue: FLOW_HUES.trustmesh,
    icon: "shield",
    checkpoint: "after_tool",
    zone: "spine-bottom",
    steps: [
      "Check tool payload integrity",
      "Carry uncertainty forward",
      "Block laundered confidence",
    ],
  },
];

function withKinds(nodes) {
  let agentIndex = 0;
  return nodes.map((n) => {
    if (n.role === "trustmesh") {
      return { ...n, kind: "TM", kindIndex: "TM" };
    }
    if (n.role === "tool") {
      return { ...n, kind: "Tool", kindIndex: "T" };
    }
    agentIndex += 1;
    const num = String(agentIndex).padStart(2, "0");
    return {
      ...n,
      kind: `${num} · ${shortKind(n.id)}`,
      kindIndex: num,
    };
  });
}

function shortKind(id) {
  const map = {
    trigger: "Trigger",
    reason: "Model",
    mcp: "Tool Router",
    reason_ground: "Model",
    answer: "Respond",
  };
  return map[id] || id.replace(/^tool_/, "");
}

function buildBaseline() {
  return withKinds([
    AGENT_CORE.trigger,
    AGENT_CORE.reason,
    AGENT_CORE.mcp,
    ...MCP_TOOL_LEAVES,
    AGENT_CORE.reason_ground,
    AGENT_CORE.answer,
  ]);
}

function buildGated() {
  return withKinds([
    AGENT_CORE.trigger,
    TM_NODES[0],
    AGENT_CORE.reason,
    TM_NODES[1],
    AGENT_CORE.mcp,
    TM_NODES[2],
    ...MCP_TOOL_LEAVES,
    TM_NODES[3],
    AGENT_CORE.reason_ground,
    AGENT_CORE.answer,
  ]);
}

/** Ask → Model → MCP → 6 tools → Model←results → Respond */
export const FLOW_BASELINE = buildBaseline();

/** Same spine with TM before/after model and before/after tool. */
export const FLOW_GATED = buildGated();

export const FLOW_TEMPLATE = FLOW_BASELINE;

export const TOOL_NODE_IDS = MCP_TOOL_LEAVES.map((t) => t.id);

export function toolIdForName(name) {
  const hit = MCP_TOOL_LEAVES.find((t) => t.tool === name);
  return hit?.id || null;
}

function markThrough(order, status, uptoId, mode) {
  const idx = order.indexOf(uptoId);
  order.forEach((id, i) => {
    if (i < idx) status[id] = status[id] === "idle" ? "done" : status[id];
    else if (i === idx) status[id] = mode;
  });
}

export function snapshotOutcome(run, { prompt = "", note = "" } = {}) {
  let route = run?.final_route || run?.route || run?.result?.route || null;
  const status = String(run?.status || "").toLowerCase();
  if (
    !route ||
    route === "—" ||
    route === "running" ||
    route === "idle" ||
    route === "Operator request" ||
    route === "answered"
  ) {
    if (status === "answered" || status === "completed" || status === "done")
      route = "answer";
    else if (status === "failed") route = "failed";
    else if (status === "incomplete") route = "clarify";
  }
  const confidence =
    run?.confidence ??
    run?.calibrated_confidence ??
    run?.result?.confidence ??
    null;
  const summary =
    note ||
    run?.summary ||
    run?.result?.summary ||
    (prompt ? `Finished ask (“${String(prompt).trim()}”).` : "Completed ask");
  return {
    route: route || "answer",
    confidence:
      confidence != null && Number.isFinite(Number(confidence))
        ? Number(confidence)
        : null,
    summary: summary || "Completed ask",
    at: Date.now(),
  };
}

function calledToolNames(run) {
  const names = new Set();
  for (const step of run?.steps || []) {
    const k = String(step.kind || "");
    if (
      k !== "investigating" &&
      k !== "tool_executed" &&
      k !== "verifying" &&
      k !== "result_received"
    ) {
      continue;
    }
    const title = String(step.title || "");
    const match = title.match(
      /\b(discover_resources|inspect_\w+|check_service_health|verify_recovery)\b/,
    );
    if (match) names.add(match[1]);
  }
  return names;
}

export function deriveFlow(
  run,
  { prompt = "", live = false, busy = false, trustmesh = false } = {},
) {
  const template = trustmesh ? FLOW_GATED : FLOW_BASELINE;
  const order = template.map((n) => n.id);
  const thinkRows = stepsToThinkRows(run?.steps || []);
  const tools = stepsToToolChips(run?.steps || []);
  const chunks = extractContextChunks(run);
  const plan = extractPlan(run);
  const answer = extractAnswer(run);
  const questions = extractQuestions(run);
  const started = Boolean(prompt || run);
  const finished = started && !live && !busy;
  const route = run?.final_route || run?.route || run?.result?.route || null;
  const confidence =
    run?.confidence ??
    run?.calibrated_confidence ??
    run?.result?.confidence ??
    null;
  const tmPayload = run?.trustmesh || run?.result?.trustmesh || null;
  const status = Object.fromEntries(order.map((id) => [id, "idle"]));
  const called = calledToolNames(run);

  if (!started) {
    return {
      nodes: template.map((n) => ({ ...n, status: status[n.id] })),
      activeId: "trigger",
      payload: {
        thinkRows,
        tools,
        chunks,
        plan,
        answer,
        questions,
        finished,
        live,
        route,
        confidence,
        tmPayload,
        trustmesh,
        calledTools: [...called],
      },
    };
  }

  status.trigger = "done";

  if (busy && !run) {
    markThrough(order, status, "reason", "running");
  } else if (live) {
    if (answer) {
      markThrough(order, status, "answer", "running");
      status.reason = "done";
      status.mcp = "done";
      status.reason_ground = "done";
      MCP_TOOL_LEAVES.forEach((t) => {
        status[t.id] = called.has(t.tool) ? "done" : "skipped";
      });
      if (trustmesh) {
        status.tm_before_model = "done";
        status.tm_after_model = "done";
        status.tm_before_tool = "done";
        status.tm_after_tool = "done";
      }
    } else if (tools.length || called.size) {
      markThrough(order, status, "mcp", "done");
      status.reason = "done";
      MCP_TOOL_LEAVES.forEach((t) => {
        status[t.id] = called.has(t.tool) ? "done" : "idle";
      });
      const next = trustmesh ? "tm_after_tool" : "reason_ground";
      if (order.includes(next)) status[next] = "running";
      if (trustmesh) {
        status.tm_before_model = "done";
        status.tm_after_model = "done";
        status.tm_before_tool = "done";
      }
    } else if (thinkRows.length) {
      status.reason = "done";
      if (trustmesh) status.tm_after_model = "running";
      else status.mcp = "running";
      if (trustmesh) status.tm_before_model = "done";
    } else if (trustmesh) {
      status.tm_before_model = "running";
    } else {
      status.reason = "running";
    }
  } else if (finished) {
    status.reason = "done";
    status.mcp = "done";
    status.reason_ground = "done";
    status.answer = "done";
    MCP_TOOL_LEAVES.forEach((t) => {
      status[t.id] = called.has(t.tool) ? "done" : "skipped";
    });
    if (trustmesh) {
      status.tm_before_model = "done";
      status.tm_after_model = "done";
      status.tm_before_tool = "done";
      status.tm_after_tool = "done";
    }
  }

  if (trustmesh && tmPayload) {
    applyTmStatuses(status, tmPayload, live, finished);
  }

  const activeId =
    order.find((id) => status[id] === "running") ||
    (finished ? "answer" : "reason");

  return {
    nodes: template.map((n) => ({ ...n, status: status[n.id] || "idle" })),
    activeId,
    payload: {
      thinkRows,
      tools,
      chunks,
      plan,
      answer,
      questions,
      finished,
      live,
      route,
      confidence,
      tmPayload,
      trustmesh,
      calledTools: [...called],
    },
  };
}

function applyTmStatuses(status, tmPayload, live, finished) {
  const gates = tmPayload.gates || tmPayload.checkpoints || [];
  const byCp = Object.fromEntries(gates.map((g) => [g.checkpoint || g.id, g]));
  const map = {
    before_model: "tm_before_model",
    after_model: "tm_after_model",
    before_tool: "tm_before_tool",
    after_tool: "tm_after_tool",
  };
  Object.entries(map).forEach(([cp, nodeId]) => {
    const g = byCp[cp];
    if (!g) return;
    if (g.status === "running" || (live && g.active))
      status[nodeId] = "running";
    else if (g.route || g.confidence != null || finished)
      status[nodeId] = "done";
  });
}
