import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

const mix = (hue, pct, base = "var(--surface)") =>
  `color-mix(in srgb, ${hue} ${pct}%, ${base})`;

function statusLabel(status) {
  if (status === "running") return "Running";
  if (status === "done") return "Done";
  if (status === "skipped") return "Rejected";
  return "Waiting";
}

function statusTone(status) {
  if (status === "done") return "ok";
  if (status === "skipped") return "bad";
  if (status === "running") return "live";
  return "wait";
}

function StatusDot({ status }) {
  const tone = statusTone(status);
  return (
    <span
      className={`flow-status-dot ${tone}`}
      title={statusLabel(status)}
      aria-label={statusLabel(status)}
    />
  );
}

const ICON_PATHS = {
  ask: (
    <>
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
      <path d="M8 9h8M8 13h5" />
    </>
  ),
  play: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M10 8.5v7l6-3.5z" fill="currentColor" stroke="none" />
    </>
  ),
  think: (
    <>
      <path d="M12 3a6 6 0 0 1 4 10.5V16a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2v-2.5A6 6 0 0 1 12 3z" />
      <path d="M10 21h4M9 18h6" />
    </>
  ),
  tools: (
    <path d="M14.7 6.3a4 4 0 0 0-5.6 5.6L3 18l3 3 6.1-6.1a4 4 0 0 0 5.6-5.6l-2.5 2.5-2.5-2.5z" />
  ),
  evidence: (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6M8 13h8M8 17h6" />
    </>
  ),
  answer: (
    <>
      <path d="M22 2L11 13" />
      <path d="M22 2l-7 20-4-9-9-4 20-7z" />
    </>
  ),
  shield: (
    <>
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
      <path d="M9 12l2 2 4-4" />
    </>
  ),
  route: (
    <>
      <circle cx="6" cy="6" r="2.5" />
      <circle cx="18" cy="6" r="2.5" />
      <circle cx="12" cy="18" r="2.5" />
      <path d="M8.2 7.2L10.5 15.2M15.8 7.2L13.5 15.2" />
    </>
  ),
  layers: (
    <>
      <path d="M12 2l9 4.5-9 4.5L3 6.5 12 2z" />
      <path d="M3 12l9 4.5 9-4.5" />
      <path d="M3 17.5L12 22l9-4.5" />
    </>
  ),
  heart: (
    <path d="M20.8 5.6a5 5 0 0 0-7.1 0L12 7.3l-1.7-1.7a5 5 0 0 0-7.1 7.1l1.7 1.7L12 21l7.1-7.1 1.7-1.7a5 5 0 0 0 0-7.1z" />
  ),
  file: (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6M8 13h8M8 17h5" />
    </>
  ),
  gear: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M19.8 4.2l-2.1 2.1M6.3 17.7l-2.1 2.1" />
    </>
  ),
  database: (
    <>
      <ellipse cx="12" cy="5" rx="7" ry="3" />
      <path d="M5 5v6c0 1.7 3.1 3 7 3s7-1.3 7-3V5" />
      <path d="M5 11v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
    </>
  ),
  phone: (
    <path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.3 1.8.6 2.6a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.5-1.1a2 2 0 0 1 2.1-.4c.8.3 1.7.5 2.6.6a2 2 0 0 1 1.7 2z" />
  ),
};

function NodeIcon({ hue, icon = "ask", trustmesh = false }) {
  const paths = ICON_PATHS[icon] || ICON_PATHS.ask;
  return (
    <span
      className={`flow-node-ico${trustmesh ? " tm" : ""}`}
      style={{
        background: trustmesh ? mix(hue, 16, "#fff7ed") : mix(hue, 14),
        color: hue,
        boxShadow: `0 0 0 1.5px ${mix(hue, trustmesh ? 35 : 22)}`,
      }}
    >
      <svg
        width="16"
        height="16"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden
      >
        {paths}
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
        rows={2}
        onChange={(e) => onChange?.(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            const text = value.trim();
            if (text && !disabled) onSubmit?.(text);
          }
        }}
      />
    </form>
  );
}

function TriggerRun({ value, onSubmit, disabled }) {
  return (
    <button
      type="button"
      className="btn btn-primary btn-sm flow-trigger-run"
      disabled={disabled || !value.trim()}
      onClick={() => {
        const text = value.trim();
        if (!text || disabled) return;
        onSubmit?.(text);
      }}
    >
      Run
    </button>
  );
}

function Chevron({ open }) {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      aria-hidden
      style={{
        transform: open ? "rotate(180deg)" : "none",
        transition: "transform 160ms ease",
      }}
    >
      <path d="M6 9l6 6 6-6" />
    </svg>
  );
}

const COLLAPSED_MAX = 2;

function cardLines(node, liveLines, expanded) {
  const status = node.status || "idle";
  if (status === "idle" || status === "waiting") return [];
  if (!liveLines.length) {
    return status === "running" ? ["Working…"] : [];
  }
  if (status === "running") return liveLines;
  if (status === "done" || status === "skipped") {
    return expanded ? liveLines : liveLines.slice(0, COLLAPSED_MAX);
  }
  return [];
}

function sessionHasStarted(nodes) {
  return nodes.some(
    (n) =>
      n.status === "running" || n.status === "done" || n.status === "skipped",
  );
}

function visibleNodesForSession(nodes) {
  if (!sessionHasStarted(nodes)) return nodes;
  return nodes.filter((n) => {
    if (n.id === "trigger") return true;
    if (n.role === "tool") {
      return n.status === "running" || n.status === "done";
    }
    return (
      n.status === "running" || n.status === "done" || n.status === "skipped"
    );
  });
}

function linkPath(a, b, { kind = "spine" } = {}) {
  if (!a || !b) return "";
  const tip = 2;
  if (kind === "h") {
    const y = (a.cy + b.cy) / 2;
    const from = { x: a.left + a.w + 1, y };
    const to = { x: b.left - tip, y };
    if (to.x <= from.x + 4) return "";
    return `M ${from.x} ${from.y} L ${to.x} ${to.y}`;
  }
  if (kind === "fan-down") {
    const from = { x: a.cx, y: a.top + a.h + 1 };
    const to = { x: b.cx, y: b.top - tip };
    if (to.y <= from.y + 4) return "";
    const midY = from.y + Math.max(12, (to.y - from.y) * 0.4);
    return `M ${from.x} ${from.y} L ${from.x} ${midY} L ${to.x} ${midY} L ${to.x} ${to.y}`;
  }
  if (kind === "merge-down") {
    const from = { x: a.cx, y: a.top + a.h + 1 };
    const to = { x: b.cx, y: b.top - tip };
    if (to.y <= from.y + 4) return "";
    const midY = from.y + Math.max(12, (to.y - from.y) * 0.55);
    return `M ${from.x} ${from.y} L ${from.x} ${midY} L ${to.x} ${midY} L ${to.x} ${to.y}`;
  }
  if (kind === "merge-side") {
    const from = { x: a.cx, y: a.top + a.h + 1 };
    const to = { x: b.left - tip, y: b.cy };
    const midY =
      from.y + Math.max(14, (Math.min(to.y, from.y + 48) - from.y) * 0.7);
    const elbowX = Math.min(from.x, to.x - 18);
    return `M ${from.x} ${from.y} L ${from.x} ${midY} L ${elbowX} ${midY} L ${elbowX} ${to.y} L ${to.x} ${to.y}`;
  }
  const from = { x: a.cx, y: a.top + a.h + 1 };
  const to = { x: b.cx, y: b.top - tip };
  if (to.y <= from.y + 4) return "";
  return `M ${from.x} ${from.y} L ${to.x} ${to.y}`;
}

export default function AgentFlowchart({
  nodes = [],
  activeId = null,
  draft = "",
  onDraftChange,
  onSubmit,
  disabled = false,
  inserting = false,
  stepLinesById = {},
}) {
  const shellRef = useRef(null);
  const frameRef = useRef(null);
  const canvasRef = useRef(null);
  const nodeRefs = useRef(new Map());
  const [places, setPlaces] = useState({});
  const [canvasSize, setCanvasSize] = useState({ w: 640, h: 240 });
  const [scale, setScale] = useState(1);
  const [manualOpen, setManualOpen] = useState(() => new Set());

  const started = sessionHasStarted(nodes);
  const visible = useMemo(() => visibleNodesForSession(nodes), [nodes]);

  const spineTop = useMemo(
    () =>
      visible.filter(
        (n) =>
          n.zone === "spine-top" ||
          (!n.zone &&
            n.role !== "tool" &&
            n.id !== "reason_ground" &&
            n.id !== "answer" &&
            n.id !== "tm_after_tool"),
      ),
    [visible],
  );

  const toolLeaves = useMemo(
    () => visible.filter((n) => n.role === "tool"),
    [visible],
  );

  const spineBottom = useMemo(
    () =>
      visible.filter(
        (n) =>
          n.zone === "spine-bottom" ||
          n.id === "reason_ground" ||
          n.id === "answer" ||
          n.id === "tm_after_tool",
      ),
    [visible],
  );

  useEffect(() => {
    setManualOpen((prev) => {
      const next = new Set(prev);
      let changed = false;
      nodes.forEach((n) => {
        if ((n.status === "running" || n.status === "idle") && next.has(n.id)) {
          next.delete(n.id);
          changed = true;
        }
      });
      return changed ? next : prev;
    });
  }, [nodes]);

  useLayoutEffect(() => {
    const shell = shellRef.current;
    const frame = frameRef.current;
    const canvas = canvasRef.current;
    if (!shell || !frame || !canvas) return undefined;

    const measure = () => {
      canvas.style.transform = "none";

      const layout = canvas.querySelector(".flow-layout");
      const padX = 12;
      const padY = 28;
      const naturalW = Math.max((layout?.scrollWidth || 0) + padX, 320);
      const naturalH = Math.max((layout?.scrollHeight || 0) + padY, 200);
      const pad = 8;
      const availW = Math.max(shell.clientWidth - pad, 160);
      const availH = Math.max(shell.clientHeight - pad, 160);
      const nextScale = Math.min(availW / naturalW, availH / naturalH);
      const clamped = Math.max(0.65, Math.min(nextScale, 2.75));

      const canvasRect = canvas.getBoundingClientRect();
      const next = {};
      nodeRefs.current.forEach((el, id) => {
        const target = el.querySelector(".flow-card") || el;
        const r = target.getBoundingClientRect();
        next[id] = {
          left: r.left - canvasRect.left,
          top: r.top - canvasRect.top,
          w: r.width,
          h: r.height,
          cx: r.left - canvasRect.left + r.width / 2,
          cy: r.top - canvasRect.top + r.height / 2,
        };
      });

      canvas.style.transform = `scale(${clamped})`;
      setScale(clamped);
      setCanvasSize({ w: naturalW, h: naturalH });
      setPlaces(next);
    };

    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(shell);
    ro.observe(canvas);
    nodeRefs.current.forEach((el) => ro.observe(el));
    return () => ro.disconnect();
  }, [visible, draft, activeId, manualOpen, stepLinesById]);

  const edges = useMemo(() => {
    const list = [];
    for (let i = 0; i < spineTop.length - 1; i += 1) {
      list.push({
        from: spineTop[i].id,
        to: spineTop[i + 1].id,
        kind: "h",
        tm:
          spineTop[i].role === "trustmesh" ||
          spineTop[i + 1].role === "trustmesh",
      });
    }
    const fanFrom =
      visible.find((n) => n.id === "tm_before_tool") ||
      visible.find((n) => n.id === "mcp") ||
      spineTop.at(-1);
    const mergeTo =
      spineBottom.find((n) => n.id === "tm_after_tool") ||
      spineBottom.find((n) => n.id === "reason_ground") ||
      spineBottom[0];
    const mergeKind =
      mergeTo?.role === "trustmesh" ? "merge-side" : "merge-down";
    if (fanFrom && toolLeaves.length) {
      toolLeaves.forEach((t) => {
        list.push({ from: fanFrom.id, to: t.id, kind: "fan-down" });
      });
    } else if (fanFrom && mergeTo) {
      list.push({ from: fanFrom.id, to: mergeTo.id, kind: "v" });
    }
    if (mergeTo && toolLeaves.length) {
      toolLeaves.forEach((t) => {
        list.push({
          from: t.id,
          to: mergeTo.id,
          kind: mergeKind,
          tm: mergeTo.role === "trustmesh",
        });
      });
    }
    for (let i = 0; i < spineBottom.length - 1; i += 1) {
      list.push({
        from: spineBottom[i].id,
        to: spineBottom[i + 1].id,
        kind: "h",
        tm:
          spineBottom[i].role === "trustmesh" ||
          spineBottom[i + 1].role === "trustmesh",
      });
    }
    return list;
  }, [spineTop, spineBottom, toolLeaves, visible]);

  function toggleHistory(id) {
    setManualOpen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function renderNode(node) {
    const running = node.status === "running";
    const done = node.status === "done" || node.status === "skipped";
    const isTm = node.role === "trustmesh";
    const isTool = node.role === "tool";
    const isMcp = node.role === "mcp";
    const liveLines = stepLinesById[node.id] || [];
    const historyOpen = manualOpen.has(node.id);
    const expanded = running || (done && historyOpen);
    const showChevron = done && !running && liveLines.length > COLLAPSED_MAX;
    const lines = cardLines(node, liveLines, expanded);
    const showSteps =
      node.id !== "trigger" && (running || done) && lines.length > 0;
    const justAppeared = started && (running || done);

    return (
      <div
        key={node.id}
        ref={(el) => {
          if (el) nodeRefs.current.set(node.id, el);
          else nodeRefs.current.delete(node.id);
        }}
        className={`flow-col flow-col-hug${running ? " running" : ""}${
          done ? " done" : ""
        }${isTm ? " tm-node" : ""}${isTool ? " tool-leaf" : ""}${
          isMcp ? " mcp-hub" : ""
        }${node.id === "trigger" ? " trigger-col" : ""}${
          isTm && inserting ? " tm-inserting" : ""
        }${expanded ? " expanded" : ""}${justAppeared ? " flow-appear" : ""}`}
        style={{ ["--node-hue"]: node.hue }}
      >
        <span
          className={`flow-kind${isTm ? " tm-kind" : ""}${
            isTool ? " tool-kind" : ""
          }`}
          style={
            isTm
              ? undefined
              : {
                  background: mix(node.hue, 14, "var(--page, var(--bg))"),
                  color: mix(node.hue, 82, "#0b1a17"),
                }
          }
        >
          {isTool ? "Tool" : node.kind}
        </span>

        <div
          className={`flow-card${running ? " active" : ""}${
            isTm ? " tm-card" : ""
          }${isTool ? " tool-card" : ""}${isMcp ? " mcp-card" : ""}`}
          style={{
            borderColor: running
              ? node.hue
              : isTm
                ? mix(node.hue, 40)
                : mix(node.hue, 28),
            boxShadow: running
              ? `0 0 0 2px ${node.hue}, 0 8px 24px color-mix(in srgb, ${node.hue} 18%, transparent)`
              : undefined,
          }}
          role="group"
          aria-label={`${node.title} · ${statusLabel(node.status)}`}
        >
          {node.id === "trigger" ? (
            <div className="flow-card-body trigger">
              <div className="flow-card-top">
                <NodeIcon hue={node.hue} icon={node.icon} />
                <div className="flow-card-copy">
                  <strong className="flow-card-title">{node.title}</strong>
                  <span className="flow-card-cap">{node.caption}</span>
                </div>
                <TriggerRun
                  value={draft}
                  onSubmit={onSubmit}
                  disabled={disabled}
                />
              </div>
              <TriggerInput
                value={draft}
                onChange={onDraftChange}
                onSubmit={onSubmit}
                disabled={disabled}
              />
            </div>
          ) : isTool ? (
            <div className="flow-card-body tool-body">
              <div className="tool-card-main">
                <div className="tool-card-head">
                  <NodeIcon hue={node.hue} icon={node.icon} />
                  <strong className="flow-card-title">{node.title}</strong>
                  <StatusDot status={node.status} />
                </div>
                <span className="flow-card-cap">{node.caption}</span>
              </div>
            </div>
          ) : (
            <div className={`flow-card-body${isTm ? " tm-body" : ""}`}>
              <div className="flow-card-top">
                <NodeIcon hue={node.hue} icon={node.icon} trustmesh={isTm} />
                <div className="flow-card-copy">
                  <strong className="flow-card-title">{node.title}</strong>
                  <span className="flow-card-cap">{node.caption}</span>
                </div>
                <StatusDot status={node.status} />
              </div>

              {showSteps ? (
                <ol
                  className={`flow-inline-steps${
                    running || historyOpen ? " live-mode" : " collapsed"
                  }`}
                >
                  {lines.map((line, i) => (
                    <li
                      key={`${node.id}-s-${i}`}
                      className={
                        running && i === lines.length - 1 ? "live" : undefined
                      }
                    >
                      {line}
                    </li>
                  ))}
                </ol>
              ) : null}

              {showChevron ? (
                <button
                  type="button"
                  className="flow-history-btn"
                  aria-expanded={historyOpen}
                  onClick={() => toggleHistory(node.id)}
                >
                  <span>
                    {historyOpen
                      ? "Collapse"
                      : `Full history (${liveLines.length})`}
                  </span>
                  <Chevron open={historyOpen} />
                </button>
              ) : null}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div ref={shellRef} className="flow-shell flow-shell-zoom">
      <div
        ref={frameRef}
        className="flow-zoom-frame"
        style={{
          width: canvasSize.w * scale,
          height: canvasSize.h * scale,
        }}
      >
        <div
          ref={canvasRef}
          className="flow-canvas flow-canvas-fit flow-canvas-flex"
          style={{
            transform: `scale(${scale})`,
            transformOrigin: "top left",
          }}
        >
          <svg
            width={canvasSize.w}
            height={canvasSize.h}
            viewBox={`0 0 ${canvasSize.w} ${canvasSize.h}`}
            preserveAspectRatio="xMidYMin meet"
            className="flow-edges"
            aria-hidden
          >
            <defs>
              <marker
                id="flow-arrow"
                viewBox="0 0 12 12"
                refX="10"
                refY="6"
                markerWidth="9"
                markerHeight="9"
                orient="auto-start-reverse"
                markerUnits="userSpaceOnUse"
              >
                <path d="M 1 1 L 11 6 L 1 11 z" fill="#334155" />
              </marker>
              <marker
                id="flow-arrow-live"
                viewBox="0 0 12 12"
                refX="10"
                refY="6"
                markerWidth="9"
                markerHeight="9"
                orient="auto-start-reverse"
                markerUnits="userSpaceOnUse"
              >
                <path d="M 1 1 L 11 6 L 1 11 z" fill="#024d87" />
              </marker>
              <marker
                id="flow-arrow-tm"
                viewBox="0 0 12 12"
                refX="10"
                refY="6"
                markerWidth="9"
                markerHeight="9"
                orient="auto-start-reverse"
                markerUnits="userSpaceOnUse"
              >
                <path d="M 1 1 L 11 6 L 1 11 z" fill="#c2410c" />
              </marker>
            </defs>
            {edges.map((edge) => {
              const a = places[edge.from];
              const b = places[edge.to];
              const d = linkPath(a, b, { kind: edge.kind });
              if (!d) return null;
              const lit = activeId === edge.from || activeId === edge.to;
              const tm = Boolean(edge.tm);
              const stroke = lit
                ? tm
                  ? "#c2410c"
                  : "#024d87"
                : tm
                  ? "#ea580c"
                  : "#334155";
              const marker = lit
                ? tm
                  ? "url(#flow-arrow-tm)"
                  : "url(#flow-arrow-live)"
                : tm
                  ? "url(#flow-arrow-tm)"
                  : "url(#flow-arrow)";
              return (
                <g
                  key={`${edge.from}-${edge.to}-${edge.kind}`}
                  className={lit && !tm ? "flow-edge-live" : undefined}
                >
                  <path
                    d={d}
                    fill="none"
                    stroke="#ffffff"
                    strokeWidth={lit ? 6 : 5}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    opacity={0.92}
                  />
                  <path
                    d={d}
                    fill="none"
                    stroke={stroke}
                    strokeWidth={lit ? 2.6 : 2.15}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeDasharray={tm ? "6 5" : undefined}
                    markerEnd={marker}
                  />
                </g>
              );
            })}
          </svg>

          <div className="flow-layout ref-flow">
            <div className="flow-row flow-spine-top flow-spine-spread">
              {spineTop.map(renderNode)}
            </div>

            {toolLeaves.length ? (
              <div
                className="flow-row flow-tool-fan"
                style={{ ["--row-cols"]: String(toolLeaves.length) }}
                aria-label="Tools"
              >
                {toolLeaves.map(renderNode)}
              </div>
            ) : null}

            {spineBottom.length ? (
              <div className="flow-row flow-spine-bottom flow-spine-spread">
                {spineBottom.map(renderNode)}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
