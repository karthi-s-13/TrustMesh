import { useState } from "react";

export default function CodeBlock({ code, label = "python" }) {
  const [copied, setCopied] = useState(false);
  const text = String(code || "").replace(/^\n/, "").replace(/\n$/, "");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="code-panel">
      <div className="code-panel-bar">
        <span>{label}</span>
        <button type="button" className="btn btn-ghost btn-sm" onClick={copy}>
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre>{text}</pre>
    </div>
  );
}
