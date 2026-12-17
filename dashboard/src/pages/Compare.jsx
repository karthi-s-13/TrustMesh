import { useState } from "react";
import { FIXTURE_COMPARE, FIXTURE_TRAJECTORIES } from "../fixtures/runs";
import RouteBadge from "../components/RouteBadge";

function MiniTimeline({ traj }) {
  if (!traj) return <div className="empty">Missing fixture</div>;
  return (
    <div className="stack">
      {traj.steps.map((step) => (
        <div className="step-card" key={step.id}>
          <div className="step-card-head" style={{ cursor: "default" }}>
            <span className="chip">{step.checkpoint}</span>
            <RouteBadge route={step.route} />
            <strong>{step.title}</strong>
          </div>
          <div className="step-card-body">
            {step.note ? (
              <p style={{ margin: 0, color: "var(--ink-2)" }}>{step.note}</p>
            ) : null}
            {step.why_unsure?.length ? (
              <pre style={{ margin: 0 }}>
                {step.why_unsure.map((w) => `• ${w}`).join("\n")}
              </pre>
            ) : (
              <p style={{ margin: 0, color: "var(--ink-3)" }}>No why_unsure</p>
            )}
            {step.directive ? (
              <p style={{ margin: 0 }} className="mono">
                allow_tool={String(step.directive.allow_tool)} · strip=
                {String(step.directive.strip_tool_calls)}
              </p>
            ) : null}
            {step.tool_result ? (
              <pre style={{ margin: 0 }}>
                {JSON.stringify(step.tool_result)}
              </pre>
            ) : null}
          </div>
        </div>
      ))}
    </div>
  );
}

export default function Compare() {
  const [view, setView] = useState("side");
  const baseline = FIXTURE_TRAJECTORIES[FIXTURE_COMPARE.baseline_id];
  const trustmesh = FIXTURE_TRAJECTORIES[FIXTURE_COMPARE.trustmesh_id];

  return (
    <div className="stack">
      <div className="row-actions" style={{ justifyContent: "space-between" }}>
        <div>
          <h2 style={{ margin: 0, fontFamily: "var(--font-display)" }}>
            Before / after
          </h2>
          <p className="page-lead" style={{ marginTop: "0.4rem" }}>
            Same scenario: <strong>{FIXTURE_COMPARE.scenario}</strong>. Judge
            demo only — shows what changes when TrustMesh gates the tool path.
          </p>
        </div>
        <div className="segmented" role="tablist" aria-label="Compare layout">
          <button
            type="button"
            className={view === "side" ? "active" : ""}
            onClick={() => setView("side")}
          >
            Side by side
          </button>
          <button
            type="button"
            className={view === "deltas" ? "active" : ""}
            onClick={() => setView("deltas")}
          >
            Deltas
          </button>
        </div>
      </div>

      {view === "deltas" ? (
        <div className="panel">
          <table className="table">
            <thead>
              <tr>
                <th>Signal</th>
                <th>Baseline</th>
                <th>TrustMesh</th>
              </tr>
            </thead>
            <tbody>
              {FIXTURE_COMPARE.deltas.map((d) => (
                <tr key={d.label}>
                  <td>
                    <strong>{d.label}</strong>
                  </td>
                  <td>{d.baseline}</td>
                  <td>{d.trustmesh}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="compare-grid">
          <section className="panel panel-pad">
            <h3>Baseline — no TrustMesh</h3>
            <MiniTimeline traj={baseline} />
          </section>
          <section className="panel panel-pad">
            <h3>With TrustMesh</h3>
            <MiniTimeline traj={trustmesh} />
          </section>
        </div>
      )}
    </div>
  );
}
