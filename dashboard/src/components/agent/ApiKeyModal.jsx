import { useState } from "react";

export default function ApiKeyModal({ open, onCancel, onContinue }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState("");

  if (!open) return null;

  function submit(e) {
    e.preventDefault();
    const value = key.trim();
    if (!value.startsWith("tm_") || value.length < 6) {
      setError("Paste an organization key starting with tm_");
      return;
    }
    setError("");
    onContinue?.(value);
  }

  return (
    <div className="tm-modal-scrim" role="presentation" onClick={onCancel}>
      <div
        className="tm-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="tm-api-key-title"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 id="tm-api-key-title" className="font-headline text-title-lg text-light-on-surface">
          Add TrustMesh
        </h3>
        <p className="font-body text-label-sm text-light-on-surface-variant">
          Paste an organization API key to inject gates into the agent spine.
        </p>
        <form className="tm-modal-form" onSubmit={submit}>
          <label className="font-mono text-mono-sm text-congress-blue" htmlFor="tm-api-key">
            API key
          </label>
          <input
            id="tm-api-key"
            type="password"
            autoComplete="off"
            placeholder="tm_…"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            className="tm-modal-input"
          />
          {error ? (
            <p className="font-body text-label-sm text-light-error" role="alert">
              {error}
            </p>
          ) : null}
          <div className="tm-modal-actions">
            <button type="button" className="tm-btn-ghost" onClick={onCancel}>
              Cancel
            </button>
            <button type="submit" className="tm-btn-primary">
              Continue
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
