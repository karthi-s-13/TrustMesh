import { useState } from "react";

export default function ToolChips({ steps = [], header }) {
  const [open, setOpen] = useState(true);
  const [openRows, setOpenRows] = useState(() => new Set());
  const label =
    header || `${steps.length} tool call${steps.length === 1 ? "" : "s"}`;

  function toggle(key) {
    setOpenRows((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  if (!steps.length) return null;

  return (
    <div className="tool-chips">
      <button
        type="button"
        className="tool-chips-head"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <svg
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          style={{
            transform: open ? "rotate(0)" : "rotate(-90deg)",
            transition: "transform 150ms",
          }}
        >
          <path d="M6 9l6 6 6-6" />
        </svg>
        <span>{label}</span>
      </button>
      {open ? (
        <div
          style={{
            marginTop: "0.4rem",
            display: "flex",
            flexDirection: "column",
            gap: "0.25rem",
          }}
        >
          {steps.map((row, i) => {
            const key = `${row.label}-${i}`;
            const expanded = openRows.has(key);
            return (
              <div key={key}>
                <button
                  type="button"
                  className="tool-row"
                  aria-expanded={expanded}
                  onClick={() => toggle(key)}
                >
                  <span className="tool-label">{row.label}</span>
                  <span className={`tool-chip${row.mono ? " mono" : ""}`}>
                    {row.chip}
                  </span>
                </button>
                {expanded && row.detail?.length ? (
                  <div className="tool-detail">
                    {row.detail.map((line) => (
                      <div key={line.text || line} className="tool-detail-line">
                        {typeof line === "string" ? line : line.text}
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
