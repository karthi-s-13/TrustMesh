import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import { getToken } from "../lib/session";
import { FIXTURE_RUNS } from "../fixtures/runs";

function shortId(id) {
  const s = String(id || "");
  if (s.length <= 10) return s;
  return s.slice(0, 8);
}

function scoreOf(run) {
  const n = Number(run?.score ?? run?.confidence ?? run?.tau);
  if (Number.isFinite(n)) return n.toFixed(2);
  return "—";
}

function statusOf(run) {
  if (run?.live || run?.status === "running") return "live";
  return String(run?.status || "done").toLowerCase();
}

export default function Runs({ onOpenRun }) {
  const [runs, setRuns] = useState([]);
  const [live, setLive] = useState(false);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await api.listRuns(getToken());
        if (cancelled) return;
        const list = data?.runs || [];
        const pocketos = list.filter((r) => r.source === "pocketos");
        const preferred = pocketos.length ? pocketos : list;
        setRuns(preferred.length ? preferred : FIXTURE_RUNS);
        setLive(pocketos.some((r) => r.live));
        setError("");
      } catch (err) {
        if (cancelled) return;
        setRuns(FIXTURE_RUNS);
        setLive(false);
        setError(String(err.message || err));
      }
    }
    load();
    const timer = setInterval(load, 1500);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return runs;
    return runs.filter((r) =>
      [r.title, r.summary, r.id, r.scenario, r.status]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(q)),
    );
  }, [runs, filter]);

  return (
    <div className="flex flex-col gap-6 flex-1">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-6">
        <div className="flex flex-col gap-1">
          <h2 className="font-headline text-headline-md text-light-on-surface">
            PocketOS Agent Runs
          </h2>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
            Review live and completed PocketOS agent trajectories, scenario
            classifications, and Trust Card checkpoints.
          </p>
        </div>

        <div className="w-full md:w-80 relative flex items-center">
          <span
            className="material-symbols-outlined text-title-lg text-light-on-surface-variant absolute left-3 pointer-events-none"
            aria-hidden="true"
          >
            search
          </span>
          <label htmlFor="runs-search" className="sr-only">
            Search PocketOS runs
          </label>
          <input
            id="runs-search"
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Search PocketOS runs..."
            className="w-full pl-10 pr-4 py-2.5 rounded border border-steel-border bg-light-surface-container-lowest font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-congress-blue focus:ring-1 focus:ring-congress-blue focus:outline-none transition-colors duration-state-change ease-state-change"
          />
        </div>
      </div>

      {error ? (
        <p className="font-body text-label-sm text-light-error" role="alert">
          API unreachable — fixtures. {error}
        </p>
      ) : null}

      <section aria-label="PocketOS runs list" className="flex flex-col gap-3">
        {filtered.length === 0 ? (
          <div className="bg-light-surface-container-lowest border border-steel-border rounded px-6 py-8 text-center font-body text-body-md text-light-on-surface-variant">
            No matching runs
          </div>
        ) : (
          filtered.map((run) => {
            const status = statusOf(run);
            const isLive = status === "live" || status === "running";
            const score = scoreOf(run);
            return (
              <button
                key={run.id}
                type="button"
                onClick={() => onOpenRun?.(run.id)}
                className="group text-left bg-light-surface-container-lowest border border-steel-border hover:border-congress-blue rounded px-6 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-colors duration-state-change ease-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue"
              >
                <div className="flex flex-col gap-1 min-w-0">
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-mono-sm text-congress-blue tabular-nums">
                      {shortId(run.id)}
                    </span>
                    <span className="font-headline text-label-lg text-light-on-surface group-hover:text-congress-blue transition-colors duration-state-change ease-state-change truncate">
                      {run.title || run.summary || run.id}
                    </span>
                  </div>
                  <span className="font-body text-label-sm text-light-on-surface-variant">
                    {run.source === "pocketos" ? "PocketOS" : "TrustMesh"} //{" "}
                    {run.scenario || run.mode || "agent"}
                    {live && isLive ? " · streaming" : ""}
                  </span>
                </div>

                <div className="flex items-center gap-4 shrink-0">
                  <span
                    className={
                      isLive
                        ? "inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-light-surface-container border border-cornflower font-mono text-mono-sm text-congress-blue"
                        : "inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-steel-surface border border-steel-border font-mono text-mono-sm text-light-on-surface-variant"
                    }
                  >
                    {isLive ? (
                      <span
                        className="w-1.5 h-1.5 rounded-sm bg-scooter"
                        aria-hidden="true"
                      />
                    ) : null}
                    {isLive ? "live" : status}
                  </span>
                  <span
                    className={`font-mono text-mono-sm tabular-nums ${
                      Number(score) < 0.7
                        ? "text-light-error"
                        : "text-congress-blue"
                    }`}
                  >
                    {score}
                  </span>
                  <span
                    className="material-symbols-outlined text-title-lg text-light-on-surface-variant group-hover:text-congress-blue transition-colors duration-state-change ease-state-change"
                    aria-hidden="true"
                  >
                    chevron_right
                  </span>
                </div>
              </button>
            );
          })
        )}
      </section>
    </div>
  );
}
