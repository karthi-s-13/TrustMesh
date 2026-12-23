import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../lib/api";
import { getToken } from "../lib/session";
import {
  FLOW_BASELINE,
  FLOW_GATED,
  MCP_TOOL_LEAVES,
  deriveFlow,
  snapshotOutcome,
} from "../lib/agentFlow";
import {
  answerHeadline,
  extractAnswer,
  runToNodeLines,
} from "../lib/agentView";
import { fintechDemoRun } from "../fixtures/fintechDemo";
import AgentFlowchart from "../components/agent/AgentFlowchart";
import ApiKeyModal from "../components/agent/ApiKeyModal";
import OrgKitWizard from "../components/agent/OrgKitWizard";
import RunSummary from "../components/agent/RunSummary";

const TM_KEY_STORAGE = "trustmesh_demo_api_key";
const TERMINAL = new Set([
  "answered",
  "completed",
  "failed",
  "incomplete",
  "done",
]);

function readStoredKey() {
  try {
    return sessionStorage.getItem(TM_KEY_STORAGE) || "";
  } catch {
    return "";
  }
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function humanOutcomeNote(run, request, fallback) {
  const headline = answerHeadline(run, 180) || extractAnswer(run);
  if (headline) return headline;
  const ask = String(request || "").trim();
  if (ask && ask.length <= 24) return `Finished your ask (“${ask}”).`;
  return fallback || "The agent finished this ask.";
}

function revealOrder(template, linesById) {
  const calledToolIds = new Set(
    MCP_TOOL_LEAVES.filter((t) => linesById[`tool_${t.tool}`]?.length).map(
      (t) => t.id,
    ),
  );
  const out = [];
  for (const node of template) {
    if (node.id === "trigger") continue;
    if (node.role === "tool") {
      if (calledToolIds.has(node.id)) out.push(node);
      else out.push({ ...node, __skip: true });
      continue;
    }
    out.push(node);
  }
  return out;
}

async function revealSpine({
  template,
  linesById,
  setStatusOverride,
  setActiveOverride,
  setStepHistory,
  cancelRef,
  lineMs = 650,
  holdMs = 850,
}) {
  const status = Object.fromEntries(template.map((n) => [n.id, "idle"]));
  status.trigger = "done";
  setStepHistory({
    trigger: linesById.trigger || [],
  });
  setStatusOverride({ ...status });
  setActiveOverride("trigger");
  await sleep(450);

  const sequence = revealOrder(template, linesById);

  for (const node of sequence) {
    if (cancelRef.current) return;
    if (node.__skip) {
      status[node.id] = "skipped";
      setStatusOverride({ ...status });
      continue;
    }

    status[node.id] = "running";
    setStatusOverride({ ...status });
    setActiveOverride(node.id);

    const lines = linesById[node.id] || [];
    const acc = [];
    if (!lines.length) {
      setStepHistory((prev) => ({
        ...prev,
        [node.id]:
          node.id === "reason_ground"
            ? ["Tool results returned to model"]
            : ["Working…"],
      }));
      await sleep(holdMs);
    } else {
      for (const line of lines) {
        if (cancelRef.current) return;
        acc.push(line);
        setStepHistory((prev) => ({ ...prev, [node.id]: [...acc] }));
        await sleep(node.role === "tool" ? lineMs * 0.85 : lineMs);
      }
      await sleep(node.id === "reason_ground" ? holdMs + 200 : holdMs);
    }

    status[node.id] = "done";
    setStatusOverride({ ...status });
    setActiveOverride(null);
    await sleep(260);
  }
}

export default function LiveAgent() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [runId, setRunId] = useState(null);
  const [prompt, setPrompt] = useState("");
  const [draft, setDraft] = useState("");
  const [run, setRun] = useState(null);

  const [trustmeshEnabled, setTrustmeshEnabled] = useState(false);
  const [apiKeyModal, setApiKeyModal] = useState(false);
  const [kitWizard, setKitWizard] = useState(false);
  const [inserting, setInserting] = useState(false);
  const [baselineOutcome, setBaselineOutcome] = useState(null);
  const [gatedOutcome, setGatedOutcome] = useState(null);

  const [statusOverride, setStatusOverride] = useState(null);
  const [activeOverride, setActiveOverride] = useState(null);
  const [stepHistory, setStepHistory] = useState({});
  const cancelRef = useRef(false);

  const live = Boolean(run?.live || run?.status === "running");
  const baseFlow = useMemo(
    () =>
      deriveFlow(run, {
        prompt,
        live: live && !statusOverride,
        busy: busy && !statusOverride,
        trustmesh: trustmeshEnabled,
      }),
    [run, prompt, live, busy, trustmeshEnabled, statusOverride],
  );

  const flow = useMemo(() => {
    if (!statusOverride) return baseFlow;
    const template = trustmeshEnabled ? FLOW_GATED : FLOW_BASELINE;
    return {
      ...baseFlow,
      activeId: activeOverride,
      nodes: template.map((n) => ({
        ...n,
        status: statusOverride[n.id] || "idle",
      })),
    };
  }, [baseFlow, statusOverride, activeOverride, trustmeshEnabled]);

  const { route, confidence } = flow.payload;

  const runTerminal = Boolean(run && TERMINAL.has(String(run.status || "")));
  const finished = !busy && runTerminal && !statusOverride;

  const stepLinesById = useMemo(() => {
    const out = {};
    flow.nodes.forEach((node) => {
      if (node.status === "idle") {
        out[node.id] = [];
        return;
      }
      out[node.id] = stepHistory[node.id] || [];
    });
    return out;
  }, [flow.nodes, stepHistory]);

  useEffect(() => {
    if (!finished || trustmeshEnabled || !run) return;
    setBaselineOutcome(
      snapshotOutcome(run, {
        prompt,
        note: humanOutcomeNote(run, prompt),
      }),
    );
  }, [finished, trustmeshEnabled, run, prompt]);

  async function runFintechDemo(request, { gated }) {
    const pack = fintechDemoRun(request, { gated });
    if (!pack) return null;

    const template = gated ? FLOW_GATED : FLOW_BASELINE;
    setRunId(pack.run.id);
    setRun({ ...pack.run, status: "running", live: true });
    setStepHistory({
      trigger: pack.linesById.trigger || [request.slice(0, 80)],
      ...(gated
        ? { tm_before_model: ["Evaluate · before_model…"] }
        : { reason: ["Model working…"] }),
    });

    const waiting = Object.fromEntries(
      template.map((n) => [n.id, n.id === "trigger" ? "done" : "idle"]),
    );
    if (gated) {
      waiting.tm_before_model = "running";
      setActiveOverride("tm_before_model");
    } else {
      waiting.reason = "running";
      setActiveOverride("reason");
    }
    setStatusOverride({ ...waiting });

    await sleep(gated ? 1400 : 1100);
    if (cancelRef.current) return null;

    await revealSpine({
      template,
      linesById: pack.linesById,
      setStatusOverride,
      setActiveOverride,
      setStepHistory,
      cancelRef,
      lineMs: gated ? 900 : 850,
      holdMs: gated ? 1200 : 1100,
    });

    const finishedRun = { ...pack.run, status: "completed", live: false };
    setRun(finishedRun);
    const outcome = snapshotOutcome(finishedRun, {
      prompt: request,
      note: pack.side.note || pack.side.answer,
    });
    if (gated) setGatedOutcome(outcome);
    else setBaselineOutcome(outcome);
    setStatusOverride(null);
    setActiveOverride(null);
    return finishedRun;
  }

  async function runBaseline(request) {
    if (fintechDemoRun(request, { gated: false })) {
      return runFintechDemo(request, { gated: false });
    }

    setStatusOverride(null);
    setActiveOverride(null);
    setStepHistory({
      trigger: [request.slice(0, 80)],
      reason: ["Model working…"],
    });

    let started;
    try {
      started = await api.startLiveAsk(getToken(), { request });
    } catch (apiErr) {
      setError(String(apiErr.message || apiErr));
      return null;
    }
    if (!started?.run_id) {
      setError("Live ask did not return a run id");
      return null;
    }
    setRunId(started.run_id);

    const waiting = Object.fromEntries(
      FLOW_BASELINE.map((n) => [n.id, n.id === "trigger" ? "done" : "idle"]),
    );
    waiting.reason = "running";
    setStatusOverride({ ...waiting });
    setActiveOverride("reason");

    let latest = null;
    for (let i = 0; i < 150; i += 1) {
      if (cancelRef.current) break;
      try {
        latest = await api.getRun(getToken(), started.run_id);
      } catch (err) {
        setError(String(err.message || err));
        await sleep(600);
        continue;
      }
      setRun(latest);
      if (TERMINAL.has(String(latest.status || ""))) break;
      await sleep(500);
    }

    if (latest && !TERMINAL.has(String(latest.status || ""))) {
      try {
        latest = await api.getRun(getToken(), started.run_id);
        setRun(latest);
      } catch {
        /* keep last */
      }
    }

    if (!latest) return null;

    const mapped = runToNodeLines(latest, request);
    await revealSpine({
      template: FLOW_BASELINE,
      linesById: mapped,
      setStatusOverride,
      setActiveOverride,
      setStepHistory,
      cancelRef,
      lineMs: 750,
      holdMs: 1100,
    });

    setBaselineOutcome(
      snapshotOutcome(latest, {
        prompt: request,
        note: humanOutcomeNote(latest, request),
      }),
    );
    setStatusOverride(null);
    setActiveOverride(null);
    return latest;
  }

  async function runGated(request) {
    if (fintechDemoRun(request, { gated: true })) {
      return runFintechDemo(request, { gated: true });
    }

    setStatusOverride(null);
    setActiveOverride(null);
    setStepHistory({
      trigger: [request.slice(0, 80)],
      tm_before_model: ["Evaluate · before_model…"],
      reason: ["Model working…"],
    });

    let started;
    try {
      started = await api.startLiveAsk(getToken(), {
        request,
        gate: true,
      });
    } catch (apiErr) {
      setError(String(apiErr.message || apiErr));
      return null;
    }
    if (!started?.run_id) {
      setError("Gated live ask did not return a run id");
      return null;
    }
    setRunId(started.run_id);

    const waiting = Object.fromEntries(
      FLOW_GATED.map((n) => [n.id, n.id === "trigger" ? "done" : "idle"]),
    );
    waiting.tm_before_model = "running";
    setStatusOverride({ ...waiting });
    setActiveOverride("tm_before_model");

    let latest = null;
    for (let i = 0; i < 180; i += 1) {
      if (cancelRef.current) break;
      try {
        latest = await api.getRun(getToken(), started.run_id);
      } catch (err) {
        setError(String(err.message || err));
        await sleep(600);
        continue;
      }
      setRun(latest);
      if (TERMINAL.has(String(latest.status || ""))) break;
      await sleep(500);
    }

    if (latest && !TERMINAL.has(String(latest.status || ""))) {
      try {
        latest = await api.getRun(getToken(), started.run_id);
        setRun(latest);
      } catch {
        /* keep last */
      }
    }

    if (!latest) return null;

    for (let i = 0; i < 20; i += 1) {
      const tm =
        latest.trustmesh ||
        latest.result?.trustmesh ||
        [...(latest.steps || [])]
          .reverse()
          .find((s) => s.kind === "trustmesh" && s.payload)?.payload;
      if (tm?.gates?.length) break;
      await sleep(400);
      try {
        latest = await api.getRun(getToken(), started.run_id);
        setRun(latest);
      } catch {
        break;
      }
    }

    const mapped = runToNodeLines(latest, request);
    await revealSpine({
      template: FLOW_GATED,
      linesById: mapped,
      setStatusOverride,
      setActiveOverride,
      setStepHistory,
      cancelRef,
      lineMs: 700,
      holdMs: 900,
    });

    setGatedOutcome(
      snapshotOutcome(latest, {
        prompt: request,
        note: humanOutcomeNote(latest, request),
      }),
    );
    setStatusOverride(null);
    setActiveOverride(null);
    return latest;
  }

  async function start(text, { gated = trustmeshEnabled } = {}) {
    const request = String(text || "").trim();
    if (!request) return;
    cancelRef.current = true;
    await sleep(20);
    cancelRef.current = false;

    setBusy(true);
    setError("");
    setPrompt(request);
    setDraft(request);
    setRun(null);
    setRunId(null);
    setStatusOverride(null);
    setActiveOverride(null);
    setStepHistory({});

    try {
      if (gated) await runGated(request);
      else await runBaseline(request);
    } catch (err) {
      setError(String(err.message || err));
      setStatusOverride(null);
    } finally {
      setBusy(false);
      setActiveOverride(null);
    }
  }

  function onAddTrustmesh() {
    if (trustmeshEnabled) {
      setTrustmeshEnabled(false);
      setInserting(false);
      setStatusOverride(null);
      setActiveOverride(null);
      return;
    }
    if (readStoredKey()) setKitWizard(true);
    else setApiKeyModal(true);
  }

  function onApiKeyContinue(key) {
    try {
      sessionStorage.setItem(TM_KEY_STORAGE, key);
    } catch {
      /* ignore */
    }
    setApiKeyModal(false);
    setKitWizard(true);
  }

  function onKitComplete() {
    setKitWizard(false);
    setTrustmeshEnabled(true);
    setInserting(true);
    window.setTimeout(() => setInserting(false), 750);
    const text = draft.trim() || prompt.trim();
    if (text) {
      window.setTimeout(() => start(text, { gated: true }), 800);
    }
  }

  const showSummary = finished && Boolean(run);

  return (
    <div className="live-viewport flex flex-col flex-1 min-h-0 w-full max-w-none">
      <div className="live-page-head">
        <div className="live-page-head-main min-w-0">
          <h2 className="font-headline text-title-lg text-light-on-surface truncate">
            Checkpoint Execution Pipeline
          </h2>
        </div>
        <div className="live-page-head-actions shrink-0">
          <button
            type="button"
            className={`tm-inject-btn${trustmeshEnabled ? " on" : ""}`}
            onClick={onAddTrustmesh}
            disabled={busy || live}
          >
            <span className="tm-inject-mark" aria-hidden>
              TM
            </span>
            <span>
              {trustmeshEnabled ? "TrustMesh on · remove" : "Add TrustMesh"}
            </span>
          </button>
          <span className="font-mono text-mono-sm text-congress-blue tabular-nums">
            {busy || live
              ? `ACTIVE · ${flow.activeId || "—"}`
              : `${flow.nodes.length} NODES`}
          </span>
        </div>
      </div>

      <section
        aria-label="Agent flowchart"
        className="live-flow-panel flex flex-col flex-1 min-h-0 w-full max-w-none bg-steel-surface dotted-steel-canvas overflow-hidden"
      >
        <div className="live-flow-stage flex-1 min-h-0 min-w-0 w-full">
          <AgentFlowchart
            nodes={flow.nodes}
            activeId={flow.activeId}
            draft={draft}
            onDraftChange={setDraft}
            onSubmit={(text) => start(text)}
            disabled={busy || live}
            inserting={inserting}
            stepLinesById={stepLinesById}
          />
        </div>

        {showSummary ? (
          <div className="live-summary-wrap shrink-0">
            <RunSummary
              prompt={prompt}
              trustmesh={trustmeshEnabled}
              baseline={baselineOutcome}
              gated={gatedOutcome}
              route={
                run?.final_route ||
                route ||
                gatedOutcome?.route ||
                baselineOutcome?.route
              }
              confidence={
                confidence ??
                gatedOutcome?.confidence ??
                baselineOutcome?.confidence
              }
              run={run}
            />
          </div>
        ) : null}
      </section>

      {error ? (
        <p
          className="font-body text-label-sm text-light-error shrink-0 px-3 py-1"
          role="alert"
        >
          {error}
        </p>
      ) : null}

      <ApiKeyModal
        open={apiKeyModal}
        onCancel={() => setApiKeyModal(false)}
        onContinue={onApiKeyContinue}
      />
      <OrgKitWizard
        open={kitWizard}
        onCancel={() => setKitWizard(false)}
        onComplete={onKitComplete}
      />
    </div>
  );
}
