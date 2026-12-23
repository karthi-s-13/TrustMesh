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
  const [env, setEnv] = useState("production");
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
    } catch {
      setKeys(listLocalKeys());
      setError("Using local key store (API unavailable).");
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function createKey(e) {
    e?.preventDefault?.();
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
    } catch {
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

  const activeCount = keys.filter((k) => !k.revoked).length;

  return (
    <div className="flex flex-col gap-6 flex-1">
      <div className="flex flex-col gap-1">
        <h2 className="font-headline text-headline-md text-light-on-surface">
          Bearer Credentials
        </h2>
        <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
          Issue scoped API keys to authenticate checkpoint evaluate calls and
          signed Trust Card retrieval.
        </p>
      </div>

      {error ? (
        <p className="font-body text-label-sm text-light-error" role="alert">
          {error}
        </p>
      ) : null}

      {fresh ? (
        <section className="bg-light-surface-container-low border border-congress-blue rounded p-6 flex flex-col gap-4">
          <div className="flex items-center justify-between gap-4">
            <span className="font-mono text-mono-sm text-congress-blue tracking-wider uppercase">
              COPY ONCE
            </span>
            <span className="w-6 h-0.5 bg-scooter" aria-hidden="true" />
          </div>
          <p className="font-body text-body-md text-light-on-surface">
            Copy your key now. You will not see it again.
          </p>
          <code className="font-mono text-mono-sm text-congress-blue break-all bg-light-surface-container-lowest border border-steel-border rounded px-3 py-2.5">
            {fresh}
          </code>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={copyFresh}
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors duration-state-change ease-state-change"
            >
              <span
                className="material-symbols-outlined text-title-lg"
                aria-hidden="true"
              >
                content_copy
              </span>
              <span className="font-label text-label-lg">Copy key</span>
            </button>
            <button
              type="button"
              onClick={() => setFresh(null)}
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded border border-steel-border bg-light-surface-container-lowest text-light-on-surface hover:border-congress-blue transition-colors duration-state-change ease-state-change"
            >
              <span className="font-label text-label-lg">Dismiss</span>
            </button>
          </div>
        </section>
      ) : null}

      <section
        aria-labelledby="create-key-heading"
        className="bg-light-surface-container-lowest border border-steel-border rounded p-6 flex flex-col gap-5"
      >
        <div className="flex items-center justify-between gap-4 border-b border-steel-border pb-3">
          <h3
            id="create-key-heading"
            className="font-headline text-title-lg text-light-on-surface"
          >
            Create API key
          </h3>
          <span className="font-mono text-mono-sm text-congress-blue">
            01 // PROVISION
          </span>
        </div>

        <form
          onSubmit={createKey}
          className="grid grid-cols-1 md:grid-cols-[1fr_200px_auto] gap-4 items-end"
        >
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="key-name"
              className="font-label text-label-sm text-light-on-surface"
            >
              Key label
            </label>
            <input
              id="key-name"
              name="key_name"
              type="text"
              required
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="e.g. prod-refund-gateway"
              className="w-full px-3.5 py-2.5 rounded border border-steel-border bg-light-surface-container-lowest font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-congress-blue focus:ring-1 focus:ring-congress-blue focus:outline-none transition-colors duration-state-change ease-state-change"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="key-env"
              className="font-label text-label-sm text-light-on-surface"
            >
              Environment
            </label>
            <select
              id="key-env"
              name="environment"
              value={env}
              onChange={(e) => setEnv(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded border border-steel-border bg-light-surface-container-lowest font-body text-body-md text-light-on-surface focus:border-congress-blue focus:ring-1 focus:ring-congress-blue focus:outline-none transition-colors duration-state-change ease-state-change"
            >
              <option value="production">Production</option>
              <option value="staging">Staging</option>
              <option value="sandbox">Sandbox</option>
            </select>
          </div>

          <button
            type="submit"
            className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change"
          >
            <span
              className="material-symbols-outlined text-title-lg"
              aria-hidden="true"
            >
              key
            </span>
            <span className="font-label text-label-lg">Create key</span>
          </button>
        </form>
      </section>

      <section
        aria-labelledby="keys-table-heading"
        className="bg-light-surface-container-lowest border border-steel-border rounded overflow-hidden flex flex-col"
      >
        <div className="px-6 py-4 border-b border-steel-border flex items-center justify-between gap-4">
          <h3
            id="keys-table-heading"
            className="font-headline text-title-lg text-light-on-surface"
          >
            Issued API keys
          </h3>
          <span className="font-mono text-mono-sm text-congress-blue">
            02 // REGISTRY · {activeCount} ACTIVE
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-steel-surface border-b border-steel-border">
              <tr>
                <th
                  scope="col"
                  className="px-6 py-3 font-mono text-mono-sm text-light-on-surface-variant uppercase tracking-wider"
                >
                  Name
                </th>
                <th
                  scope="col"
                  className="px-6 py-3 font-mono text-mono-sm text-light-on-surface-variant uppercase tracking-wider"
                >
                  Secret
                </th>
                <th
                  scope="col"
                  className="px-6 py-3 font-mono text-mono-sm text-light-on-surface-variant uppercase tracking-wider"
                >
                  Environment
                </th>
                <th
                  scope="col"
                  className="px-6 py-3 font-mono text-mono-sm text-light-on-surface-variant uppercase tracking-wider"
                >
                  Created
                </th>
                <th
                  scope="col"
                  className="px-6 py-3 font-mono text-mono-sm text-light-on-surface-variant uppercase tracking-wider"
                >
                  Status
                </th>
                <th
                  scope="col"
                  className="px-6 py-3 font-mono text-mono-sm text-light-on-surface-variant uppercase tracking-wider text-right"
                >
                  Action
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-steel-border">
              {keys.length === 0 ? (
                <tr>
                  <td
                    colSpan={6}
                    className="px-6 py-8 font-body text-body-md text-light-on-surface-variant text-center"
                  >
                    No keys yet. Create one to call evaluate from your agent.
                  </td>
                </tr>
              ) : (
                keys.map((k) => (
                  <tr
                    key={k.id}
                    className="hover:bg-steel-surface transition-colors duration-state-change ease-state-change"
                  >
                    <td className="px-6 py-4 font-headline text-label-lg text-light-on-surface">
                      {k.label || "Default"}
                    </td>
                    <td className="px-6 py-4">
                      <code className="font-mono text-mono-sm text-congress-blue tabular-nums">
                        {k.prefix || "tm_…"}…{k.hint || "····"}
                      </code>
                    </td>
                    <td className="px-6 py-4">
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded bg-light-surface-container border border-cornflower font-mono text-mono-sm text-congress-blue">
                        {env === "production"
                          ? "Production"
                          : env === "staging"
                            ? "Staging"
                            : "Sandbox"}
                      </span>
                    </td>
                    <td className="px-6 py-4 font-body text-label-sm text-light-on-surface-variant tabular-nums">
                      {k.created_at
                        ? new Date(k.created_at).toLocaleDateString()
                        : "—"}
                    </td>
                    <td className="px-6 py-4 font-mono text-mono-sm text-light-on-surface-variant">
                      {k.revoked ? "revoked" : "active"}
                    </td>
                    <td className="px-6 py-4 text-right">
                      {!k.revoked ? (
                        <button
                          type="button"
                          onClick={() => revoke(k.id)}
                          className="inline-flex items-center justify-center px-3 py-1.5 rounded border border-steel-border bg-light-surface-container-lowest font-label text-label-sm text-light-error hover:border-light-error hover:bg-steel-surface transition-colors duration-state-change ease-state-change"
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
      </section>
    </div>
  );
}
