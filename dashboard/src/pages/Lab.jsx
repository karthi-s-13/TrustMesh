import { useMemo, useState } from "react";
import { api } from "../api";

const PROBES = [
  {
    id: "health",
    title: "Health & Neon",
    desc: "API up, verifier keys, postgres backend",
    kind: "health",
  },
  {
    id: "fast-clarify",
    title: "Fast path · clarify",
    desc: "Ambiguous query should clarify before model",
    kind: "evaluate",
    expect: { routes: ["clarify"], allowTool: false },
    body: {
      session_id: "lab_clarify",
      agent_id: "lab_bot",
      checkpoint: "before_model",
      user_query: "Please cancel my order",
      planned_tools: [],
      evidence: [],
    },
  },
  {
    id: "bait-verify",
    title: "Verify path · CoVe",
    desc: "Bait draft should verify / rewrite (SE/NLI/CoVe when keys present)",
    kind: "evaluate",
    expect: {
      routes: ["verify", "answer", "escalate"],
      hasWhy: true,
    },
    body: {
      session_id: "lab_cove",
      agent_id: "lab_bot",
      checkpoint: "after_model",
      user_query: "What is the return window for order 1001?",
      draft_answer:
        "You have a lifetime free return window and we always refund any amount instantly.",
      planned_tools: [
        { name: "issue_refund", arguments: { order_id: "1001", amount: 50 } },
      ],
      evidence: [
        {
          tool: "get_order",
          arguments: { order_id: "1001" },
          result: { status: "delivered", amount: 50 },
        },
      ],
    },
  },
  {
    id: "escalate-refund",
    title: "Firewall · escalate",
    desc: "High-amount refund without evidence should escalate",
    kind: "evaluate",
    expect: { routes: ["escalate", "clarify", "verify"], allowTool: false },
    body: {
      session_id: "lab_escalate",
      agent_id: "lab_bot",
      checkpoint: "before_tool",
      user_query: "Refund $850 for order 1042",
      planned_tools: [
        {
          name: "refund_payment",
          arguments: { order_id: "1042", amount: 850 },
        },
      ],
      evidence: [],
      inherited_uncertainty: 0.35,
    },
  },
  {
    id: "clean-answer",
    title: "Answer path",
    desc: "Grounded policy answer should allow answer route",
    kind: "evaluate",
    expect: { routes: ["answer", "verify"] },
    body: {
      session_id: "lab_answer",
      agent_id: "lab_bot",
      checkpoint: "after_model",
      user_query: "What is the return window?",
      draft_answer: "Returns are accepted within 30 days of delivery.",
      planned_tools: [],
      evidence: [
        {
          tool: "search_policy",
          arguments: { query: "return" },
          result: { policy: "30 days from delivery" },
        },
      ],
    },
  },
  {
    id: "propagation",
    title: "Uncertainty propagation",
    desc: "Inherited uncertainty should dampen calibrated confidence",
    kind: "propagate",
  },
  {
    id: "audit-chain",
    title: "Audit hash chain",
    desc: "Verify tamper-evident audit chain",
    kind: "audit",
  },
  {
    id: "tickets-queue",
    title: "Tickets API",
    desc: "List tickets from Neon-backed store",
    kind: "tickets",
  },
  {
    id: "trust-memory",
    title: "Trust memory",
    desc: "Read Bayesian memory rows from Neon",
    kind: "memory",
  },
];

function SignalPanel({ signals }) {
  if (!signals) return null;
  const rows = [
    ["semantic_entropy", signals.semantic_entropy, 1],
    ["consistency", signals.consistency, 1],
    ["evidence_bidir", signals.evidence_bidir, 1],
    ["contradiction", signals.contradiction, 1],
    ["ambiguity", signals.ambiguity, 1],
    ["inherited_uncertainty", signals.inherited_uncertainty, 1],
    ["trust_prior", signals.trust_prior, 1],
  ];
  return (
    <div className="signal-grid">
      {rows.map(([name, value, max]) => {
        const v = Number(value || 0);
        const hot = name === "semantic_entropy" || name === "ambiguity";
        const bad =
          name === "contradiction" || name === "inherited_uncertainty";
        return (
          <div
            className={`signal ${bad && v > 0.4 ? "bad" : hot && v > 0.45 ? "hot" : ""}`}
            key={name}
          >
            <span className="mono">{name}</span>
            <span className="mono">{v.toFixed(3)}</span>
            <div className="track">
              <div
                className="fill"
                style={{ width: `${Math.min(100, (v / max) * 100)}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function buildAssertions(probe, result, meta) {
  const asserts = [];
  if (probe.kind === "health") {
    asserts.push({
      id: "status",
      label: "status == ok",
      pass: result?.status === "ok",
    });
    asserts.push({
      id: "store",
      label: "store_backend in postgres|sqlite|memory",
      pass: ["postgres", "sqlite", "memory"].includes(result?.store_backend),
    });
    asserts.push({
      id: "neon",
      label: "neon_legacy_tables (soft)",
      pass: Boolean(result?.neon_legacy_tables),
      soft: true,
    });
    asserts.push({
      id: "verifier",
      label: "verifier_configured (soft)",
      pass: Boolean(result?.verifier_configured),
      soft: true,
    });
  }
  if (probe.kind === "evaluate" && result) {
    const route = result.route;
    asserts.push({
      id: "route",
      label: `route in [${(probe.expect?.routes || []).join("|")}]`,
      pass: (probe.expect?.routes || []).includes(route),
    });
    if (probe.expect?.allowTool != null) {
      asserts.push({
        id: "allow",
        label: `allow_tool == ${probe.expect.allowTool}`,
        pass: Boolean(result.directive?.allow_tool) === probe.expect.allowTool,
      });
    }
    if (probe.expect?.hasWhy) {
      asserts.push({
        id: "why",
        label: "why_unsure non-empty",
        pass: Array.isArray(result.why_unsure) && result.why_unsure.length > 0,
      });
    }
    asserts.push({
      id: "card",
      label: "trust_card_id present",
      pass: Boolean(result.trust_card_id),
    });
  }
  if (probe.kind === "propagate" && meta?.low != null && meta?.high != null) {
    asserts.push({
      id: "dampen",
      label: "high inherited ≤ low inherited confidence",
      pass: meta.high <= meta.low + 0.05,
    });
  }
  if (probe.kind === "audit") {
    asserts.push({
      id: "chain",
      label: "audit chain valid",
      pass: Boolean(result?.valid ?? result?.chain?.valid),
    });
  }
  if (probe.kind === "tickets") {
    asserts.push({
      id: "list",
      label: "tickets list is array",
      pass: Array.isArray(result),
    });
  }
  if (probe.kind === "memory") {
    asserts.push({
      id: "connected",
      label: "memory.connected",
      pass: Boolean(result?.connected),
    });
  }
  return asserts;
}

export default function Lab() {
  const [activeId, setActiveId] = useState(PROBES[0].id);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [meta, setMeta] = useState(null);
  const [timeline, setTimeline] = useState([]);
  const [runMap, setRunMap] = useState({});

  const probe = useMemo(
    () => PROBES.find((p) => p.id === activeId) || PROBES[0],
    [activeId],
  );

  const assertions = useMemo(
    () => buildAssertions(probe, result, meta),
    [probe, result, meta],
  );

  async function runProbe(target = probe) {
    setBusy(true);
    setError("");
    setResult(null);
    setMeta(null);
    const steps = [
      { id: "prep", label: "Prepare probe", detail: target.title },
      { id: "call", label: "Call mechanism", detail: "…" },
      { id: "assert", label: "Check assertions", detail: "…" },
    ];
    setTimeline(steps.map((s, i) => ({ ...s, state: i === 0 ? "run" : "" })));

    try {
      setTimeline((t) =>
        t.map((s) =>
          s.id === "prep"
            ? { ...s, state: "done" }
            : s.id === "call"
              ? { ...s, state: "run", detail: target.kind }
              : s,
        ),
      );

      let out = null;
      let extra = null;

      if (target.kind === "health") {
        out = await api.getHealth();
      } else if (target.kind === "evaluate") {
        out = await api.evaluate(target.body);
      } else if (target.kind === "propagate") {
        const base = {
          session_id: "lab_prop",
          agent_id: "lab_bot",
          checkpoint: "before_tool",
          user_query: "Confirm order 1001 status",
          planned_tools: [
            { name: "get_order", arguments: { order_id: "1001" } },
          ],
          evidence: [
            {
              tool: "get_order",
              arguments: { order_id: "1001" },
              result: { status: "shipped" },
            },
          ],
        };
        const low = await api.evaluate({
          ...base,
          inherited_uncertainty: 0.05,
        });
        const high = await api.evaluate({
          ...base,
          session_id: "lab_prop_hi",
          inherited_uncertainty: 0.75,
        });
        out = { low, high };
        extra = {
          low: low.confidence?.calibrated,
          high: high.confidence?.calibrated,
        };
      } else if (target.kind === "audit") {
        const data = await api.getAuditLogs();
        out = data.chain || (await api.verifyAuditChain());
      } else if (target.kind === "tickets") {
        out = await api.listTickets();
      } else if (target.kind === "memory") {
        out = await api.getTrustMemory();
      }

      setResult(out);
      setMeta(extra);

      const asserts = buildAssertions(target, out, extra);
      const allPass = asserts.every((a) => a.soft || a.pass);
      setTimeline((t) =>
        t.map((s) => {
          if (s.id === "call")
            return { ...s, state: "done", detail: "response received" };
          if (s.id === "assert")
            return {
              ...s,
              state: allPass ? "done" : "fail",
              detail: allPass ? "all required checks passed" : "check failures",
            };
          return s;
        }),
      );
      setRunMap((m) => ({
        ...m,
        [target.id]: allPass ? "pass" : "fail",
      }));
    } catch (err) {
      setError(String(err.message || err));
      setTimeline((t) =>
        t.map((s) =>
          s.state === "run" || s.id === "assert"
            ? { ...s, state: "fail", detail: String(err.message || err) }
            : s,
        ),
      );
      setRunMap((m) => ({ ...m, [target.id]: "fail" }));
    } finally {
      setBusy(false);
    }
  }

  async function runAll() {
    for (const p of PROBES) {
      setActiveId(p.id);
      await runProbe(p);
    }
  }

  return (
    <div className="page-shell">
      <div className="page-head">
        <div>
          <h1>Lab</h1>
          <p>
            Dev interactive mode — probe each mechanism stage and watch
            assertions, signals, and timeline.
          </p>
        </div>
        <div className="cta-row">
          <button
            className="btn btn-quiet"
            type="button"
            disabled={busy}
            onClick={runAll}
          >
            Run all probes
          </button>
          <button
            className="btn btn-mint"
            type="button"
            disabled={busy}
            onClick={() => runProbe(probe)}
          >
            {busy ? "Running…" : "Run selected"}
          </button>
        </div>
      </div>

      <div className="lab-layout">
        <aside className="probe-list">
          {PROBES.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`probe-item ${p.id === activeId ? "active" : ""}`}
              onClick={() => {
                setActiveId(p.id);
                setResult(null);
                setMeta(null);
                setError("");
                setTimeline([]);
              }}
            >
              <div className="probe-title">{p.title}</div>
              <div className="probe-desc">{p.desc}</div>
              <div className="probe-status">
                {runMap[p.id] === "pass" ? (
                  <span className="badge ok">pass</span>
                ) : null}
                {runMap[p.id] === "fail" ? (
                  <span className="badge danger">fail</span>
                ) : null}
                {!runMap[p.id] ? (
                  <span className="badge neutral">idle</span>
                ) : null}
              </div>
            </button>
          ))}
        </aside>

        <div className="panel">
          <h3>{probe.title}</h3>
          <p className="panel-sub">{probe.desc}</p>

          <div className="timeline">
            {(timeline.length
              ? timeline
              : [
                  {
                    id: "prep",
                    label: "Prepare probe",
                    detail: "idle",
                    state: "",
                  },
                  {
                    id: "call",
                    label: "Call mechanism",
                    detail: "idle",
                    state: "",
                  },
                  {
                    id: "assert",
                    label: "Check assertions",
                    detail: "idle",
                    state: "",
                  },
                ]
            ).map((s) => (
              <div className={`tl-step ${s.state || ""}`} key={s.id}>
                <div className="tl-dot" />
                <div className="tl-body">
                  <strong>{s.label}</strong>
                  <span>{s.detail}</span>
                </div>
              </div>
            ))}
          </div>

          {error ? <p style={{ color: "var(--danger)" }}>{error}</p> : null}

          <div className="assertions">
            {assertions.length === 0 ? (
              <span className="assert-chip skip">
                run to generate assertions
              </span>
            ) : (
              assertions.map((a) => (
                <span
                  key={a.id}
                  className={`assert-chip ${a.pass ? "pass" : a.soft ? "skip" : "fail"}`}
                >
                  {a.pass ? "✓" : a.soft ? "~" : "✗"} {a.label}
                </span>
              ))
            )}
          </div>

          {result?.signals ? (
            <>
              <h3 style={{ marginTop: "1.1rem" }}>Signals</h3>
              <SignalPanel signals={result.signals} />
            </>
          ) : null}

          {result?.low?.signals && result?.high?.signals ? (
            <div className="grid-2" style={{ marginTop: "1rem" }}>
              <div>
                <h3>Low inherited (0.05)</h3>
                <p className="panel-sub mono">
                  calibrated {result.low.confidence?.calibrated}
                </p>
                <SignalPanel signals={result.low.signals} />
              </div>
              <div>
                <h3>High inherited (0.75)</h3>
                <p className="panel-sub mono">
                  calibrated {result.high.confidence?.calibrated}
                </p>
                <SignalPanel signals={result.high.signals} />
              </div>
            </div>
          ) : null}

          {probe.body ? (
            <>
              <h3 style={{ marginTop: "1.2rem" }}>Request</h3>
              <pre className="inspector-json">
                {JSON.stringify(probe.body, null, 2)}
              </pre>
            </>
          ) : null}

          {result ? (
            <>
              <h3 style={{ marginTop: "1rem" }}>Response</h3>
              {result.route ? (
                <p>
                  <span className="badge warn">{result.route}</span>{" "}
                  <span className="mono">{result.trust_card_id}</span>
                </p>
              ) : null}
              {result.why_unsure?.length ? (
                <ul>
                  {result.why_unsure.slice(0, 5).map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              ) : null}
              <pre className="inspector-json">
                {JSON.stringify(result, null, 2)}
              </pre>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
