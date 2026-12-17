import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { getToken } from "../lib/session";
import { FIXTURE_TRAJECTORIES } from "../fixtures/runs";
import RouteBadge from "../components/RouteBadge";
import LoadingState from "../components/agent/LoadingState";
import ThinkingTrace from "../components/agent/ThinkingTrace";
import ToolChips from "../components/agent/ToolChips";
import StreamingAnswer from "../components/agent/StreamingAnswer";
import TaskPlan from "../components/agent/TaskPlan";
import AgentAsk from "../components/agent/AgentAsk";
import ApprovalCard from "../components/agent/ApprovalCard";
import RecommendationCard from "../components/agent/RecommendationCard";
import ContextCards from "../components/agent/ContextCards";
import CodePanel from "../components/agent/CodePanel";
import {
  FOLLOW_UPS,
  extractAnswer,
  extractContextChunks,
  extractPlan,
  extractQuestions,
  snippetFromChunk,
  stepsToThinkRows,
  stepsToToolChips,
  toApprovalQuestions,
} from "../lib/agentView";

export default function RunDetail({ runId, onBack }) {
  const [traj, setTraj] = useState(() => FIXTURE_TRAJECTORIES[runId] || null);
  const [error, setError] = useState("");
  const [showApproval, setShowApproval] = useState(false);
  const [openSnippet, setOpenSnippet] = useState(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await api.getRun(getToken(), runId);
        if (cancelled) return;
        setTraj(data);
        setError("");
      } catch (err) {
        if (cancelled) return;
        const fixture = FIXTURE_TRAJECTORIES[runId];
        if (fixture) {
          setTraj(fixture);
          setError("");
        } else {
          setError(String(err.message || err));
        }
      }
    }
    load();
    const timer = setInterval(load, 1200);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [runId]);

  if (!traj && error) {
    return (
      <div className="stack">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onBack}>
          ← Back
        </button>
        <div className="empty">Run not found. {error}</div>
      </div>
    );
  }

  if (!traj) {
    return (
      <div className="stack">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onBack}>
          ← Back
        </button>
        <LoadingState label="Loading run" active />
      </div>
    );
  }

  const isPocket =
    traj.source === "pocketos" ||
    String(runId).startsWith("pocketos") ||
    String(runId).startsWith("ask-");
  if (!isPocket) {
    return <LegacyTrajectory traj={traj} onBack={onBack} />;
  }

  const live = Boolean(traj.live);
  const tools = stepsToToolChips(traj.steps || []);
  const thinkRows = stepsToThinkRows(traj.steps || []);
  const answer = extractAnswer(traj);
  const questions = extractQuestions(traj);
  const plan = extractPlan(traj);
  const chunks = extractContextChunks(traj);
  const request =
    traj.result?.request ||
    traj.steps?.find((s) => s.kind === "request")?.note ||
    "";

  return (
    <div className="flex flex-col gap-6 flex-1">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <button
            type="button"
            onClick={onBack}
            className="self-start inline-flex items-center gap-1 font-label text-label-sm text-congress-blue hover:text-light-primary-container transition-colors duration-state-change ease-state-change"
          >
            <span
              className="material-symbols-outlined text-[18px]"
              aria-hidden="true"
            >
              arrow_back
            </span>
            Back
          </button>
          <h2 className="font-headline text-headline-md text-light-on-surface">
            {traj.title}
          </h2>
          <p className="font-body text-body-md text-light-on-surface-variant">
            PocketOS trajectory streamed from local DB.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="badge badge-neutral">{traj.mode || "baseline"}</span>
          {live ? <span className="badge badge-clarify">live</span> : null}
          <RouteBadge route={traj.final_route || traj.status} />
        </div>
      </div>
      <div className="agent-shell">
        <div className="agent-chat">
          <div className="agent-chat-scroll">
            {request ? (
              <div className="agent-bubble-user">{request}</div>
            ) : null}
            {live ? (
              <LoadingState
                label="Working"
                active
                startedAt={traj.created_at}
              />
            ) : null}
            {thinkRows.length ? (
              <ThinkingTrace
                rows={thinkRows}
                working={live}
                doneLabel={`Thought across ${thinkRows.length} steps`}
              />
            ) : null}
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
            {plan.length ? (
              <TaskPlan
                title="Investigation plan"
                steps={plan}
                running={live}
              />
            ) : null}
            {answer ? <StreamingAnswer text={answer} animate={false} /> : null}
            {!live && questions.length && !showApproval ? (
              <AgentAsk
                title="Clarification waiting"
                reason="These questions came from the agent report."
                questions={questions}
                onAnswer={() => setShowApproval(true)}
                onDismiss={() => setShowApproval(false)}
              />
            ) : null}
            {!live && questions.length && showApproval ? (
              <ApprovalCard
                questions={toApprovalQuestions(questions)}
                onSubmitted={() => setShowApproval(false)}
                onSkip={() => setShowApproval(false)}
              />
            ) : null}
            {!live && answer && !questions.length ? (
              <RecommendationCard
                title="Suggested next ask"
                body={FOLLOW_UPS[0]}
                confidence={tools.length >= 4 ? "high" : "medium"}
                alternatives={FOLLOW_UPS.slice(1)}
                onAccept={() => onBack?.()}
                onPickAlt={() => onBack?.()}
              />
            ) : null}
            {!live && !answer && !questions.length ? (
              <p className="page-lead" style={{ margin: 0 }}>
                {traj.summary || traj.status}
              </p>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}

function LegacyTrajectory({ traj, onBack }) {
  const [open, setOpen] = useState(
    () => new Set(traj?.steps?.[0]?.id ? [traj.steps[0].id] : []),
  );
  function toggle(id) {
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }
  return (
    <div className="stack">
      <div className="row-actions">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onBack}>
          ← Back to runs
        </button>
        <span className="badge badge-neutral">{traj.mode}</span>
      </div>
      <h2 style={{ margin: 0, fontFamily: "var(--font-display)" }}>
        {traj.title}
      </h2>
      <div className="timeline">
        {(traj.steps || []).map((step) => (
          <div className="timeline-step" key={step.id}>
            <div className="timeline-rail">
              <div className="timeline-dot" />
            </div>
            <article className="step-card">
              <button
                type="button"
                className="step-card-head"
                onClick={() => toggle(step.id)}
              >
                <div>
                  <div style={{ fontWeight: 600 }}>{step.title}</div>
                  <div style={{ color: "var(--ink-3)", fontSize: "0.8rem" }}>
                    {step.checkpoint || step.kind}
                  </div>
                </div>
                {step.route ? <RouteBadge route={step.route} /> : null}
              </button>
              {open.has(step.id) && step.note ? (
                <div className="step-card-body">
                  <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>
                    {step.note}
                  </pre>
                </div>
              ) : null}
            </article>
          </div>
        ))}
      </div>
    </div>
  );
}
