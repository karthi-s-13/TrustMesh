const BASE =
  import.meta.env.VITE_TRUSTMESH_URL ||
  (typeof window !== "undefined" ? "/api" : "http://127.0.0.1:8080");

async function req(path, { method = "GET", body, token } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    const err = new Error(data?.detail || res.statusText || "request_failed");
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  base: BASE,
  register: (email, password) =>
    req("/v1/auth/register", { method: "POST", body: { email, password } }),
  login: (email, password) =>
    req("/v1/auth/login", { method: "POST", body: { email, password } }),
  listKeys: (token) => req("/v1/keys", { token }),
  createKey: (token, label) =>
    req("/v1/keys", { method: "POST", body: { label }, token }),
  revokeKey: (token, id) => req(`/v1/keys/${id}`, { method: "DELETE", token }),
  listRuns: (token) => req("/v1/runs", { token }),
  getRun: (token, id) => req(`/v1/runs/${id}`, { token }),
  startLiveAsk: (token, body) =>
    req("/v1/agent/live", { method: "POST", body, token }),
  evaluate: (token, body) =>
    req("/v1/evaluate", { method: "POST", body, token }),
};
