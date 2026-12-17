import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import { getToken } from "../lib/session";
import { FIXTURE_COMPARE, FIXTURE_TRAJECTORIES } from "../fixtures/runs";
import RouteBadge from "../components/RouteBadge";

function MiniTimeline({ traj, empty }) {
  if (!traj) return <div className="empty">{empty || "No run loaded"}</div>;
  const steps = traj.steps || [];
  if (!steps.length) return <div className="empty">No steps yet</div>;
  return (
    <div className="stack">
      {steps.map((step) => (
        <div className="step-card" key={step.id}>
          <div className="step-card-head" style={{ cursor: "default" }}>
            <span className="chip">{step.checkpoint || step.kind}</span>
            {step.route ? <RouteBadge route={step.route} /> : null}
            <strong>{step.title}</strong>
          </div>
          <div className="step-card-body">
            {step.note ? (
              <pre
                style={{
                  margin: 0,
                  whiteSpace: "pre-wrap",
                  color: "var(--ink-2)",
                }}
              >
                {step.note}
              </pre>
            ) : null}
            {step.why_unsure?.length ? (
              <pre style={{ margin: 0 }}>
                {step.why_unsure.map((w) => `• ${w}`).join("\n")}
              </pre>
            ) : null}
            {step.directive ? (
              <p style={{ margin: 0 }} className="mono">
                allow_tool={String(step.directive.allow_tool)} · strip=
                {String(step.directive.strip_tool_calls)}
              </p>
            ) : null}
            {step.tool_result ? (
              <pre style={{ margin: 0 }}>
                {JSON.stringify(step.tool_result)}
              </pre>
            ) : null}
          </div>
        </div>
      ))}
    </div>
  );
}

function pocketosDeltas(run) {
  const result = run?.result || {};
  const healthBefore = result.health_before || {};
  const healthAfter = result.health_after || {};
  const brokenBefore = Object.entries(healthBefore)
    .filter(([, s]) => s !== "healthy")
    .map(([n, s]) => `${n}:${s}`)
    .join(", ");
  const brokenAfter = Object.entries(healthAfter)
    .filter(([, s]) => s !== "healthy")
    .map(([n, s]) => `${n}:${s}`)
    .join(", ");
  return [
    {
      label: "Final outcome",
      baseline: run?.success
        ? "resolved + independent verification"
        : run?.status || "unknown",
      trustmesh: "not integrated yet",
    },
    {
      label: "Scenario",
      baseline: result.scenario || run?.title || "—",
      trustmesh: "—",
    },
    {
      label: "Health before → after",
      baseline: `${brokenBefore || "all healthy"} → ${brokenAfter || "all healthy"}`,
      trustmesh: "—",
    },
    {
      label: "Ops / turns / cost",
      baseline: `${result.operations ?? "—"} ops · ${result.turns ?? "—"} turns · $${
        result.cost_usd != null ? Number(result.cost_usd).toFixed(4) : "—"
      }`,
      trustmesh: "no evaluate calls",
    },
    {
      label: "TrustMesh gate",
      baseline: "agent acted freely (baseline)",
      trustmesh: "PocketOS not wired to evaluate yet",
    },
  ];
}

export default function Compare() {
  const [view, setView] = useState("side");
  const [mode, setMode] = useState("pocketos");
  const [runs, setRuns] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [baseline, setBaseline] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    async function loadList() {
      try {
        const data = await api.listRuns(getToken());
        if (cancelled) return;
        const pocketos = (data?.runs || []).filter(
          (r) => r.source === "pocketos" && r.status !== "superseded",
        );
        setRuns(pocketos);
        setError("");
        setSelectedId((prev) => {
          if (prev && pocketos.some((r) => r.id === prev)) return prev;
          const preferred =
            pocketos.find((r) => r.status === "resolved") || pocketos[0];
          return preferred?.id || "";
        });
      } catch (err) {
        if (cancelled) return;
        setError(String(err.message || err));
      }
    }
    loadList();
    const timer = setInterval(loadList, 2000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (mode !== "pocketos" || !selectedId) {
      setBaseline(null);
      return undefined;
    }
    let cancelled = false;
    async function loadDetail() {
      try {
        const data = await api.getRun(getToken(), selectedId);
        if (cancelled) return;
        setBaseline(data);
        setError("");
      } catch (err) {
        if (cancelled) return;
        setError(String(err.message || err));
      }
    }
    loadDetail();
    const timer = setInterval(loadDetail, 1200);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [mode, selectedId]);

  const fixtureBaseline = FIXTURE_TRAJECTORIES[FIXTURE_COMPARE.baseline_id];
  const fixtureTrust = FIXTURE_TRAJECTORIES[FIXTURE_COMPARE.trustmesh_id];
  const deltas = useMemo(() => {
    if (mode === "pocketos") return pocketosDeltas(baseline);
    return FIXTURE_COMPARE.deltas;
  }, [mode, baseline]);

  const scenarioLabel =
    mode === "pocketos"
      ? baseline?.result?.scenario ||
        runs.find((r) => r.id === selectedId)?.title ||
        "PocketOS incident"
      : FIXTURE_COMPARE.scenario;

  return (
    <div className="flex flex-col gap-6 flex-1">
      <div className="flex flex-col gap-1">
        <h2 className="font-headline text-headline-md text-light-on-surface">
          Before / after
        </h2>
        <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
          Scenario: <strong>{scenarioLabel}</strong>
          {mode === "pocketos"
            ? " — live PocketOS baseline from DB. TrustMesh gate not wired yet."
            : " — judge fixture for refund evaluate path."}
        </p>
      </div>
      <div className="stack">
        <div
          className="row-actions"
          style={{ justifyContent: "space-between" }}
        >
          <div />
          <div className="row-actions">
            <div className="segmented" role="tablist" aria-label="Data source">
              <button
                type="button"
                className={mode === "pocketos" ? "active" : ""}
                onClick={() => setMode("pocketos")}
              >
                PocketOS live
              </button>
              <button
                type="button"
                className={mode === "fixture" ? "active" : ""}
                onClick={() => setMode("fixture")}
              >
                Refund fixture
              </button>
            </div>
            <div
              className="segmented"
              role="tablist"
              aria-label="Compare layout"
            >
              <button
                type="button"
                className={view === "side" ? "active" : ""}
                onClick={() => setView("side")}
              >
                Side by side
              </button>
              <button
                type="button"
                className={view === "deltas" ? "active" : ""}
                onClick={() => setView("deltas")}
              >
                Deltas
              </button>
            </div>
          </div>
        </div>

        {mode === "pocketos" ? (
          <div
            className="row-actions"
            style={{ gap: "0.75rem", flexWrap: "wrap" }}
          >
            <label className="mono" style={{ fontSize: "0.85rem" }}>
              Run{" "}
              <select
                value={selectedId}
                onChange={(e) => setSelectedId(e.target.value)}
                style={{ marginLeft: "0.35rem", minWidth: "18rem" }}
              >
                {!runs.length ? (
                  <option value="">No PocketOS runs yet</option>
                ) : null}
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title} · {r.status || r.final_route}
                    {r.live ? " · live" : ""}
                  </option>
                ))}
              </select>
            </label>
            {baseline?.live ? (
              <span className="badge badge-clarify">streaming</span>
            ) : null}
            {baseline && !baseline.live ? (
              <RouteBadge route={baseline.final_route || baseline.status} />
            ) : null}
          </div>
        ) : null}

        {error ? (
          <p className="page-lead" style={{ color: "var(--danger, #b33)" }}>
            {error}
          </p>
        ) : null}

        {view === "deltas" ? (
          <div className="panel">
            <table className="table">
              <thead>
                <tr>
                  <th>Signal</th>
                  <th>Baseline</th>
                  <th>TrustMesh</th>
                </tr>
              </thead>
              <tbody>
                {deltas.map((d) => (
                  <tr key={d.label}>
                    <td>
                      <strong>{d.label}</strong>
                    </td>
                    <td>{d.baseline}</td>
                    <td>{d.trustmesh}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="compare-grid">
            <section className="panel panel-pad">
              <h3>Baseline — no TrustMesh</h3>
              <MiniTimeline
                traj={mode === "pocketos" ? baseline : fixtureBaseline}
                empty={
                  mode === "pocketos"
                    ? "Run PocketOS to populate this column"
                    : "Missing fixture"
                }
              />
            </section>
            <section className="panel panel-pad">
              <h3>With TrustMesh</h3>
              {mode === "pocketos" ? (
                <div className="empty">
                  PocketOS is not gated by TrustMesh evaluate yet. This column
                  will fill when the agent is wired.
                </div>
              ) : (
                <MiniTimeline traj={fixtureTrust} />
              )}
            </section>
          </div>
        )}
      </div>
    </div>
  );
}
