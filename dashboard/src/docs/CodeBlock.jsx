import { useState } from "react";

export default function CodeBlock({ code, label }) {
  const [copied, setCopied] = useState(false);
  const text = String(code || "")
    .replace(/^\n/, "")
    .replace(/\n$/, "");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="docs-code">
      <div className="docs-code-bar">
        <span>{label || "code"}</span>
        <button
          type="button"
          className="btn btn-quiet docs-copy"
          onClick={copy}
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre>{text}</pre>
    </div>
  );
}
