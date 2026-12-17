import { useEffect, useMemo, useState } from "react";
import { DOC_GROUPS, DOC_PAGES, getPage } from "./content/catalog";
import CodeBlock from "./CodeBlock";

function renderBlock(block, key) {
  if (!block) return null;
  if (block.type === "p") return <p key={key}>{block.text}</p>;
  if (block.type === "lead")
    return (
      <p className="docs-lead" key={key}>
        {block.text}
      </p>
    );
  if (block.type === "h3")
    return (
      <h3 id={block.id || undefined} key={key}>
        {block.text}
      </h3>
    );
  if (block.type === "h4") return <h4 key={key}>{block.text}</h4>;
  if (block.type === "ul")
    return (
      <ul key={key}>
        {block.items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    );
  if (block.type === "ol")
    return (
      <ol key={key}>
        {block.items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ol>
    );
  if (block.type === "note")
    return (
      <aside className={`docs-note ${block.tone || ""}`} key={key}>
        <strong>{block.title || "Note"}</strong>
        <p>{block.text}</p>
      </aside>
    );
  if (block.type === "pre")
    return <CodeBlock key={key} code={block.code} label={block.label} />;
  if (block.type === "table")
    return (
      <div className="docs-table-wrap" key={key}>
        <table className="table docs-table">
          <thead>
            <tr>
              {block.headers.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {block.rows.map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  return null;
}

export default function DocsShell({
  initialPageId = "overview",
  onNavigateApp,
}) {
  const [activeId, setActiveId] = useState(initialPageId);
  const page = useMemo(() => getPage(activeId), [activeId]);
  const toc = useMemo(
    () =>
      (page?.blocks || []).filter((b) => b.type === "h3").map((b) => b.text),
    [page],
  );

  useEffect(() => {
    setActiveId(initialPageId);
  }, [initialPageId]);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [activeId]);

  return (
    <div className="docs-shell">
      <aside className="docs-nav" aria-label="Documentation">
        <div className="docs-nav-head">
          <strong>Documentation</strong>
          <span className="mono">v0.2</span>
        </div>
        {DOC_GROUPS.map((group) => (
          <div className="docs-nav-group" key={group.id}>
            <div className="docs-nav-label">{group.label}</div>
            {DOC_PAGES.filter((p) => p.group === group.id).map((p) => (
              <button
                key={p.id}
                type="button"
                className={p.id === activeId ? "active" : ""}
                onClick={() => setActiveId(p.id)}
              >
                {p.title}
              </button>
            ))}
          </div>
        ))}
        {onNavigateApp ? (
          <div className="docs-nav-foot">
            <button
              type="button"
              className="btn btn-quiet"
              onClick={() => onNavigateApp("lab")}
            >
              Open Lab
            </button>
            <button
              type="button"
              className="btn btn-quiet"
              onClick={() => onNavigateApp("admin")}
            >
              Open Admin
            </button>
          </div>
        ) : null}
      </aside>

      <article className="docs-article">
        <header className="docs-article-head">
          <p className="docs-kicker">{page?.groupLabel}</p>
          <h1>{page?.title}</h1>
          {page?.summary ? <p className="docs-lead">{page.summary}</p> : null}
        </header>
        <div className="docs-body">
          {(page?.blocks || []).map((block, i) =>
            renderBlock(block, `${page.id}-${i}`),
          )}
        </div>
        <footer className="docs-pager">
          {page?.prev ? (
            <button
              type="button"
              className="btn btn-quiet"
              onClick={() => setActiveId(page.prev)}
            >
              ← {getPage(page.prev)?.title}
            </button>
          ) : (
            <span />
          )}
          {page?.next ? (
            <button
              type="button"
              className="btn btn-mint"
              onClick={() => setActiveId(page.next)}
            >
              {getPage(page.next)?.title} →
            </button>
          ) : null}
        </footer>
      </article>

      <aside className="docs-toc" aria-label="On this page">
        <div className="docs-nav-label">On this page</div>
        {toc.length === 0 ? <p className="empty">Overview</p> : null}
        {toc.map((t) => (
          <div key={t} className="docs-toc-item">
            {t}
          </div>
        ))}
      </aside>
    </div>
  );
}
