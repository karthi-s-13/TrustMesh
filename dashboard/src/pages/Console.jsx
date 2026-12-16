import { useEffect, useState } from "react";
import { api } from "../api";

const SAMPLE = {
  session_id: "console_1",
  agent_id: "support_bot",
  checkpoint: "before_tool",
  user_query: "Refund $850 for order 1042",
  planned_tools: [
    { name: "refund_payment", arguments: { order_id: "1042", amount: 850 } },
  ],
  evidence: [],
  inherited_uncertainty: 0.31,
};

function SignalPanel({ signals }) {
  if (!signals) return null;
  const rows = Object.entries(signals);
  return (
    <div className="signal-grid" style={{ marginTop: "0.75rem" }}>
      {rows.map(([name, value]) => {
        const v = Number(value || 0);
        return (
          <div className="signal" key={name}>
            <span className="mono">{name}</span>
            <span className="mono">{v.toFixed(3)}</span>
            <div className="track">
              <div
                className="fill"
                style={{ width: `${Math.min(100, Math.abs(v) * 100)}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default function Console() {
  const [payload, setPayload] = useState(JSON.stringify(SAMPLE, null, 2));
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [tickets, setTickets] = useState([]);
  const [busy, setBusy] = useState(false);

  async function refreshTickets() {
    try {
      setTickets(await api.listTickets());
    } catch {
      setTickets([]);
    }
  }

  useEffect(() => {
    refreshTickets();
  }, []);

  async function runEvaluate() {
    setBusy(true);
    setError("");
    try {
      const body = JSON.parse(payload);
      const res = await api.evaluate(body);
      setResult(res);
      await refreshTickets();
    } catch (err) {
      setError(String(err.message || err));
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  async function resolveTicket(id, decision) {
    await api.resolveTicket(id, {
      decision,
      reviewer_id: "console_user",
      reviewer_note:
        decision === "APPROVED"
          ? "approved from console"
          : "rejected from console",
    });
    await refreshTickets();
  }

  return (
    <div className="page-shell">
      <div className="page-head">
        <div>
          <h1>Console</h1>
          <p>
            Live against <code className="mono">{api.base}</code>. Edit a
            request, inspect the Trust Card, resolve escalations.
          </p>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Evaluate</h3>
          <p className="panel-sub">POST /v1/evaluate</p>
          <div className="field">
            <label htmlFor="payload">Request JSON</label>
            <textarea
              id="payload"
              rows={16}
              value={payload}
              onChange={(e) => setPayload(e.target.value)}
            />
          </div>
          <button
            className="btn btn-mint"
            type="button"
            disabled={busy}
            onClick={runEvaluate}
          >
            {busy ? "Running…" : "Run evaluate"}
          </button>
          {error ? <p style={{ color: "var(--danger)" }}>{error}</p> : null}
          {result ? (
            <div style={{ marginTop: "1rem" }}>
              <div className="cta-row">
                <span className="badge warn">{result.route}</span>
                <span className="mono">{result.trust_card_id}</span>
                <span className="mono">
                  cal {result.confidence?.calibrated}
                </span>
              </div>
              <SignalPanel signals={result.signals} />
              {result.why_unsure?.length ? (
                <ul>
                  {result.why_unsure.slice(0, 4).map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              ) : null}
              <pre className="inspector-json" style={{ marginTop: "0.85rem" }}>
                {JSON.stringify(result, null, 2)}
              </pre>
            </div>
          ) : null}
        </div>

        <div className="panel">
          <h3>Escalation tickets</h3>
          <p className="panel-sub">Neon-backed queue</p>
          {tickets.length === 0 ? (
            <p className="empty">No tickets yet.</p>
          ) : null}
          {tickets.map((t) => (
            <div className="ticket" key={t.ticket_id}>
              <div>
                <strong>{t.ticket_id}</strong>{" "}
                <span
                  className={`badge ${t.status === "PENDING" ? "warn" : t.status === "APPROVED" ? "ok" : "danger"}`}
                >
                  {t.status}
                </span>
              </div>
              <div style={{ color: "var(--ink-2)", fontSize: "0.9rem" }}>
                {t.reason}
                {t.tool_name ? ` · ${t.tool_name}` : ""}
              </div>
              {t.status === "PENDING" ? (
                <div className="cta-row" style={{ marginTop: "0.55rem" }}>
                  <button
                    className="btn btn-mint"
                    type="button"
                    onClick={() => resolveTicket(t.ticket_id, "APPROVED")}
                  >
                    Approve
                  </button>
                  <button
                    className="btn btn-danger"
                    type="button"
                    onClick={() => resolveTicket(t.ticket_id, "REJECTED")}
                  >
                    Reject
                  </button>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
