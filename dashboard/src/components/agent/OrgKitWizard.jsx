import { useState } from "react";
import { ORG_KIT_STEPS } from "../../fixtures/orgKit";

const KEYWORDS = new Set([
  "import",
  "from",
  "def",
  "return",
  "if",
  "else",
  "class",
  "with",
  "as",
  "pass",
  "None",
  "True",
  "False",
  "and",
  "or",
  "not",
  "in",
  "async",
  "await",
]);

const TOKEN =
  /(\#.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b\d+(?:\.\d+)?\b|\b(?:import|from|def|return|if|else|class|with|as|pass|None|True|False|and|or|not|in|async|await)\b|[A-Za-z_][\w]*(?=\s*\()|[A-Za-z_][\w]*)/gm;

function highlightCode(text) {
  const source = String(text || "");
  const nodes = [];
  let last = 0;
  let k = 0;
  for (const m of source.matchAll(TOKEN)) {
    const idx = m.index ?? 0;
    const t = m[0];
    if (idx > last) {
      nodes.push(
        <span key={k++} className="tok-plain">
          {source.slice(last, idx)}
        </span>,
      );
    }
    let cls = "tok-plain";
    if (t.startsWith("#")) cls = "tok-comment";
    else if (/^["']/.test(t)) cls = "tok-str";
    else if (/^\d/.test(t)) cls = "tok-num";
    else if (KEYWORDS.has(t)) cls = "tok-kw";
    else if (
      /^[A-Za-z_][\w]*$/.test(t) &&
      /^\s*\(/.test(source.slice(idx + t.length))
    )
      cls = "tok-fn";
    else if (/^[A-Z_][A-Z0-9_]+$/.test(t)) cls = "tok-const";
    nodes.push(
      <span key={k++} className={cls}>
        {t}
      </span>,
    );
    last = idx + t.length;
  }
  if (last < source.length) {
    nodes.push(
      <span key={k++} className="tok-plain">
        {source.slice(last)}
      </span>,
    );
  }
  return nodes;
}

export default function OrgKitWizard({ open, onCancel, onComplete }) {
  const [step, setStep] = useState(0);
  const [accepted, setAccepted] = useState(() => new Set());

  if (!open) return null;

  const current = ORG_KIT_STEPS[step];
  const last = step === ORG_KIT_STEPS.length - 1;
  const used = accepted.has(current.id);

  function useFile() {
    setAccepted((prev) => new Set(prev).add(current.id));
  }

  function next() {
    if (!accepted.has(current.id)) return;
    if (last) onComplete?.([...accepted]);
    else setStep((s) => s + 1);
  }

  function back() {
    if (step === 0) onCancel?.();
    else setStep((s) => s - 1);
  }

  return (
    <div className="tm-modal-scrim" role="presentation" onClick={onCancel}>
      <div
        className="tm-modal tm-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="tm-kit-title"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="tm-wizard-head">
          <h3
            id="tm-kit-title"
            className="font-headline text-title-lg text-light-on-surface"
          >
            Wire TrustMesh into the agent
          </h3>
          <div
            className="tm-wizard-dots"
            aria-label={`Step ${step + 1} of ${ORG_KIT_STEPS.length}`}
          >
            {ORG_KIT_STEPS.map((s, i) => (
              <span
                key={s.id}
                className={`tm-wizard-dot${i === step ? " active" : ""}${
                  accepted.has(s.id) ? " done" : ""
                }`}
              />
            ))}
          </div>
        </div>

        <p className="font-mono text-mono-sm text-congress-blue">
          {step + 1} / {ORG_KIT_STEPS.length} · {current.title}
        </p>
        <p className="font-body text-label-sm text-light-on-surface-variant">
          {current.blurb}
        </p>

        <div className="tm-kit-file">
          <div className="tm-kit-code">
            <div className="tm-kit-code-bar">
              <span className="tm-kit-filename">{current.filename}</span>
            </div>
            <pre className="tm-kit-preview">
              <code>{highlightCode(current.preview)}</code>
            </pre>
          </div>
          <button
            type="button"
            className={used ? "tm-btn-primary" : "tm-btn-outline"}
            onClick={useFile}
          >
            {used ? "Org file accepted" : "Use org file"}
          </button>
        </div>

        <div className="tm-modal-actions">
          <button type="button" className="tm-btn-ghost" onClick={back}>
            {step === 0 ? "Cancel" : "Back"}
          </button>
          <button
            type="button"
            className="tm-btn-primary"
            disabled={!used}
            onClick={next}
          >
            {last ? "Inject TrustMesh" : "Continue"}
          </button>
        </div>
      </div>
    </div>
  );
}
