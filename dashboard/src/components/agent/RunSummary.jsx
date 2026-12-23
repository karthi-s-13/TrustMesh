import {
  answerHeadline,
  extractAnswer,
  extractQuestions,
} from "../../lib/agentView";

const ANSWERED = {
  label: "Answered",
  detail: "Normal reply — no irreversible tools blocked.",
};

const CLARIFY = {
  label: "Needs clarification",
  detail: "Ask was ambiguous — agent asked instead of guessing.",
};

const ROUTE_COPY = {
  answer: ANSWERED,
  answered: ANSWERED,
  completed: ANSWERED,
  clarify: CLARIFY,
  incomplete: CLARIFY,
  verify: {
    label: "Needs verification",
    detail: "Draft under-grounded — more evidence required.",
  },
  escalate: {
    label: "Escalated",
    detail: "Risky step held for human review.",
  },
  handoff: {
    label: "Handed off",
    detail: "Routed to a specialist or human queue.",
  },
  failed: {
    label: "Did not finish",
    detail: "Run ended without a clean answer.",
  },
};

function routeCopy(route) {
  const key = String(route || "")
    .trim()
    .toLowerCase();
  if (ROUTE_COPY[key]) return ROUTE_COPY[key];
  if (!key || key === "—" || key === "running" || key === "idle") {
    return { label: "Finished", detail: "Pipeline completed this ask." };
  }
  return {
    label: key.replaceAll("_", " "),
    detail: "See the reply for details.",
  };
}

function confLabel(confidence) {
  if (confidence == null || !Number.isFinite(Number(confidence))) return null;
  const n = Number(confidence);
  if (n >= 0.84) return `High · ${n.toFixed(2)}`;
  if (n >= 0.5) return `Medium · ${n.toFixed(2)}`;
  return `Low · ${n.toFixed(2)}`;
}

function pickReply(run, baseline, gated, trustmesh) {
  const headline = answerHeadline(run, 220);
  if (headline) return headline;
  const full = extractAnswer(run);
  if (full && !/^Agent answered confidently/i.test(full)) {
    return full.length > 220 ? `${full.slice(0, 220)}…` : full;
  }
  const note = trustmesh ? gated?.summary : baseline?.summary;
  if (note && !/^Agent answered confidently/i.test(note)) return note;
  return "";
}

export default function RunSummary({
  prompt,
  trustmesh,
  baseline,
  gated,
  route,
  confidence,
  run = null,
}) {
  const resolvedRoute =
    route ||
    gated?.route ||
    baseline?.route ||
    (trustmesh ? "escalate" : "answer");
  const copy = routeCopy(resolvedRoute);
  const conf = confLabel(
    confidence ?? gated?.confidence ?? baseline?.confidence,
  );
  const reply = pickReply(run, baseline, gated, trustmesh);
  const questions = extractQuestions(run).slice(0, 2);
  const ask = (prompt || "").trim();

  return (
    <section className="run-summary" aria-label="Run summary">
      <header className="run-summary-bar">
        <div className="run-summary-bar-left">
          <span className="font-mono text-mono-sm text-congress-blue">
            SUMMARY
          </span>
          <h3 className="run-summary-title">
            {trustmesh ? "TrustMesh gated this run" : "Run complete"}
          </h3>
        </div>
        <div className="run-summary-pills">
          <span className="run-summary-pill">{copy.label}</span>
          {conf ? <span className="run-summary-pill muted">{conf}</span> : null}
        </div>
      </header>

      <div className="run-summary-grid">
        <div className="run-summary-cell">
          <span className="run-summary-label">You asked</span>
          <p className="run-summary-quote">{ask ? `“${ask}”` : "—"}</p>
          <p className="run-summary-hint">{copy.detail}</p>
        </div>
        <div className="run-summary-cell reply">
          <span className="run-summary-label">Agent reply</span>
          <p className="run-summary-body">
            {reply ||
              "No plain-language reply yet. Re-run the ask or open a node above."}
          </p>
          {questions.length ? (
            <ul className="run-summary-list">
              {questions.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>

      {trustmesh && baseline && gated ? (
        <div className="run-summary-compare">
          <div>
            <span className="run-summary-label">Without TrustMesh</span>
            <p>{routeCopy(baseline.route).label}</p>
            <p className="muted">Would continue without a gate.</p>
          </div>
          <div>
            <span className="run-summary-label">With TrustMesh</span>
            <p>{routeCopy(gated.route).label}</p>
            <p className="muted">
              {gated.summary || "Held the risky step for review."}
            </p>
          </div>
        </div>
      ) : null}
    </section>
  );
}
