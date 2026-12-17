import { useEffect, useState } from "react";

function badgeTone(badge) {
  const b = String(badge || "").toUpperCase();
  if (b === "JSON" || b === "LOG") return "var(--accent)";
  if (b === "CSV" || b === "OK") return "var(--green)";
  if (b === "ERR" || b === "PDF") return "var(--red)";
  return "var(--ink-3)";
}

export default function ContextCards({
  chunks = [],
  labels = {},
  className = "",
  onSelect,
}) {
  const [chipsShown, setChipsShown] = useState(false);
  const copy = {
    header: "Retrieved context",
    count: String(chunks.length),
    ...labels,
  };

  useEffect(() => {
    const id = setTimeout(() => setChipsShown(true), 500);
    return () => clearTimeout(id);
  }, []);

  if (!chunks.length) return null;

  return (
    <div className={`context-cards${className ? ` ${className}` : ""}`}>
      <div className="context-cards-head">
        <span>{copy.header}</span>
        <span className="context-count mono">{copy.count}</span>
      </div>
      {chunks.map((chunk, i) => (
        <article
          key={`${chunk.title}-${i}`}
          className="context-card"
          style={{
            animationDelay: `${i * 80}ms`,
            cursor: onSelect ? "pointer" : undefined,
          }}
          onClick={() => onSelect?.(chunk, i)}
          onKeyDown={(e) => {
            if (!onSelect) return;
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              onSelect(chunk, i);
            }
          }}
          role={onSelect ? "button" : undefined}
          tabIndex={onSelect ? 0 : undefined}
        >
          <div className="context-card-bar">
            <span className="context-card-title">
              <svg
                width="11"
                height="11"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                strokeLinecap="round"
                aria-hidden
              >
                <path d="M4 6h16M4 12h16M4 18h10" />
              </svg>
              {chunk.title}
            </span>
            <span className="mono context-card-chars">{chunk.chars}</span>
          </div>
          <p>{chunk.body}</p>
          <div className="context-card-foot">
            <span
              className="context-source"
              style={{
                opacity: chipsShown ? 1 : 0,
                transform: chipsShown ? "scale(1)" : "scale(0.95)",
                transitionDelay: `${i * 70}ms`,
              }}
            >
              <span
                className="context-badge"
                style={{ background: badgeTone(chunk.badge) }}
              >
                {chunk.badge}
              </span>
              {chunk.source}
            </span>
          </div>
        </article>
      ))}
    </div>
  );
}
