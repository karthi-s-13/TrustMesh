import React, { useEffect, useState } from 'react';
import { Check, RefreshCw, ShieldAlert, X } from 'lucide-react';
import { api } from '../api';

export default function EscalationQueue({ onCountChange }) {
  const [tickets, setTickets] = useState([]);
  const [trustMem, setTrustMem] = useState([]);
  const [notes, setNotes] = useState({});
  const [busyId, setBusyId] = useState(null);

  async function refresh() {
    try {
      const [tList, memList] = await Promise.all([api.listTickets(), api.getTrustMemory()]);
      setTickets(tList);
      setTrustMem(memList);
      if (onCountChange) {
        onCountChange(tList.filter((t) => t.status === 'PENDING').length);
      }
    } catch {
      // ignore transient poll failures
    }
  }

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 2500);
    return () => clearInterval(timer);
  }, []);

  async function handleResolve(ticketId, decision) {
    setBusyId(ticketId);
    try {
      await api.resolveTicket(ticketId, decision, notes[ticketId] || '');
      await refresh();
    } finally {
      setBusyId(null);
    }
  }

  const pending = tickets.filter((t) => t.status === 'PENDING');
  const resolved = tickets.filter((t) => t.status !== 'PENDING');

  return (
    <div className="stack">
      <div className="section-head">
        <h3>
          <ShieldAlert size={18} color="#f43f5e" /> Pending Human Approval Queue ({pending.length})
        </h3>
        <button className="btn-ghost" onClick={refresh}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {pending.length === 0 ? (
        <div className="card empty-card">
          No pending human escalations. Trigger Scenario 4 (e.g. Refund $850) in the Live Playground to test HITL blocking.
        </div>
      ) : (
        pending.map((t) => (
          <div key={t.id} className="card ticket-card pending">
            <div className="ticket-top">
              <div>
                <span className="ticket-id mono">{t.id}</span>
                <strong style={{ marginLeft: 10 }}>{t.tool_name}</strong>
              </div>
              <span className="conf-pill">Confidence: {Math.round((t.confidence || 0) * 100)}%</span>
            </div>
            <pre className="mono args-pre">{JSON.stringify(t.arguments_json, null, 2)}</pre>
            <div className="explain-box">
              <h4>Why TrustMesh Escalated</h4>
              <ul>
                {(t.why_unsure || []).map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
            <div className="ticket-actions">
              <input
                type="text"
                placeholder="Optional reviewer note (saved to Reflexion memory if rejected)..."
                value={notes[t.id] || ''}
                onChange={(e) => setNotes({ ...notes, [t.id]: e.target.value })}
              />
              <button
                className="btn-approve"
                disabled={busyId === t.id}
                onClick={() => handleResolve(t.id, 'APPROVED')}
              >
                <Check size={15} /> Approve &amp; Execute
              </button>
              <button
                className="btn-reject"
                disabled={busyId === t.id}
                onClick={() => handleResolve(t.id, 'REJECTED')}
              >
                <X size={15} /> Reject
              </button>
            </div>
          </div>
        ))
      )}

      {resolved.length > 0 && (
        <div className="card">
          <h4>Resolved Escalation History ({resolved.length})</h4>
          <table className="data-table">
            <thead>
              <tr>
                <th>Ticket</th>
                <th>Tool</th>
                <th>Status</th>
                <th>Reviewer Note</th>
              </tr>
            </thead>
            <tbody>
              {resolved.map((t) => (
                <tr key={t.id}>
                  <td className="mono">{t.id}</td>
                  <td className="mono">{t.tool_name}</td>
                  <td>
                    <span className={`status-pill status-${t.status.toLowerCase()}`}>{t.status}</span>
                  </td>
                  <td>{t.reviewer_note || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="card">
        <h4>Bayesian Beta Trust Memory &amp; Reflexion Guardrails</h4>
        {trustMem.length === 0 ? (
          <p className="muted">No Trust Memory updates recorded yet — approve or reject a ticket above.</p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Agent</th>
                <th>Tool</th>
                <th>Beta (α, β)</th>
                <th>Prior ρ</th>
                <th>Reflexion Notes</th>
              </tr>
            </thead>
            <tbody>
              {trustMem.map((m, idx) => {
                const a = Number(m.alpha || 2);
                const b = Number(m.beta || 2);
                const rho = (a / (a + b)).toFixed(3);
                return (
                  <tr key={idx}>
                    <td className="mono">{m.agent_id}</td>
                    <td className="mono">{m.tool_name}</td>
                    <td className="mono">({a.toFixed(2)}, {b.toFixed(2)})</td>
                    <td className="mono">{rho}</td>
                    <td>{(m.reflexion_notes || []).map((n) => n.note).join(' | ') || '—'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
