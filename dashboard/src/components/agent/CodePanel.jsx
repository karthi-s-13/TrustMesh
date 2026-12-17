import { useCallback, useState } from "react";

const KEYWORDS = new Set([
  "import", "from", "export", "default", "async", "function", "const", "let", "var",
  "await", "return", "if", "else", "for", "while", "new", "throw", "try", "catch",
  "null", "true", "false", "undefined", "def", "class", "with", "as", "pass", "None",
  "True", "False",
]);
const TOKEN =
  /("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`|\b\d+(?:\.\d+)?\b|\b(?:import|from|export|default|async|function|const|let|var|await|return|if|else|for|while|new|throw|try|catch|null|true|false|undefined|def|class|with|as|pass|None|True|False)\b|[A-Za-z_$][\w$]*(?=\s*\())/g;

function highlight(text) {
  const nodes = [];
  let last = 0;
  let k = 0;
  for (const m of String(text).matchAll(TOKEN)) {
    const idx = m.index ?? 0;
    const t = m[0];
    if (idx > last) nodes.push(<span key={k++}>{text.slice(last, idx)}</span>);
    let color = "var(--ink)";
    let weight;
    if (/^["'`]/.test(t) || /^\d/.test(t)) color = "var(--orange)";
    else if (KEYWORDS.has(t)) color = "var(--accent-ink)";
    else weight = 500;
    nodes.push(
      <span key={k++} style={{ color, fontWeight: weight }}>
        {t}
      </span>,
    );
    last = idx + t.length;
  }
  if (last < String(text).length) nodes.push(<span key={k++}>{text.slice(last)}</span>);
  return nodes;
}

function Pieces({ pieces }) {
  return pieces.map((p, i) => {
    if (!p.change) return <span key={i}>{highlight(p.text)}</span>;
    const add = p.change === "add";
    return (
      <span
        key={i}
        className="code-piece"
        style={{
          background: `color-mix(in srgb, var(--${add ? "green" : "red"}) 18%, transparent)`,
        }}
      >
        {highlight(p.text)}
      </span>
    );
  });
}

export default function CodePanel({
  variant = "Code",
  lines,
  code = "",
  diff = [],
  filename = "snippet",
  onCopy,
}) {
  const [copied, setCopied] = useState(false);
  const isDiff = variant === "Diff";
  const list = lines || String(code || "").replace(/\n$/, "").split("\n");
  const raw = code || list.join("\n");

  const copy = useCallback(() => {
    navigator.clipboard.writeText(raw).then(() => {
      setCopied(true);
      onCopy?.(raw);
      setTimeout(() => setCopied(false), 1500);
    });
  }, [raw, onCopy]);

  const added = diff.filter((r) => r.type === "add").length;
  const removed = diff.filter((r) => r.type === "del").length;

  return (
    <div className="code-panel-agent">
      <div className="code-panel-agent-bar">
        <span className="mono">{filename}</span>
        {isDiff ? (
          <span className="mono code-diff-stat">
            <span className="add">+{added}</span>
            <span className="del">-{removed}</span>
          </span>
        ) : (
          <button type="button" className="btn btn-ghost btn-sm" onClick={copy}>
            {copied ? "Copied" : "Copy"}
          </button>
        )}
      </div>
      <div className="code-panel-agent-body mono">
        {isDiff
          ? diff.map((r, i) => {
              const add = r.type === "add";
              const del = r.type === "del";
              const num = del ? r.old : r.cur;
              return (
                <div
                  key={i}
                  className={`code-row${add ? " add" : ""}${del ? " del" : ""}`}
                >
                  <span className={`code-gutter${add ? " add" : ""}${del ? " del" : ""}`}>
                    {num ?? ""}
                  </span>
                  <code>
                    <Pieces pieces={r.pieces || [{ text: "" }]} />
                  </code>
                </div>
              );
            })
          : list.map((line, i) => (
              <div key={i} className="code-row">
                <span className="code-gutter">{i + 1}</span>
                <code>{highlight(line)}</code>
              </div>
            ))}
      </div>
    </div>
  );
}
