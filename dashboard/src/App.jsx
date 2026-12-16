import React, { useEffect, useState } from 'react';
import { Activity, BarChart3, Lock, PlayCircle, Shield, ShieldAlert } from 'lucide-react';
import { api } from './api';
import AuditVerifier from './components/AuditVerifier';
import EscalationQueue from './components/EscalationQueue';
import EvalCharts from './components/EvalCharts';
import LivePlayground from './components/LivePlayground';

export default function App() {
  const [tab, setTab] = useState('playground');
  const [health, setHealth] = useState(null);
  const [pendingCount, setPendingCount] = useState(0);

  async function refreshStatus() {
    try {
      const [h, tickets] = await Promise.all([api.getHealth(), api.listTickets()]);
      setHealth(h);
      setPendingCount(tickets.filter((t) => t.status === 'PENDING').length);
    } catch {
      setHealth(null);
    }
  }

  useEffect(() => {
    refreshStatus();
  }, []);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <Shield size={24} color="#38bdf8" />
          <div>
            <h1>TrustMesh</h1>
            <span>Agent-Agnostic Confidence &amp; Reliability Control Plane</span>
          </div>
        </div>

        <div className="status-group">
          <span className={`conn-pill ${health ? 'ok' : 'err'}`}>
            <Activity size={13} /> {health ? `API v${health.version}` : 'Backend Offline'}
          </span>
          <span className={`conn-pill ${health?.supabase_connected ? 'ok' : 'warn'}`}>
            {health?.supabase_connected ? 'Supabase Postgres Connected' : 'In-Memory Store'}
          </span>
        </div>
      </header>

      <nav className="tabs">
        <button className={tab === 'playground' ? 'active' : ''} onClick={() => setTab('playground')}>
          <PlayCircle size={16} /> Live Playground
        </button>
        <button className={tab === 'escalations' ? 'active' : ''} onClick={() => setTab('escalations')}>
          <ShieldAlert size={16} /> Human Escalations
          {pendingCount > 0 && <span className="count-badge">{pendingCount}</span>}
        </button>
        <button className={tab === 'eval' ? 'active' : ''} onClick={() => setTab('eval')}>
          <BarChart3 size={16} /> Deliverable 4 Benchmark
        </button>
        <button className={tab === 'audit' ? 'active' : ''} onClick={() => setTab('audit')}>
          <Lock size={16} /> SHA-256 Audit Chain
        </button>
      </nav>

      <main className="main-content">
        {tab === 'playground' && <LivePlayground onActivity={refreshStatus} />}
        {tab === 'escalations' && <EscalationQueue onCountChange={setPendingCount} />}
        {tab === 'eval' && <EvalCharts />}
        {tab === 'audit' && <AuditVerifier />}
      </main>
    </div>
  );
}
