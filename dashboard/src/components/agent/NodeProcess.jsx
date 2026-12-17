import { useEffect, useState } from "react";

/**
 * Modular process tray under a flow node.
 * Running → open. Done → collapses but stays available.
 */
export default function NodeProcess({
  status = "idle",
  title = "Process",
  summary = "",
  children,
  forceOpen,
  onOpenChange,
}) {
  const running = status === "running";
  const done = status === "done" || status === "skipped";
  const hasBody = Boolean(children);
  const [open, setOpen] = useState(running);

  useEffect(() => {
    if (typeof forceOpen === "boolean") {
      setOpen(forceOpen);
      return;
    }
    if (running) setOpen(true);
    else if (done) setOpen(false);
  }, [running, done, forceOpen]);

  if (!hasBody && status === "idle") return null;

  function toggle() {
    const next = !open;
    setOpen(next);
    onOpenChange?.(next);
  }

  return (
    <div
      className={`node-process${running ? " live" : ""}${done ? " done" : ""}`}
    >
      <button
        type="button"
        className="node-process-head"
        onClick={toggle}
        aria-expanded={open}
      >
        <span className={`node-process-dot ${status}`} />
        <span className="node-process-title">
          {running ? <span className="agent-shimmer">{title}</span> : title}
        </span>
        {summary ? (
          <span className="node-process-summary mono">{summary}</span>
        ) : null}
        <svg
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          style={{ transform: open ? "rotate(180deg)" : "none" }}
          aria-hidden
        >
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      <div
        className="node-process-body"
        style={{
          gridTemplateRows: open ? "1fr" : "0fr",
          opacity: open ? 1 : 0,
        }}
      >
        <div className="node-process-inner">{children}</div>
      </div>
    </div>
  );
}
