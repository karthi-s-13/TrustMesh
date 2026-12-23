export default function Landing({ onNavigate }) {
  return (
    <>
      <section className="hero" aria-label="TrustMesh hero">
        <div className="hero-media" aria-hidden="true" />
        <div className="hero-copy">
          <p className="hero-brand">TrustMesh</p>
          <h2>Know when your agent should hesitate.</h2>
          <p>
            A Confidence Evaluation Service your agent calls at checkpoints —
            calibrated score, explainable Trust Card, and a clear route before
            irreversible actions.
          </p>
          <div className="cta-row">
            <button
              className="btn btn-primary"
              type="button"
              onClick={() => onNavigate("docs", { docId: "installation" })}
            >
              Get started (pip)
            </button>
            <button
              className="btn btn-ghost"
              type="button"
              onClick={() => onNavigate("docs", { docId: "overview" })}
            >
              Read the docs
            </button>
          </div>
        </div>
      </section>

      <section className="section">
        <h2>One evaluate protocol. Four checkpoints.</h2>
        <p className="lead">
          Keep your org LLM keys. Install with pip, point{" "}
          <code className="mono">TRUSTMESH_URL</code> at the service, and hook
          evaluate into your agent loop.
        </p>
        <div className="feature-grid">
          <article className="feature">
            <h3>Fast path first</h3>
            <p>
              Ambiguity, injection, evidence binding, and amount limits — no
              verifier LLM required.
            </p>
          </article>
          <article className="feature">
            <h3>Verify when needed</h3>
            <p>
              Semantic entropy, bidirectional grounding, and bounded CoVe-style
              rewrite when risk rises.
            </p>
          </article>
          <article className="feature">
            <h3>Operate with proof</h3>
            <p>
              Admin metrics, hash-chained audit, and Lab probes that assert each
              mechanism stage.
            </p>
          </article>
        </div>
        <div className="cta-row" style={{ marginTop: "1.75rem" }}>
          <button
            className="btn btn-mint"
            type="button"
            onClick={() => onNavigate("docs", { docId: "installation" })}
          >
            Installation
          </button>
          <button
            className="btn btn-quiet"
            type="button"
            onClick={() => onNavigate("lab")}
          >
            Open Lab
          </button>
        </div>
      </section>
    </>
  );
}
