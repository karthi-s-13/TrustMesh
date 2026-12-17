import { useState } from "react";

export default function ThinkingTrace({
  rows = [],
  working = false,
  activeLabel = "Investigating",
  doneLabel = "Investigation",
}) {
  const [open, setOpen] = useState(true);

  return (
    <div className="think">
      <button
        type="button"
        className="think-head"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill={working ? "var(--ink-2)" : "var(--ink-3)"}
        >
          <path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8z" />
        </svg>
        {working ? (
          <span className="agent-shimmer">{activeLabel}</span>
        ) : (
          <span className="think-done">{doneLabel}</span>
        )}
        <svg
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="var(--ink-3)"
          strokeWidth="2.2"
          style={{
            transform: open ? "rotate(180deg)" : "rotate(0)",
            transition: "transform 200ms",
          }}
        >
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      {open ? (
        <div className="think-body">
          {rows.map((row, i) => {
            const last = i === rows.length - 1;
            return (
              <div className="think-row" key={`${row.primary}-${i}`}>
                {working && last ? (
                  <span className="think-spin" />
                ) : (
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="var(--ink-3)"
                    strokeWidth="2.5"
                  >
                    <path d="M20 6L9 17l-5-5" />
                  </svg>
                )}
                <span className="primary">{row.primary}</span>
                {row.secondary ? (
                  <span className={`secondary${row.mono ? " mono" : ""}`}>
                    {row.secondary}
                  </span>
                ) : null}
              </div>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
