import CodeBlock from "../components/CodeBlock";
import { api } from "../lib/api";

const INSTALL = `pip install "trustmesh @ git+https://github.com/karthi-s-13/TrustMesh.git"`;

const BASIC = `from trustmesh import TrustMesh

client = TrustMesh(api_key="tm_your_key_here")

result = client.evaluate(
    checkpoint="before_tool",
    session_id="sess_demo",
    user_query="Refund $850 for order 1042",
    planned_tools=[
        {
            "name": "refund_payment",
            "arguments": {"order_id": "1042", "amount": 850, "payee": "John"},
        }
    ],
    evidence=[],
)

print(result.route)
print(result.directive.allow_tool)
print(result.why_unsure)`;

const ENV = `# Optional instead of passing api_key=
export TRUSTMESH_API_KEY=tm_your_key_here
export TRUSTMESH_URL=${api.base}`;

export default function Setup() {
  return (
    <div className="flex flex-col gap-6 flex-1">
      <div className="flex flex-col gap-1">
        <h2 className="font-headline text-headline-md text-light-on-surface">
          Integration Setup
        </h2>
        <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
          Same rhythm as OpenAI’s Python client: install the package, construct
          a client with your API key, call{" "}
          <span className="font-mono text-mono-sm text-congress-blue">
            evaluate
          </span>{" "}
          with checkpoint payload fields.
        </p>
      </div>
      <div className="stack">
        <div className="panel panel-pad">
          <h2 style={{ margin: "0 0 0.35rem", fontSize: "1rem" }}>
            1. Install
          </h2>
          <CodeBlock code={INSTALL} label="bash" />
        </div>

        <div className="panel panel-pad">
          <h2 style={{ margin: "0 0 0.35rem", fontSize: "1rem" }}>
            2. Call evaluate
          </h2>
          <p className="page-lead" style={{ marginBottom: "0.5rem" }}>
            Point at your TrustMesh service URL. The SDK sends{" "}
            <span className="mono">Authorization: Bearer tm_…</span>.
          </p>
          <CodeBlock code={BASIC} label="python" />
        </div>

        <div className="panel panel-pad">
          <h2 style={{ margin: "0 0 0.35rem", fontSize: "1rem" }}>
            3. Env defaults
          </h2>
          <CodeBlock code={ENV} label="bash" />
        </div>

        <div className="panel panel-pad">
          <h2 style={{ margin: "0 0 0.5rem", fontSize: "1rem" }}>
            Checkpoints
          </h2>
          <table className="table">
            <thead>
              <tr>
                <th>Helper</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="mono">client.before_model(...)</td>
                <td>Before the agent LLM call</td>
              </tr>
              <tr>
                <td className="mono">client.after_model(...)</td>
                <td>After draft / planned tools</td>
              </tr>
              <tr>
                <td className="mono">client.before_tool(...)</td>
                <td>Before irreversible tools</td>
              </tr>
              <tr>
                <td className="mono">client.after_tool(...)</td>
                <td>After tool results</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
