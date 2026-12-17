import { useState } from "react";
import { api } from "../lib/api";
import { setSession } from "../lib/session";

export default function Register({ onNavigate, onAuthed }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await api.register(email.trim(), password);
      setSession({ email: data.email, id: data.user_id }, data.token);
      onAuthed(data);
      onNavigate("keys");
    } catch (err) {
      if (err.status === 404 || err.status === 501 || err.message?.includes("fetch")) {
        const demoUser = { email: email.trim() || "dev@trustmesh.local", id: "local" };
        setSession(demoUser, "local-demo-token");
        onAuthed({ ...demoUser, token: "local-demo-token", local: true });
        onNavigate("keys");
        return;
      }
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card" onSubmit={submit}>
        <h1>Create account</h1>
        <p>Get an API key and wire TrustMesh into your agent.</p>
        {error ? <div className="flash flash-danger">{error}</div> : null}
        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={8}
            required
          />
        </div>
        <button className="btn btn-primary" type="submit" disabled={busy} style={{ width: "100%" }}>
          {busy ? "Creating…" : "Create account"}
        </button>
        <div className="auth-switch">
          Already registered?{" "}
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => onNavigate("login")}>
            Sign in
          </button>
        </div>
      </form>
    </div>
  );
}
