import { useState } from "react";

export default function AgentAsk({
  title = "The agent needs one answer",
  reason = "",
  questions = [],
  onAnswer,
  onDismiss,
}) {
  const [index, setIndex] = useState(0);
  const [done, setDone] = useState(false);
  const q = questions[index] || "What should the agent do next?";

  if (done || !questions.length) {
    return (
      <div className="agent-ask folded">
        <span className="task-pill ok">Caught up</span>
        <span className="page-lead" style={{ margin: 0, fontSize: "12.5px" }}>
          No more questions for now
        </span>
      </div>
    );
  }

  return (
    <div className="agent-ask">
      <div className="agent-ask-main">
        <h3>{title}</h3>
        {reason ? <p>{reason}</p> : null}
        <div className="agent-ask-q">{q}</div>
        <div className="row-actions" style={{ marginTop: "0.75rem" }}>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => {
              onAnswer?.(q, index);
              if (index >= questions.length - 1) setDone(true);
              else setIndex((i) => i + 1);
            }}
          >
            Answer in composer
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => {
              if (index >= questions.length - 1) {
                setDone(true);
                onDismiss?.();
              } else setIndex((i) => i + 1);
            }}
          >
            Not now
          </button>
        </div>
        {questions.length > 1 ? (
          <div className="mono" style={{ marginTop: "0.55rem", fontSize: "11.5px", color: "var(--ink-3)" }}>
            {index + 1} of {questions.length} waiting
          </div>
        ) : null}
      </div>
    </div>
  );
}
