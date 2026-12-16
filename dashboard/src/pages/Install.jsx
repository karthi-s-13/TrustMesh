export default function Install() {
  return (
    <section className="section">
      <h2>Installation</h2>
      <p className="lead">
        Run the Confidence Evaluation Service locally, point your agent at it,
        keep org LLM keys in the agent.
      </p>

      <div className="steps">
        <div className="step">
          <h3>Clone &amp; Python env</h3>
          <pre>{`git clone https://github.com/karthi-s-13/TrustMesh.git
cd TrustMesh
python -m venv .venv
# Windows
.venv\\Scripts\\activate
pip install -r requirements.txt`}</pre>
        </div>

        <div className="step">
          <h3>Start the service</h3>
          <pre>{`uvicorn trustmesh.main:app --reload --port 8080
# Health
curl http://127.0.0.1:8080/health`}</pre>
          <p>
            Optional verifier keys (TrustMesh-owned only): set{" "}
            <code>GEMINI_API_KEY</code> / <code>GROQ_API_KEY</code> in a local{" "}
            <code>.env</code>. Fast path works without them.
          </p>
        </div>

        <div className="step">
          <h3>Wire your agent</h3>
          <pre>{`set TRUSTMESH_URL=http://127.0.0.1:8080
# Call EvaluateClient at before_model / after_model / before_tool / after_tool
# Pass propagated_uncertainty forward as inherited_uncertainty`}</pre>
        </div>

        <div className="step">
          <h3>Frontend (this site)</h3>
          <pre>{`cd dashboard
npm install
npm run dev
# optional: set VITE_TRUSTMESH_URL=http://127.0.0.1:8080`}</pre>
        </div>

        <div className="step">
          <h3>Verify</h3>
          <pre>{`pytest -q
python -m eval.honest_benchmark
python -m demo_agents.scenarios_1_5`}</pre>
        </div>
      </div>
    </section>
  );
}
