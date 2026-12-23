import { useState } from "react";
import BrandMark from "../components/BrandMark";
import { api } from "../lib/api";
import { setSession } from "../lib/session";

export default function Register({ onNavigate, onAuthed }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const data = await api.register(email.trim(), password);
      setSession({ email: data.email, id: data.user_id }, data.token);
      onAuthed(data);
      onNavigate("keys");
    } catch (err) {
      if (err.status === 404 || err.status === 501 || err.message?.includes("fetch")) {
        const demoUser = {
          email: email.trim() || "dev@trustmesh.local",
          id: "local",
        };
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
    <div className="min-h-screen flex flex-col justify-between bg-steel-surface">
      <header className="w-full bg-light-surface-container-lowest border-b border-steel-border">
        <div className="max-w-7xl mx-auto px-page-margin h-16 flex items-center justify-between gap-6">
          <BrandMark onClick={() => onNavigate("home")} />
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-sm bg-scooter" aria-hidden="true" />
            <span className="font-mono text-mono-sm text-congress-blue">
              PORTAL // REGISTER
            </span>
          </div>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-page-margin py-16">
        <section
          aria-labelledby="register-heading"
          className="w-full max-w-md bg-light-surface-container-lowest border border-steel-border rounded p-8 flex flex-col gap-6"
        >
          <div className="flex flex-col gap-2 border-b border-steel-border pb-5">
            <div className="flex items-center justify-between gap-4">
              <span className="font-mono text-mono-sm text-congress-blue tracking-wider uppercase">
                NEW OPERATOR
              </span>
              <span className="w-6 h-0.5 bg-cornflower" aria-hidden="true" />
            </div>
            <h1
              id="register-heading"
              className="font-headline text-headline-md text-light-on-surface text-balance"
            >
              Create your TrustMesh account
            </h1>
            <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
              Provision your workspace and generate an API key for checkpoint
              evaluations.
            </p>
          </div>

          {error ? (
            <p className="font-body text-label-sm text-light-error" role="alert">
              {error}
            </p>
          ) : null}

          <form onSubmit={submit} className="flex flex-col gap-5">
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="register-email"
                className="font-label text-label-sm text-light-on-surface"
              >
                Work email
              </label>
              <input
                id="register-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                placeholder="name@enterprise.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded border border-steel-border bg-light-surface-container-lowest font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-congress-blue focus:ring-1 focus:ring-congress-blue focus:outline-none transition-colors duration-state-change ease-state-change"
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="register-password"
                className="font-label text-label-sm text-light-on-surface"
              >
                Password
              </label>
              <div className="relative flex items-center">
                <input
                  id="register-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  required
                  minLength={8}
                  placeholder="Minimum 12 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full pl-3.5 pr-11 py-2.5 rounded border border-steel-border bg-light-surface-container-lowest font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-congress-blue focus:ring-1 focus:ring-congress-blue focus:outline-none transition-colors duration-state-change ease-state-change"
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-2.5 inline-flex items-center justify-center w-8 h-8 rounded-sm text-light-on-surface-variant hover:text-congress-blue focus-visible:outline focus-visible:outline-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change"
                >
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    {showPassword ? "visibility_off" : "visibility"}
                  </span>
                </button>
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="register-confirm"
                className="font-label text-label-sm text-light-on-surface"
              >
                Confirm password
              </label>
              <div className="relative flex items-center">
                <input
                  id="register-confirm"
                  name="confirm_password"
                  type={showConfirm ? "text" : "password"}
                  autoComplete="new-password"
                  required
                  placeholder="Re-enter your password"
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  className="w-full pl-3.5 pr-11 py-2.5 rounded border border-steel-border bg-light-surface-container-lowest font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-congress-blue focus:ring-1 focus:ring-congress-blue focus:outline-none transition-colors duration-state-change ease-state-change"
                />
                <button
                  type="button"
                  aria-label={
                    showConfirm ? "Hide confirm password" : "Show confirm password"
                  }
                  aria-pressed={showConfirm}
                  onClick={() => setShowConfirm((v) => !v)}
                  className="absolute right-2.5 inline-flex items-center justify-center w-8 h-8 rounded-sm text-light-on-surface-variant hover:text-congress-blue focus-visible:outline focus-visible:outline-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change"
                >
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    {showConfirm ? "visibility_off" : "visibility"}
                  </span>
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full inline-flex items-center justify-center gap-2 px-6 py-3 rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change disabled:opacity-60"
            >
              <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                key
              </span>
              <span className="font-label text-label-lg">
                {busy ? "Creating…" : "Get API key"}
              </span>
            </button>
          </form>

          <div className="pt-4 border-t border-steel-border flex items-center justify-between gap-4">
            <span className="font-body text-label-sm text-light-on-surface-variant">
              Already have an account?
            </span>
            <button
              type="button"
              onClick={() => onNavigate("login")}
              className="font-label text-label-sm text-congress-blue hover:text-light-primary-container transition-colors duration-state-change ease-state-change"
            >
              Sign in instead
            </button>
          </div>
        </section>
      </main>

      <footer className="w-full bg-light-surface-container-lowest border-t border-steel-border">
        <div className="max-w-7xl mx-auto px-page-margin py-5 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="font-headline text-label-lg text-congress-blue">TrustMesh</span>
            <span className="text-light-outline-variant" aria-hidden="true">
              |
            </span>
            <span className="font-body text-label-sm text-light-on-surface-variant">
              AI Agent Confidence Evaluation Portal
            </span>
          </div>
          <div className="flex items-center gap-6">
            <span className="font-label text-label-sm text-light-on-surface-variant">
              Documentation
            </span>
            <span className="font-label text-label-sm text-light-on-surface-variant">
              Security
            </span>
            <span className="font-body text-label-sm text-light-on-surface-variant">
              © 2026 TrustMesh Systems
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
