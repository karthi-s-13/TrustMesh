import { useState } from "react";

export default function RecommendationCard({
  title = "Want me to dig deeper?",
  body = "",
  confidence = "medium",
  cta = "Run this",
  alternatives = [],
  onAccept,
  onPickAlt,
}) {
  const [open, setOpen] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const signal = confidence === "high" ? 3 : confidence === "low" ? 1 : 2;

  return (
    <div className="reco-card">
      <div className="reco-body">
        <div className="approval-q">{title}</div>
        {body ? (
          <p className="page-lead" style={{ margin: "0.4rem 0 0" }}>
            {body}
          </p>
        ) : null}
      </div>
      {open && alternatives.length ? (
        <div className="reco-alts">
          <div
            className="mono"
            style={{
              fontSize: "11px",
              color: "var(--ink-3)",
              marginBottom: "0.35rem",
            }}
          >
            Other options
          </div>
          {alternatives.map((alt) => (
            <button
              key={alt}
              type="button"
              className="approval-option"
              onClick={() => {
                onPickAlt?.(alt);
                setOpen(false);
              }}
            >
              {alt}
            </button>
          ))}
        </div>
      ) : null}
      <div className="approval-foot">
        <span className="reco-meter" aria-label={`${confidence} confidence`}>
          {[0, 1, 2].map((i) => (
            <span key={i} style={{ opacity: i < signal ? 1 : 0.25 }} />
          ))}
          <em>{confidence} confidence</em>
        </span>
        <div className="row-actions">
          {alternatives.length ? (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setOpen((v) => !v)}
            >
              Alternatives
            </button>
          ) : null}
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => {
              setAccepted(true);
              onAccept?.();
            }}
          >
            {accepted ? "Accepted" : cta}
          </button>
        </div>
      </div>
    </div>
  );
}
