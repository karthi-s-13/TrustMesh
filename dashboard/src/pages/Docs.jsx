import { useState } from "react";

const SECTIONS = [
  {
    id: "overview",
    title: "Overview",
    body: (
      <>
        <p>
          TrustMesh is a <strong>Confidence Evaluation Service</strong>. Your
          agent keeps calling its own LLM with its own keys. At natural
          checkpoints it POSTs to <code>/v1/evaluate</code> and applies the
          returned route + directive.
        </p>
        <p>
          Canonical routes: <code>answer</code>, <code>verify</code>,{" "}
          <code>clarify</code>, <code>handoff</code>, <code>escalate</code>.
        </p>
      </>
    ),
  },
  {
    id: "evaluate",
    title: "POST /v1/evaluate",
    body: (
      <>
        <p>
          Same endpoint for all checkpoints. Set <code>checkpoint</code> to one
          of:
        </p>
        <ul>
          <li>
            <code>before_model</code> — ambiguity / injection / early clarify
          </li>
          <li>
            <code>after_model</code> — score draft + planned tools
          </li>
          <li>
            <code>before_tool</code> — allow / block / escalate
          </li>
          <li>
            <code>after_tool</code> — store evidence, re-score
          </li>
        </ul>
        <pre>{`curl -s http://127.0.0.1:8080/v1/evaluate -H "Content-Type: application/json" -d '{
  "session_id": "sess_1",
  "agent_id": "support_bot",
  "checkpoint": "before_tool",
  "user_query": "Refund $850 for order 1042",
  "planned_tools": [{
    "name": "refund_payment",
    "arguments": {"order_id": "1042", "amount": 850}
  }],
  "evidence": [],
  "inherited_uncertainty": 0.31
}'`}</pre>
      </>
    ),
  },
  {
    id: "propagation",
    title: "Propagation",
    body: (
      <p>
        Pass <code>inherited_uncertainty</code> from the previous
        response&apos;s <code>propagated_uncertainty</code>. Fusion dampens
        overconfidence so a clean later tool result cannot fully erase earlier
        doubt.
      </p>
    ),
  },
  {
    id: "tickets",
    title: "Tickets & firewall",
    body: (
      <>
        <p>
          Escalations create tickets under <code>/v1/tickets</code>. Resolve
          with APPROVED / REJECTED.
        </p>
        <p>
          Optional hard gate: <code>POST /v1/actions/execute</code> —
          irreversible tools only run after evaluate allows them (decision check
          ≠ HTTP 200 alone).
        </p>
      </>
    ),
  },
  {
    id: "hooks",
    title: "Agent hooks",
    body: (
      <>
        <p>
          Use <code>trustmesh.adapters.http_client.EvaluateClient</code> from
          your agent loop. Your teammate owns the agent wiring — TrustMesh only
          needs the HTTP contract.
        </p>
        <pre>{`from trustmesh.adapters.http_client import EvaluateClient

with EvaluateClient("http://127.0.0.1:8080") as tm:
    gate = tm.before_tool(
        session_id=session,
        user_query=query,
        tool=planned_tool,
        evidence=evidence,
        inherited_uncertainty=inherited,
    )
    if not gate.directive.allow_tool:
        return gate.directive.replace_assistant_text`}</pre>
      </>
    ),
  },
];

export default function Docs() {
  const [active, setActive] = useState(SECTIONS[0].id);
  const section = SECTIONS.find((s) => s.id === active) || SECTIONS[0];

  return (
    <section className="section">
      <h2>Documentation</h2>
      <p className="lead">
        Contracts and integration notes for the Confidence Evaluation Service.
      </p>
      <div className="doc-layout">
        <nav className="doc-side" aria-label="Docs sections">
          {SECTIONS.map((s) => (
            <button
              key={s.id}
              type="button"
              className={s.id === active ? "active" : ""}
              onClick={() => setActive(s.id)}
            >
              {s.title}
            </button>
          ))}
        </nav>
        <article className="doc-panel">
          <h3>{section.title}</h3>
          {section.body}
        </article>
      </div>
    </section>
  );
}
