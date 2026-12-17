import { FIXTURE_RUNS } from "../fixtures/runs";
import RouteBadge from "../components/RouteBadge";

export default function Runs({ onOpenRun }) {
  return (
    <div className="stack">
      <p className="page-lead">
        Judge demo: inspect each agent run as a timeline of checkpoints, routes, and directives.
        Fixture data until your agent is wired.
      </p>
      <div className="panel">
        <div className="panel-head">
          <h2>Recent runs</h2>
          <span className="chip">fixtures</span>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>Run</th>
              <th>Mode</th>
              <th>Final route</th>
              <th>When</th>
            </tr>
          </thead>
          <tbody>
            {FIXTURE_RUNS.map((run) => (
              <tr key={run.id} className="clickable" onClick={() => onOpenRun(run.id)}>
                <td>
                  <div style={{ fontWeight: 600 }}>{run.title}</div>
                  <div style={{ color: "var(--ink-3)", fontSize: "0.82rem" }}>{run.summary}</div>
                </td>
                <td>
                  <span className="badge badge-neutral">{run.mode}</span>
                </td>
                <td>
                  <RouteBadge route={run.final_route} />
                </td>
                <td>{new Date(run.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
