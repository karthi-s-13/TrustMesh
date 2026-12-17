import { useMemo, useState } from "react";

function mark(status) {
  const s = String(status || "pending").toLowerCase();
  if (s === "done" || s === "completed") return { cls: "ok", icon: "✓" };
  if (s === "failed" || s === "dropped") return { cls: "bad", icon: "×" };
  if (s === "in_progress" || s === "running") return { cls: "run", icon: "" };
  return { cls: "todo", icon: "" };
}

export default function TaskPlan({
  title = "Agent plan",
  steps = [],
  running = false,
}) {
  const [open, setOpen] = useState(true);
  const normalized = useMemo(
    () =>
      steps.map((s, i) => ({
        id: s.id || `step-${i}`,
        title: s.step || s.title || s.id || `Step ${i + 1}`,
        status: s.status || "pending",
        result: s.result || "",
      })),
    [steps],
  );

  if (!normalized.length) return null;

  const done = normalized.filter((s) =>
    ["done", "completed", "failed", "dropped"].includes(
      String(s.status).toLowerCase(),
    ),
  ).length;

  return (
    <div className="task-plan">
      <button
        type="button"
        className="task-plan-head"
        onClick={() => setOpen((v) => !v)}
      >
        <div>
          <strong>{title}</strong>
          <span className="mono">
            {done}/{normalized.length}
            {running ? " · running" : ""}
          </span>
        </div>
        <svg
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          style={{ transform: open ? "rotate(180deg)" : "none" }}
        >
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      {open ? (
        <ol className="task-plan-list">
          {normalized.map((step) => {
            const m = mark(step.status);
            return (
              <li key={step.id}>
                <span
                  className={`task-badge ${m.cls === "todo" ? "run" : m.cls}`}
                  style={
                    m.cls === "todo"
                      ? { animation: "none", borderStyle: "dashed" }
                      : undefined
                  }
                >
                  {m.icon}
                </span>
                <span className="task-plan-title">{step.title}</span>
                {step.result ? (
                  <span className="task-meta mono">{step.result}</span>
                ) : null}
              </li>
            );
          })}
        </ol>
      ) : null}
    </div>
  );
}
