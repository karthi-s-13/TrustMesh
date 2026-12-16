import React, { useEffect, useState } from 'react';
import { CheckCircle2, Lock, RefreshCw, ShieldAlert } from 'lucide-react';
import { api } from '../api';

export default function AuditVerifier() {
  const [records, setRecords] = useState([]);
  const [verify, setVerify] = useState(null);

  async function load() {
    try {
      const [logs, v] = await Promise.all([api.getAuditLogs(), api.verifyAuditChain()]);
      setRecords(logs.slice().reverse());
      setVerify(v);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="stack">
      <div className="card audit-banner">
        <div className="section-head">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {verify?.valid ? <CheckCircle2 color="#10b981" size={20} /> : <ShieldAlert color="#f43f5e" size={20} />}
            <div>
              <strong>SHA-256 Hash-Chained Audit Trail</strong>
              <div className="muted mono">{verify ? verify.message : 'Checking integrity...'}</div>
            </div>
          </div>
          <button className="btn-primary" onClick={load}>
            <RefreshCw size={14} /> Verify SHA-256 Chain
          </button>
        </div>
      </div>

      <div className="card">
        <table className="data-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Session</th>
              <th>Decision</th>
              <th>Risk</th>
              <th>Conf</th>
              <th>Provider</th>
              <th>Record Hash (SHA-256)</th>
            </tr>
          </thead>
          <tbody>
            {records.length === 0 ? (
              <tr>
                <td colSpan="7" className="muted" style={{ textAlign: 'center', padding: 20 }}>
                  No audit certificates recorded yet. Run any scenario in the Live Playground!
                </td>
              </tr>
            ) : (
              records.map((r) => (
                <tr key={r.id}>
                  <td className="mono">{r.seq_num}</td>
                  <td className="mono">{String(r.session_id).slice(0, 14)}</td>
                  <td className="mono">{r.decision}</td>
                  <td className="mono">{r.risk_tier}</td>
                  <td className="mono">{Number(r.calibrated_confidence).toFixed(2)}</td>
                  <td className="mono">{r.provider_used || 'trustmesh'}</td>
                  <td className="mono">
                    <Lock size={11} style={{ marginRight: 4 }} />
                    {String(r.record_hash).slice(0, 16)}…
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
