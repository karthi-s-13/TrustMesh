const API_BASE = import.meta.env.VITE_API_BASE || '/api';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return res.json();
}

export const api = {
  getHealth: () => request('/health'),
  compareAgents: (query, mode = 'live') =>
    request('/demo/compare', {
      method: 'POST',
      body: JSON.stringify({ query, mode }),
    }),
  resetDemo: () => request('/demo/reset', { method: 'POST' }),
  listTickets: () => request('/tickets'),
  resolveTicket: (ticketId, decision, reviewerNote = '') =>
    request(`/tickets/${ticketId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({
        decision,
        reviewer_id: 'demo_reviewer',
        reviewer_note: reviewerNote,
      }),
    }),
  getAuditLogs: () => request('/audit'),
  verifyAuditChain: () => request('/audit/verify'),
  getEvalResults: () => request('/eval/results'),
  getTrustMemory: () => request('/trust-memory'),
};
