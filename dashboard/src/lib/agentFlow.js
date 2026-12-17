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
  investigate: "#306385",
  tools: "#3cc4da",
  plan: "#8bbce2",
  answer: "#024d87",
};

/** Stable horizontal spine — same nodes every run. */
export const FLOW_TEMPLATE = [
  {
    id: "trigger",
    kind: "Trigger",
    title: "Ask the agent",
    caption: "Your question starts the run",
    hue: FLOW_HUES.trigger,
  },
  {
    id: "investigate",
    kind: "Investigate",
    title: "Think & explore",
    caption: "Trace how the agent reasons",
    hue: FLOW_HUES.investigate,
  },
  {
    id: "tools",
    kind: "Tools",
    title: "Call platform tools",
    caption: "Inspect, verify, gather evidence",
    hue: FLOW_HUES.tools,
  },
  {
    id: "plan",
    kind: "Plan",
    title: "Keep a plan",
    caption: "Steps the agent is working through",
    hue: FLOW_HUES.plan,
  },
  {
    id: "answer",
    kind: "Answer",
    title: "Respond",
    caption: "Final answer and follow-ups",
    hue: FLOW_HUES.answer,
  },
];

export function deriveFlow(
  run,
  { prompt = "", live = false, busy = false } = {},
) {
  const thinkRows = stepsToThinkRows(run?.steps || []);
  const tools = stepsToToolChips(run?.steps || []);
  const chunks = extractContextChunks(run);
  const plan = extractPlan(run);
  const answer = extractAnswer(run);
  const questions = extractQuestions(run);
  const started = Boolean(prompt || run);
  const finished = started && !live && !busy;

  const status = {
    trigger: "idle",
    investigate: "idle",
    tools: "idle",
    plan: "idle",
    answer: "idle",
  };

  if (!started) {
    return {
      nodes: FLOW_TEMPLATE.map((n) => ({ ...n, status: status[n.id] })),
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
      },
    };
  }

  status.trigger = "done";

  if (live) {
    if (answer) {
      status.investigate = "done";
      status.tools = tools.length ? "done" : "skipped";
      status.plan = plan.length ? "done" : "skipped";
      status.answer = "running";
    } else if (plan.length) {
      status.investigate = "done";
      status.tools = tools.length ? "done" : "skipped";
      status.plan = "running";
    } else if (tools.length || chunks.length) {
      status.investigate = thinkRows.length ? "done" : "done";
      status.tools = "running";
    } else {
      status.investigate = "running";
    }
  } else if (finished) {
    status.investigate = thinkRows.length ? "done" : "skipped";
    status.tools = tools.length || chunks.length ? "done" : "skipped";
    status.plan = plan.length ? "done" : "skipped";
    status.answer = "done";
  }

  const activeId =
    FLOW_TEMPLATE.map((n) => n.id).find((id) => status[id] === "running") ||
    (finished ? "answer" : "investigate");

  return {
    nodes: FLOW_TEMPLATE.map((n) => ({ ...n, status: status[n.id] })),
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
    },
  };
}
