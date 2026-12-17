import { useLayoutEffect, useMemo, useRef, useState } from "react";
import NodeProcess from "./NodeProcess";

const mix = (hue, pct, base = "var(--surface)") =>
  `color-mix(in srgb, ${hue} ${pct}%, ${base})`;

const PAD_X = 28;
const COL_GAP = 72;
const NODE_W = 280;
const TRIGGER_W = 300;

function statusLabel(status) {
  if (status === "running") return "Running";
  if (status === "done") return "Done";
  if (status === "skipped") return "Skipped";
  return "Waiting";
}

function NodeIcon({ hue }) {
  return (
    <span
      className="flow-node-ico"
      style={{
        background: mix(hue, 12),
        color: hue,
        boxShadow: `0 0 0 1px ${mix(hue, 20)}`,
      }}
    >
      <svg
        width="16"
        height="16"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden
      >
        <circle cx="12" cy="12" r="3.2" />
        <path d="M12 3v2.2M12 18.8V21M3 12h2.2M18.8 12H21M5.6 5.6l1.6 1.6M16.8 16.8l1.6 1.6M5.6 18.4l1.6-1.6M16.8 7.2l1.6-1.6" />
      </svg>
    </span>
  );
}

function TriggerInput({ value, onChange, onSubmit, disabled }) {
  return (
    <form
      className="flow-trigger-form"
      onSubmit={(e) => {
        e.preventDefault();
        const text = value.trim();
        if (!text || disabled) return;
        onSubmit?.(text);
      }}
    >
      <textarea
        value={value}
        disabled={disabled}
        placeholder="Ask about services, health, logs…"
        rows={3}
        onChange={(e) => onChange?.(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            const text = value.trim();
            if (text && !disabled) onSubmit?.(text);
          }
        }}
      />
      <div className="flow-trigger-foot">
        <span className="mono">gemini · flash-lite</span>
        <button
          type="submit"
          className="btn btn-primary btn-sm"
          disabled={disabled || !value.trim()}
        >
          Run
        </button>
      </div>
    </form>
  );
}

export default function AgentFlowchart({
  nodes = [],
  activeId = null,
  draft = "",
  onDraftChange,
  onSubmit,
  disabled = false,
  renderProcess,
}) {
  const canvasRef = useRef(null);
  const nodeRefs = useRef(new Map());
  const [width, setWidth] = useState(0);
  const [heights, setHeights] = useState({});
  const [selected, setSelected] = useState(null);

  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const measure = () => {
      setWidth(canvas.clientWidth);
      setHeights((prev) => {
        const next = { ...prev };
        let changed = false;
        nodeRefs.current.forEach((el, id) => {
          const h = el.offsetHeight;
          if (h && Math.abs(h - (next[id] || 0)) > 0.5) {
            next[id] = h;
            changed = true;
          }
        });
        return changed ? next : prev;
      });
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(canvas);
    nodeRefs.current.forEach((el) => ro.observe(el));
    return () => ro.disconnect();
  }, [nodes, draft, activeId]);

  const layout = useMemo(() => {
    const cols = nodes.length;
    const contentW =
      cols * NODE_W + Math.max(0, cols - 1) * COL_GAP + PAD_X * 2;
    const cw = Math.max(width || 720, contentW);
    const maxH = Math.max(160, ...nodes.map((n) => heights[n.id] || 140));
    const canvasH = maxH + 48;
    const places = nodes.map((n, i) => {
      const w = n.id === "trigger" ? TRIGGER_W : NODE_W;
      const left = PAD_X + i * (NODE_W + COL_GAP) + NODE_W / 2;
      return { id: n.id, w, cx: left, top: 24 };
    });
    return { cw, canvasH, places, contentW };
  }, [nodes, width, heights]);

  const edges = useMemo(
    () =>
      nodes.slice(0, -1).map((n, i) => ({
        from: n.id,
        to: nodes[i + 1].id,
      })),
    [nodes],
  );

  function anchors(id) {
    const p = layout.places.find((x) => x.id === id);
    const h = heights[id] || 140;
    if (!p) return { left: { x: 0, y: 0 }, right: { x: 0, y: 0 } };
    return {
      left: { x: p.cx - p.w / 2, y: p.top + Math.min(56, h * 0.28) },
      right: { x: p.cx + p.w / 2, y: p.top + Math.min(56, h * 0.28) },
    };
  }

  function bezier(edge) {
    const from = anchors(edge.from).right;
    const to = anchors(edge.to).left;
    const k = Math.min(Math.max(Math.abs(to.x - from.x) * 0.45, 28), 64);
    return `M ${from.x} ${from.y} C ${from.x + k} ${from.y}, ${to.x - k} ${to.y}, ${to.x} ${to.y}`;
  }

  return (
    <div className="flow-shell">
      <div
        ref={canvasRef}
        className="flow-canvas"
        style={{
          height: layout.canvasH,
          minWidth: "100%",
        }}
      >
        <div
          className="flow-canvas-inner"
          style={{ width: layout.contentW, height: layout.canvasH }}
        >
          <svg
            width={layout.contentW}
            height={layout.canvasH}
            className="flow-edges"
            aria-hidden
          >
            {edges.map((edge) => {
              const lit =
                selected === edge.from ||
                selected === edge.to ||
                activeId === edge.from ||
                activeId === edge.to;
              return (
                <path
                  key={`${edge.from}-${edge.to}`}
                  d={bezier(edge)}
                  fill="none"
                  stroke={lit ? "var(--accent)" : "var(--line-strong)"}
                  strokeWidth={lit ? 1.75 : 1.25}
                  className={
                    activeId === edge.to || activeId === edge.from
                      ? "flow-edge-live"
                      : undefined
                  }
                />
              );
            })}
          </svg>

          {nodes.map((node) => {
            const place = layout.places.find((p) => p.id === node.id);
            if (!place) return null;
            const active = selected === node.id || activeId === node.id;
            const running = node.status === "running";
            const process = renderProcess?.(node);
            return (
              <div
                key={node.id}
                ref={(el) => {
                  if (el) nodeRefs.current.set(node.id, el);
                  else nodeRefs.current.delete(node.id);
                }}
                className={`flow-col${running ? " running" : ""}${node.status === "done" ? " done" : ""}`}
                style={{
                  left: place.cx,
                  top: place.top,
                  width: place.w,
                }}
              >
                <span
                  className="flow-kind"
                  style={{
                    background: mix(node.hue, 14, "var(--page, var(--bg))"),
                    color: mix(node.hue, 78, "var(--ink)"),
                  }}
                >
                  {node.kind}
                </span>

                <div
                  className={`flow-card${active ? " active" : ""}`}
                  style={
                    running
                      ? {
                          boxShadow: `0 0 0 1.5px ${node.hue}, var(--shadow-card)`,
                        }
                      : undefined
                  }
                  onClick={() =>
                    setSelected((cur) => (cur === node.id ? null : node.id))
                  }
                  role="group"
                  aria-label={`${node.title} · ${statusLabel(node.status)}`}
                >
                  {node.id === "trigger" ? (
                    <div className="flow-card-body trigger">
                      <div className="flow-card-meta">
                        <NodeIcon hue={node.hue} />
                        <div>
                          <strong>{node.title}</strong>
                          <p>{promptCaption(node, draft)}</p>
                        </div>
                      </div>
                      <TriggerInput
                        value={draft}
                        onChange={onDraftChange}
                        onSubmit={onSubmit}
                        disabled={disabled}
                      />
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="flow-card-body"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelected((cur) =>
                          cur === node.id ? null : node.id,
                        );
                      }}
                    >
                      <NodeIcon hue={node.hue} />
                      <span className="flow-card-text">
                        <strong>{node.title}</strong>
                        <span>{node.caption}</span>
                      </span>
                      <span className={`flow-status ${node.status}`}>
                        {statusLabel(node.status)}
                      </span>
                    </button>
                  )}
                </div>

                {process ? (
                  <div
                    className="flow-process-slot"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {process}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function promptCaption(node, draft) {
  if (draft?.trim())
    return draft.trim().slice(0, 72) + (draft.trim().length > 72 ? "…" : "");
  return node.caption;
}

export { NodeProcess };
