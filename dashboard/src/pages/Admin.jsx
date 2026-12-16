import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

function routeBadge(route) {
  if (route === "answer") return "ok";
  if (route === "escalate") return "danger";
  if (route === "verify" || route === "clarify") return "warn";
  return "neutral";
}

function Metric({ label, value, hint }) {
  return (
    <div className="metric">
      <div className="label">{label}</div>
      <div className="value">{value ?? "—"}</div>
      {hint ? <div className="hint">{hint}</div> : null}
    </div>
  );
}

function RouteBars({ routes }) {
  const entries = Object.entries(routes || {});
  const max = Math.max(1, ...entries.map(([, n]) => n));
  if (!entries.length) return <p className="empty">No evaluate traffic yet.</p>;
  return (
    <div className="bar-chart">
      {entries
        .sort((a, b) => b[1] - a[1])
        .map(([name, count]) => (
          <div className="bar-row" key={name}>
            <span className="mono">{name}</span>
            <div className="bar-track">
              <div
                className="bar-fill"
                style={{ width: `${(count / max) * 100}%` }}
              />
            </div>
            <span className="mono">{count}</span>
          </div>
        ))}
    </div>
  );
}

export default function Admin() {
  const [data, setData] = useState(null);
  const [health, setHealth] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const [overview, h] = await Promise.all([
        api.getAdminOverview(),
        api.getHealth(),
      ]);
      setData(overview);
      setHealth(h);
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 12000);
    return () => clearInterval(id);
  }, [refresh]);

  const totals = data?.totals || {};

  return (
    <div className="page-shell">
      <div className="page-head">
        <div>
          <h1>Admin</h1>
          <p>
            Live Neon-backed metrics: routes, escalations, audit chain, trust
            memory, and recent Trust Cards.
          </p>
        </div>
        <div className="cta-row">
          <button
            className="btn btn-mint"
            type="button"
            disabled={busy}
            onClick={refresh}
          >
            {busy ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>

      {error ? <p style={{ color: "var(--danger)" }}>{error}</p> : null}

      <div className="metric-row">
        <Metric
          label="Trust cards"
          value={totals.trust_cards ?? 0}
          hint="Persisted evaluate outcomes"
        />
        <Metric
          label="Tickets"
          value={totals.tickets ?? 0}
          hint={
            data?.ticket_status
              ? Object.entries(data.ticket_status)
                  .map(([k, v]) => `${k} ${v}`)
                  .join(" · ")
              : "Escalations"
          }
        />
        <Metric
          label="Audit records"
          value={totals.audit_records ?? 0}
          hint={
            data?.audit_chain?.valid
              ? "Hash chain valid"
              : data?.audit_chain?.message || "Chain status"
          }
        />
        <Metric
          label="Avg calibrated"
          value={
            data?.avg_calibrated_confidence != null
              ? data.avg_calibrated_confidence.toFixed(3)
              : "—"
          }
          hint="Across stored cards"
        />
        <Metric
          label="Store"
          value={health?.store_backend || "—"}
          hint={
            health?.neon_legacy_tables
              ? `Neon · ${health.neon_branch || "branch"}`
              : health?.neon_branch || "local"
          }
        />
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Route mix</h3>
          <p className="panel-sub">Distribution of stored Trust Card routes</p>
          <RouteBars routes={data?.routes} />
        </div>

        <div className="panel">
          <h3>Service health</h3>
          <p className="panel-sub">Confidence evaluation service</p>
          {health ? (
            <table className="table">
              <tbody>
                <tr>
                  <th>Status</th>
                  <td>
                    <span className="badge ok">{health.status}</span>
                  </td>
                </tr>
                <tr>
                  <th>Version</th>
                  <td className="mono">{health.version}</td>
                </tr>
                <tr>
                  <th>Verifier</th>
                  <td>
                    <span
                      className={`badge ${health.verifier_configured ? "ok" : "warn"}`}
                    >
                      {health.verifier_configured ? "configured" : "heuristics"}
                    </span>
                  </td>
                </tr>
                <tr>
                  <th>Legacy tables</th>
                  <td className="mono">
                    {String(Boolean(health.neon_legacy_tables))}
                  </td>
                </tr>
                <tr>
                  <th>API</th>
                  <td className="mono">{api.base}</td>
                </tr>
              </tbody>
            </table>
          ) : (
            <p className="empty">Waiting for health…</p>
          )}
        </div>
      </div>

      <div className="grid-2" style={{ marginTop: "1rem" }}>
        <div className="panel">
          <h3>Recent Trust Cards</h3>
          <p className="panel-sub">Latest evaluate certificates</p>
          {(data?.recent_cards || []).length === 0 ? (
            <p className="empty">No cards yet — run Console or Lab probes.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Card</th>
                  <th>Route</th>
                  <th>Calibrated</th>
                  <th>Session</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_cards.map((c) => (
                  <tr key={c.trust_card_id}>
                    <td className="mono">{c.trust_card_id}</td>
                    <td>
                      <span className={`badge ${routeBadge(c.route)}`}>
                        {c.route}
                      </span>
                    </td>
                    <td className="mono">
                      {(c.confidence?.calibrated ?? 0).toFixed?.(3) ??
                        c.confidence?.calibrated}
                    </td>
                    <td className="mono">{c.session_id}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="panel">
          <h3>Escalation queue</h3>
          <p className="panel-sub">Approve / reject live tickets</p>
          {(data?.recent_tickets || []).length === 0 ? (
            <p className="empty">No tickets.</p>
          ) : (
            data.recent_tickets.map((t) => (
              <div className="ticket" key={t.ticket_id}>
                <div>
                  <strong>{t.ticket_id}</strong>{" "}
                  <span
                    className={`badge ${t.status === "PENDING" ? "warn" : t.status === "APPROVED" ? "ok" : "danger"}`}
                  >
                    {t.status}
                  </span>
                </div>
                <div style={{ color: "var(--ink-2)", fontSize: "0.88rem" }}>
                  {t.reason}
                  {t.tool_name ? ` · ${t.tool_name}` : ""}
                </div>
                {t.status === "PENDING" ? (
                  <div className="cta-row" style={{ marginTop: "0.55rem" }}>
                    <button
                      className="btn btn-mint"
                      type="button"
                      onClick={async () => {
                        await api.resolveTicket(t.ticket_id, {
                          decision: "APPROVED",
                          reviewer_id: "admin",
                          reviewer_note: "approved from admin",
                        });
                        refresh();
                      }}
                    >
                      Approve
                    </button>
                    <button
                      className="btn btn-danger"
                      type="button"
                      onClick={async () => {
                        await api.resolveTicket(t.ticket_id, {
                          decision: "REJECTED",
                          reviewer_id: "admin",
                          reviewer_note: "rejected from admin",
                        });
                        refresh();
                      }}
                    >
                      Reject
                    </button>
                  </div>
                ) : null}
              </div>
            ))
          )}
        </div>
      </div>

      <div className="grid-2" style={{ marginTop: "1rem" }}>
        <div className="panel">
          <h3>Trust memory</h3>
          <p className="panel-sub">Bayesian priors mirrored to Neon</p>
          {(data?.trust_memory || []).length === 0 ? (
            <p className="empty">No memory rows yet.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Agent</th>
                  <th>Tool</th>
                  <th>Prior</th>
                  <th>α / β</th>
                </tr>
              </thead>
              <tbody>
                {data.trust_memory.map((row, i) => (
                  <tr key={`${row.agent_id}-${row.tool_name}-${i}`}>
                    <td className="mono">{row.agent_id}</td>
                    <td className="mono">{row.tool_name}</td>
                    <td className="mono">{Number(row.prior).toFixed(3)}</td>
                    <td className="mono">
                      {Number(row.alpha).toFixed(2)} /{" "}
                      {Number(row.beta).toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="panel">
          <h3>Audit stream</h3>
          <p className="panel-sub">
            Chain{" "}
            <span
              className={`badge ${data?.audit_chain?.valid ? "ok" : "danger"}`}
            >
              {data?.audit_chain?.valid ? "valid" : "invalid"}
            </span>
          </p>
          {(data?.recent_audit || []).length === 0 ? (
            <p className="empty">No audit records.</p>
          ) : (
            data.recent_audit.map((r) => (
              <div className="data-row" key={`${r.seq_num}-${r.record_hash}`}>
                <div>
                  <strong className="mono">#{r.seq_num}</strong>{" "}
                  <span className={`badge ${routeBadge(r.route)}`}>
                    {r.route}
                  </span>
                </div>
                <div className="mono" style={{ color: "var(--ink-3)" }}>
                  {r.trust_card_id} · {r.session_id}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
