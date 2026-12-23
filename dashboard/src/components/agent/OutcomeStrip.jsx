function Chip({ label, outcome, empty }) {
  const conf =
    outcome?.confidence != null
      ? Number(outcome.confidence).toFixed(2)
      : null;
  return (
    <div className={`tm-outcome-chip${empty ? " empty" : ""}`}>
      <span className="font-mono text-mono-sm text-congress-blue">{label}</span>
      {empty || !outcome ? (
        <span className="font-body text-label-sm text-light-on-surface-variant">
          Run an ask
        </span>
      ) : (
        <>
          <span className="tm-outcome-route mono">
            {outcome.route || "—"}
            {conf != null ? ` · τ ${conf}` : ""}
          </span>
          <span className="font-body text-label-sm text-light-on-surface-variant">
            {outcome.summary || "—"}
          </span>
        </>
      )}
    </div>
  );
}

export default function OutcomeStrip({ baseline, gated }) {
  return (
    <div className="tm-outcome-strip" aria-label="Baseline versus gated outcomes">
      <Chip label="Baseline" outcome={baseline} empty={!baseline} />
      <span className="tm-outcome-vs font-mono text-mono-sm" aria-hidden>
        vs
      </span>
      <Chip label="Gated" outcome={gated} empty={!gated} />
    </div>
  );
}
