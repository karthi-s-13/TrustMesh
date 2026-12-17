import { useEffect, useState } from "react";
import { api } from "../lib/api";
import {
  createLocalKey,
  getToken,
  listLocalKeys,
  revokeLocalKey,
} from "../lib/session";

export default function ApiKeys() {
  const [keys, setKeys] = useState([]);
  const [fresh, setFresh] = useState(null);
  const [error, setError] = useState("");
  const [label, setLabel] = useState("Default");
  const token = getToken();
  const localMode = token === "local-demo-token";

  async function refresh() {
    setError("");
    if (localMode) {
      setKeys(listLocalKeys());
      return;
    }
    try {
      const data = await api.listKeys(token);
      setKeys(data.keys || data || []);
    } catch (err) {
      setKeys(listLocalKeys());
      setError("Using local key store (API unavailable).");
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function createKey() {
    setError("");
    setFresh(null);
    if (localMode) {
      const row = createLocalKey(label || "Default");
      setFresh(row._plaintext_once);
      setKeys(listLocalKeys());
      return;
    }
    try {
      const data = await api.createKey(token, label || "Default");
      setFresh(data.key || data.api_key);
      await refresh();
    } catch (err) {
      const row = createLocalKey(label || "Default");
      setFresh(row._plaintext_once);
      setKeys(listLocalKeys());
      setError("API unavailable — created a local demo key.");
    }
  }

  async function revoke(id) {
    if (localMode) {
      setKeys(revokeLocalKey(id));
      return;
    }
    try {
      await api.revokeKey(token, id);
      await refresh();
    } catch {
      setKeys(revokeLocalKey(id));
    }
  }

  async function copyFresh() {
    if (!fresh) return;
    await navigator.clipboard.writeText(fresh);
  }

  return (
    <div className="stack">
      <p className="page-lead">
        Create a secret key for the Python SDK. The full key is shown once — store it like an
        OpenAI key.
      </p>
      {error ? <div className="flash flash-warn">{error}</div> : null}
      {fresh ? (
        <div className="panel panel-pad">
          <div className="flash flash-ok">Copy your key now. You will not see it again.</div>
          <div className="key-reveal">{fresh}</div>
          <div className="row-actions" style={{ marginTop: "0.75rem" }}>
            <button type="button" className="btn btn-primary btn-sm" onClick={copyFresh}>
              Copy key
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setFresh(null)}>
              Dismiss
            </button>
          </div>
        </div>
      ) : null}

      <div className="panel">
        <div className="panel-head">
          <h2>Your keys</h2>
          <div className="row-actions">
            <input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="Label"
              style={{
                border: "1px solid var(--line-strong)",
                borderRadius: 8,
                padding: "0.4rem 0.6rem",
                width: 140,
              }}
            />
            <button type="button" className="btn btn-accent btn-sm" onClick={createKey}>
              Create key
            </button>
          </div>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Key</th>
              <th>Created</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {keys.length === 0 ? (
              <tr>
                <td colSpan={5} className="empty">
                  No keys yet. Create one to call evaluate from your agent.
                </td>
              </tr>
            ) : (
              keys.map((k) => (
                <tr key={k.id}>
                  <td>{k.label || "Default"}</td>
                  <td>
                    <span className="chip">
                      {k.prefix || "tm_…"}…{k.hint || "····"}
                    </span>
                  </td>
                  <td>{k.created_at ? new Date(k.created_at).toLocaleString() : "—"}</td>
                  <td>
                    <span className={`badge ${k.revoked ? "badge-escalate" : "badge-answer"}`}>
                      {k.revoked ? "revoked" : "active"}
                    </span>
                  </td>
                  <td>
                    {!k.revoked ? (
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => revoke(k.id)}
                      >
                        Revoke
                      </button>
                    ) : null}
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
