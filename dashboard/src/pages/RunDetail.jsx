import { useState } from "react";
import { FIXTURE_TRAJECTORIES } from "../fixtures/runs";
import RouteBadge from "../components/RouteBadge";

function StepBody({ step }) {
  return (
    <div className="step-card-body">
      {step.note ? (
        <div className="kv">
          <strong>Note</strong>
          <p>{step.note}</p>
        </div>
      ) : null}
      {step.user_query ? (
        <div className="kv">
          <strong>User query</strong>
          <p>{step.user_query}</p>
        </div>
      ) : null}
      {step.draft_answer ? (
        <div className="kv">
          <strong>Draft answer</strong>
          <p>{step.draft_answer}</p>
        </div>
      ) : null}
      {step.planned_tools ? (
        <div className="kv">
          <strong>Planned tools</strong>
          <pre>{JSON.stringify(step.planned_tools, null, 2)}</pre>
        </div>
      ) : null}
      {step.evidence ? (
        <div className="kv">
          <strong>Evidence</strong>
          <pre>{JSON.stringify(step.evidence, null, 2)}</pre>
        </div>
      ) : null}
      {step.tool_result ? (
        <div className="kv">
          <strong>Tool result</strong>
          <pre>{JSON.stringify(step.tool_result, null, 2)}</pre>
        </div>
      ) : null}
      {step.why_unsure?.length ? (
        <div className="kv">
          <strong>Why unsure</strong>
          <pre>{step.why_unsure.map((w) => `• ${w}`).join("\n")}</pre>
        </div>
      ) : null}
      {step.directive ? (
        <div className="kv">
          <strong>Directive</strong>
          <pre>{JSON.stringify(step.directive, null, 2)}</pre>
        </div>
      ) : null}
      {typeof step.confidence === "number" ? (
        <div className="kv">
          <strong>Calibrated confidence</strong>
          <p className="mono">{step.confidence.toFixed(2)}</p>
        </div>
      ) : null}
    </div>
  );
}

export default function RunDetail({ runId, onBack }) {
  const traj = FIXTURE_TRAJECTORIES[runId];
  const [open, setOpen] = useState(
    () => new Set(traj?.steps?.[0]?.id ? [traj.steps[0].id] : []),
  );

  if (!traj) {
    return (
      <div className="stack">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onBack}>
          ← Back to runs
        </button>
        <div className="empty">Run not found.</div>
      </div>
    );
  }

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
      <div>
        <h2
          style={{ margin: "0 0 0.35rem", fontFamily: "var(--font-display)" }}
        >
          {traj.title}
        </h2>
        <p className="page-lead">
          Trajectory view — each block is one decision point a judge can read
          without opening code.
        </p>
      </div>
      <div className="timeline">
        {traj.steps.map((step) => {
          const isOpen = open.has(step.id);
          return (
            <div className="timeline-step" key={step.id}>
              <div className="timeline-rail">
                <div className="timeline-dot" />
              </div>
              <article className="step-card">
                <button
                  type="button"
                  className="step-card-head"
                  onClick={() => toggle(step.id)}
                  style={{
                    width: "100%",
                    background: "transparent",
                    border: 0,
                    textAlign: "left",
                  }}
                >
                  <span className="chip">{step.checkpoint}</span>
                  <RouteBadge route={step.route} />
                  <strong style={{ flex: 1 }}>{step.title}</strong>
                  <span style={{ color: "var(--ink-3)", fontSize: "0.8rem" }}>
                    {isOpen ? "Hide" : "Show"}
                  </span>
                </button>
                {isOpen ? <StepBody step={step} /> : null}
              </article>
            </div>
          );
        })}
      </div>
    </div>
  );
}
