import React from 'react';
import { AlertTriangle, CheckCircle2, HelpCircle, ShieldAlert, Sparkles, UserCheck } from 'lucide-react';

const DECISION_META = {
  ALLOW: { label: 'ALLOW', color: '#10b981', bg: 'rgba(16,185,129,0.14)', Icon: CheckCircle2 },
  ALLOW_WITH_CAVEAT: { label: 'ALLOW WITH CAVEAT', color: '#38bdf8', bg: 'rgba(56,189,248,0.14)', Icon: Sparkles },
  REQUIRE_VERIFICATION: { label: 'REQUIRE VERIFICATION', color: '#f59e0b', bg: 'rgba(245,158,11,0.15)', Icon: AlertTriangle },
  ASK_CLARIFICATION: { label: 'ASK CLARIFICATION', color: '#38bdf8', bg: 'rgba(56,189,248,0.15)', Icon: HelpCircle },
  HANDOFF_SPECIALIST: { label: 'HANDOFF SPECIALIST', color: '#a78bfa', bg: 'rgba(167,139,250,0.15)', Icon: UserCheck },
  ESCALATE_HUMAN: { label: 'ESCALATE HUMAN', color: '#f43f5e', bg: 'rgba(244,63,94,0.16)', Icon: ShieldAlert },
};

function SignalBar({ label, value, invertRisk = false }) {
  const pct = Math.max(0, Math.min(100, Math.round((value ?? 0) * 100)));
  let barColor = '#10b981';
  if (invertRisk) {
    barColor = pct >= 50 ? '#f43f5e' : pct >= 25 ? '#f59e0b' : '#10b981';
  } else {
    barColor = pct >= 70 ? '#10b981' : pct >= 45 ? '#f59e0b' : '#f43f5e';
  }

  return (
    <div className="signal-row">
      <div className="signal-head">
        <span>{label}</span>
        <span className="mono">{(value ?? 0).toFixed(2)}</span>
      </div>
      <div className="signal-track">
        <div className="signal-fill" style={{ width: `${pct}%`, backgroundColor: barColor }} />
      </div>
    </div>
  );
}

export default function TrustCard({ card }) {
  if (!card) {
    return (
      <div className="card empty-card">
        <p>Run a scenario in the Playground to inspect the live Explainable Trust Card.</p>
      </div>
    );
  }

  const meta = DECISION_META[card.decision] || DECISION_META.ALLOW;
  const Icon = meta.Icon;
  const conf = card.confidence?.calibrated ?? 0;
  const pct = Math.round(conf * 100);
  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - Math.max(0, Math.min(1, conf)));

  return (
    <div className="card trust-card">
      <div className="trust-card-header">
        <div className="gauge-wrap">
          <svg width="96" height="96" viewBox="0 0 96 96">
            <circle cx="48" cy="48" r={radius} className="gauge-bg" />
            <circle
              cx="48"
              cy="48"
              r={radius}
              className="gauge-fg"
              style={{
                stroke: meta.color,
                strokeDasharray: circumference,
                strokeDashoffset: dashOffset,
              }}
            />
          </svg>
          <div className="gauge-text">
            <span className="gauge-pct">{pct}%</span>
            <span className="gauge-sub">CONF</span>
          </div>
        </div>

        <div className="trust-card-meta">
          <div className="badge-row">
            <span className="decision-badge" style={{ color: meta.color, backgroundColor: meta.bg }}>
              <Icon size={14} /> {meta.label}
            </span>
            <span className={`risk-pill risk-${(card.risk_tier || 'LOW').toLowerCase()}`}>
              RISK: {card.risk_tier}
            </span>
          </div>
          <div className="meta-sub mono">
            Calibrated ({card.confidence?.calibration_method || 'platt_crc_v1'}) · τ ={' '}
            {(card.confidence?.threshold_tau ?? 0.5).toFixed(2)} · Raw {(card.confidence?.raw ?? conf).toFixed(2)}
          </div>
          {card.ticket_id && (
            <div className="ticket-pill">Human Ticket Queued: {card.ticket_id}</div>
          )}
          {card.target_specialist && (
            <div className="spec-pill">Routed To: {card.target_specialist}</div>
          )}
        </div>
      </div>

      <div className="signals-grid">
        <SignalBar label="Consistency (1 - Norm SE)" value={card.signals?.consistency} />
        <SignalBar label="Evidence (Bidir NLI)" value={card.signals?.evidence_bidir} />
        <SignalBar label="Trust Prior (Beta ρ)" value={card.signals?.trust_prior} />
        <SignalBar label="Semantic Entropy" value={Math.min(1, (card.signals?.semantic_entropy ?? 0) / 1.1)} invertRisk />
        <SignalBar label="Contradiction" value={card.signals?.contradiction} invertRisk />
        <SignalBar label="Input Ambiguity" value={card.signals?.ambiguity} invertRisk />
      </div>

      <div className="explain-box">
        <h4>Why Unsure / Policy Signals</h4>
        {card.why_unsure && card.why_unsure.length > 0 ? (
          <ul>
            {card.why_unsure.map((reason, idx) => (
              <li key={idx}>{reason}</li>
            ))}
          </ul>
        ) : (
          <p className="muted">All signals healthy — no uncertainty penalties triggered.</p>
        )}
      </div>

      {card.verification_actions && card.verification_actions.length > 0 && (
        <div className="explain-box verify-box">
          <h4>Verification &amp; Routing Actions</h4>
          <ul>
            {card.verification_actions.map((act, idx) => (
              <li key={idx}>{act}</li>
            ))}
          </ul>
        </div>
      )}

      {card.audit && (
        <div className="audit-footer mono">
          <span>Cert: {card.certificate_id}</span>
          <span>Provider: {card.audit.provider_used}</span>
          <span>Hash: {String(card.audit.record_hash || '').slice(0, 14)}…</span>
        </div>
      )}
    </div>
  );
}
