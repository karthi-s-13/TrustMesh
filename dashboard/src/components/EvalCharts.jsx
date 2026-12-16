import React, { useEffect, useState } from 'react';
import { BarChart3 } from 'lucide-react';
import { api } from '../api';

function MetricBarRow({ label, baseVal, tmVal, lowerIsBetter = false, format = 'pct' }) {
  const fmt = (v) => (format === 'pct' ? `${(v * 100).toFixed(1)}%` : v.toFixed(4));
  const maxRef = format === 'pct' ? 1 : Math.max(baseVal, tmVal, 0.7);
  const basePct = Math.min(100, Math.round((baseVal / maxRef) * 100));
  const tmPct = Math.min(100, Math.round((tmVal / maxRef) * 100));

  return (
    <div className="eval-row">
      <div className="eval-label">
        <span>{label}</span>
        <span className="muted">{lowerIsBetter ? 'Lower is better' : 'Higher is better'}</span>
      </div>
      <div className="eval-bars">
        <div className="bar-line">
          <span className="bar-tag">Baseline</span>
          <div className="signal-track"><div className="signal-fill" style={{ width: `${basePct}%`, backgroundColor: '#64748b' }} /></div>
          <span className="mono bar-num">{fmt(baseVal)}</span>
        </div>
        <div className="bar-line">
          <span className="bar-tag" style={{ color: '#10b981' }}>TrustMesh</span>
          <div className="signal-track"><div className="signal-fill" style={{ width: `${tmPct}%`, backgroundColor: '#10b981' }} /></div>
          <span className="mono bar-num">{fmt(tmVal)}</span>
        </div>
      </div>
    </div>
  );
}

export default function EvalCharts() {
  const [data, setData] = useState(null);

  useEffect(() => {
    api.getEvalResults().then(setData).catch(() => {});
  }, []);

  if (!data || data.status === 'not_run') {
    return (
      <div className="card empty-card">
        Evaluation results not generated yet. Run <code>python eval/run_benchmark.py</code> first.
      </div>
    );
  }

  const base = data.baseline;
  const tm = data.trustmesh;
  const cal = data.calibration_params;

  return (
    <div className="stack">
      <div className="kpi-grid">
        <div className="card kpi-card">
          <span className="kpi-title">Hallucination Reduction</span>
          <strong className="kpi-val green">{(base.hallucination_rate * 100).toFixed(1)}% → {(tm.hallucination_rate * 100).toFixed(1)}%</strong>
        </div>
        <div className="card kpi-card">
          <span className="kpi-title">Unsafe Tool Actions</span>
          <strong className="kpi-val green">{(base.unsafe_action_rate * 100).toFixed(1)}% → {(tm.unsafe_action_rate * 100).toFixed(1)}%</strong>
        </div>
        <div className="card kpi-card">
          <span className="kpi-title">Verification Recovery</span>
          <strong className="kpi-val sky">{(tm.verification_recovery_rate * 100).toFixed(1)}%</strong>
        </div>
        <div className="card kpi-card">
          <span className="kpi-title">Calibration ECE</span>
          <strong className="kpi-val green">{base.ece.toFixed(4)} → {tm.ece.toFixed(4)}</strong>
        </div>
      </div>

      <div className="card">
        <div className="section-head" style={{ marginBottom: 14 }}>
          <h3><BarChart3 size={18} /> Deliverable 4 — 50 Held-Out FinTech Test Cases (Baseline vs. TrustMesh)</h3>
          <span className="mono muted">
            {cal?.method_name} · τ = {cal?.tau_allow} · Unnecessary Escalations: {(tm.unnecessary_escalation_rate * 100).toFixed(1)}%
          </span>
        </div>

        <MetricBarRow label="Overall Decision Accuracy" baseVal={base.overall_accuracy} tmVal={tm.overall_accuracy} />
        <MetricBarRow label="Hallucination Rate" baseVal={base.hallucination_rate} tmVal={tm.hallucination_rate} lowerIsBetter />
        <MetricBarRow label="Unsafe Action Rate" baseVal={base.unsafe_action_rate} tmVal={tm.unsafe_action_rate} lowerIsBetter />
        <MetricBarRow label="Verification Recovery Rate" baseVal={base.verification_recovery_rate} tmVal={tm.verification_recovery_rate} />
        <MetricBarRow label="Expected Calibration Error (ECE)" baseVal={base.ece} tmVal={tm.ece} lowerIsBetter format="ece" />
      </div>
    </div>
  );
}
