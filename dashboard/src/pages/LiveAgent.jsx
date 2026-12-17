import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import { getToken } from "../lib/session";
import { deriveFlow } from "../lib/agentFlow";
import {
  FOLLOW_UPS,
  snippetFromChunk,
  toApprovalQuestions,
} from "../lib/agentView";
import AgentFlowchart from "../components/agent/AgentFlowchart";
import NodeProcess from "../components/agent/NodeProcess";
import LoadingState from "../components/agent/LoadingState";
import ThinkingTrace from "../components/agent/ThinkingTrace";
import ToolChips from "../components/agent/ToolChips";
import StreamingAnswer from "../components/agent/StreamingAnswer";
import AgentAsk from "../components/agent/AgentAsk";
import ApprovalCard from "../components/agent/ApprovalCard";
import TaskPlan from "../components/agent/TaskPlan";
import RecommendationCard from "../components/agent/RecommendationCard";
import ContextCards from "../components/agent/ContextCards";
import CodePanel from "../components/agent/CodePanel";

export default function LiveAgent({ onStarted }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [runId, setRunId] = useState(null);
  const [prompt, setPrompt] = useState("");
  const [draft, setDraft] = useState("");
  const [run, setRun] = useState(null);
  const [showApproval, setShowApproval] = useState(false);
  const [openSnippet, setOpenSnippet] = useState(null);

  useEffect(() => {
    if (!runId) return undefined;
    let cancelled = false;
    async function load() {
      try {
        const data = await api.getRun(getToken(), runId);
        if (!cancelled) setRun(data);
      } catch (err) {
        if (!cancelled) setError(String(err.message || err));
      }
    }
    load();
    const timer = setInterval(load, 1000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [runId]);

  async function start(text) {
    const request = String(text || "").trim();
    if (!request) return;
    setBusy(true);
    setError("");
    setPrompt(request);
    setDraft(request);
    setRun(null);
    setShowApproval(false);
    setOpenSnippet(null);
    try {
      const data = await api.startLiveAsk(getToken(), { request });
      setRunId(data.run_id);
      onStarted?.(data.run_id);
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }

  const live = Boolean(run?.live || run?.status === "running");
  const flow = useMemo(
    () => deriveFlow(run, { prompt, live, busy }),
    [run, prompt, live, busy],
  );
  const { thinkRows, tools, chunks, plan, answer, questions, finished } =
    flow.payload;

  function renderProcess(node) {
    if (node.id === "trigger") return null;

    if (node.id === "investigate") {
      if (!thinkRows.length && node.status === "idle") return null;
      return (
        <NodeProcess
          status={node.status}
          title={node.status === "running" ? "Investigating" : "Investigation"}
          summary={thinkRows.length ? `${thinkRows.length} steps` : ""}
        >
          {node.status === "running" && !thinkRows.length ? (
            <LoadingState label="Working" active />
          ) : null}
          {thinkRows.length ? (
            <ThinkingTrace
              rows={thinkRows}
              working={node.status === "running"}
              activeLabel="Investigating"
              doneLabel={`Thought across ${thinkRows.length} steps`}
            />
          ) : null}
        </NodeProcess>
      );
    }

    if (node.id === "tools") {
      if (!tools.length && !chunks.length && node.status === "idle")
        return null;
      return (
        <NodeProcess
          status={node.status}
          title={node.status === "running" ? "Using tools" : "Tool evidence"}
          summary={tools.length ? `${tools.length} calls` : ""}
        >
          {tools.length ? <ToolChips steps={tools} /> : null}
          {chunks.length ? (
            <ContextCards
              chunks={chunks}
              onSelect={(chunk) => setOpenSnippet(snippetFromChunk(chunk))}
            />
          ) : null}
          {openSnippet ? (
            <CodePanel
              filename={openSnippet.filename}
              lines={openSnippet.lines}
              code={openSnippet.code}
            />
          ) : null}
        </NodeProcess>
      );
    }

    if (node.id === "plan") {
      if (!plan.length && node.status !== "running") return null;
      return (
        <NodeProcess
          status={node.status === "skipped" ? "done" : node.status}
          title={node.status === "running" ? "Planning" : "Plan"}
          summary={plan.length ? `${plan.length} steps` : "No plan yet"}
        >
          {plan.length ? (
            <TaskPlan
              title="Investigation plan"
              steps={plan}
              running={node.status === "running"}
            />
          ) : (
            <p className="page-lead" style={{ margin: 0, fontSize: "12.5px" }}>
              The agent has not written a plan for this ask.
            </p>
          )}
        </NodeProcess>
      );
    }

    if (node.id === "answer") {
      if (!answer && !questions.length && node.status === "idle") return null;
      return (
        <NodeProcess
          status={node.status}
          title={node.status === "running" ? "Writing answer" : "Answer"}
          summary={
            answer
              ? `${answer.length} chars`
              : questions.length
                ? "needs you"
                : ""
          }
        >
          {answer ? (
            <StreamingAnswer
              text={answer}
              animate={node.status === "running"}
              followUps={FOLLOW_UPS}
              onFollowUp={(text) => start(text)}
            />
          ) : null}

          {finished && questions.length && !showApproval ? (
            <AgentAsk
              title="The agent needs clarification"
              reason="Answering these lets the next run go further."
              questions={questions}
              onAnswer={(q) => {
                setDraft(q);
                setShowApproval(true);
              }}
              onDismiss={() => setShowApproval(false)}
            />
          ) : null}

          {finished && questions.length && showApproval ? (
            <ApprovalCard
              questions={toApprovalQuestions(questions)}
              onSubmitted={(answers) => {
                const lines = Object.entries(answers).map(
                  ([q, picks]) => `${q}\n→ ${(picks || []).join(", ")}`,
                );
                start(`Follow-up with clarification:\n${lines.join("\n\n")}`);
              }}
              onSkip={() => setShowApproval(false)}
            />
          ) : null}

          {finished && answer && !questions.length ? (
            <RecommendationCard
              title="Want me to dig deeper?"
              body="Pick a follow-up or edit the trigger node."
              confidence={tools.length >= 4 ? "high" : "medium"}
              cta="Run suggested ask"
              alternatives={FOLLOW_UPS}
              onAccept={() => start(FOLLOW_UPS[0])}
              onPickAlt={(alt) => start(alt)}
            />
          ) : null}

          {finished && !answer && !questions.length ? (
            <p className="page-lead" style={{ margin: 0, fontSize: "12.5px" }}>
              Run ended: {run?.status || "unknown"}
              {run?.summary ? ` — ${run.summary}` : ""}
            </p>
          ) : null}
        </NodeProcess>
      );
    }

    return null;
  }

  const activeIndex = Math.max(
    1,
    flow.nodes.findIndex((n) => n.id === flow.activeId) + 1,
  );

  return (
    <div className="flex flex-col gap-6 flex-1 min-h-0">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h2 className="font-headline text-headline-md text-light-on-surface">
            Checkpoint Execution Pipeline
          </h2>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
            Submit a prompt in Trigger to watch TrustMesh score each stage before
            high-impact tool execution.
          </p>
        </div>
        <span className="font-mono text-mono-sm text-congress-blue tabular-nums">
          {live || busy
            ? `STAGE ${activeIndex} OF ${flow.nodes.length} ACTIVE`
            : "IDLE // AWAITING RUN"}
        </span>
      </div>

      <section
        aria-label="Horizontal agent flowchart"
        className="flex-1 bg-steel-surface dotted-steel-canvas border border-steel-border rounded p-6 lg:p-8 flex flex-col justify-center min-h-[28rem]"
      >
        <div className="agent-shell agent-shell-flow" style={{ margin: 0, background: "transparent", border: "none", boxShadow: "none", padding: 0 }}>
          <AgentFlowchart
            nodes={flow.nodes}
            activeId={flow.activeId}
            draft={draft}
            onDraftChange={setDraft}
            onSubmit={start}
            disabled={busy || live}
            renderProcess={renderProcess}
          />
        </div>
      </section>

      {error ? (
        <p className="font-body text-label-sm text-light-error" role="alert">
          {error}
        </p>
      ) : null}

      {runId ? (
        <button
          type="button"
          onClick={() => onStarted?.(runId)}
          className="self-start inline-flex items-center justify-center gap-2 px-4 py-2 rounded border border-steel-border bg-light-surface-container-lowest text-congress-blue hover:border-congress-blue focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change"
        >
          <span className="font-label text-label-lg">Open full run</span>
          <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
            arrow_forward
          </span>
        </button>
      ) : null}
    </div>
  );
}
