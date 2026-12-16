const API_BASE = import.meta.env.VITE_TRUSTMESH_URL || "http://127.0.0.1:8080";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || res.statusText);
  }
  return res.json();
}

export const api = {
  base: API_BASE,
  getHealth: () => request("/health"),
  evaluate: (body) =>
    request("/v1/evaluate", { method: "POST", body: JSON.stringify(body) }),
  getTrustCard: (id) => request(`/v1/trust-cards/${id}`),
  listTickets: (status) =>
    request(
      status
        ? `/v1/tickets?status=${encodeURIComponent(status)}`
        : "/v1/tickets",
    ),
  resolveTicket: (id, body) =>
    request(`/v1/tickets/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  executeAction: (body) =>
    request("/v1/actions/execute", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getAuditLogs: () => request("/v1/audit"),
  verifyAuditChain: async () => {
    const data = await request("/v1/audit");
    return data.chain || data;
  },
  getTrustMemory: () => request("/v1/trust-memory"),
  getEvalResults: () => request("/v1/eval-runs"),
  getAdminOverview: () => request("/v1/admin/overview"),
};
