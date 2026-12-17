export default function Home({ onNavigate, signedIn }) {
  return (
    <div className="home-hero">
      <nav className="home-nav">
        <button type="button" className="brand" onClick={() => onNavigate("home")}>
          TrustMesh
        </button>
        <div className="home-cta">
          {signedIn ? (
            <button type="button" className="btn btn-primary" onClick={() => onNavigate("keys")}>
              Open console
            </button>
          ) : (
            <>
              <button type="button" className="btn btn-ghost" onClick={() => onNavigate("login")}>
                Sign in
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => onNavigate("register")}
              >
                Get API key
              </button>
            </>
          )}
        </div>
      </nav>
      <main className="home-main">
        <h1>Know when your agent should hesitate.</h1>
        <p>
          Register, generate an API key, install the SDK, and call{" "}
          <span className="mono">evaluate</span> at agent checkpoints. For judges: inspect
          baseline vs TrustMesh runs step by step.
        </p>
        <div className="row-actions">
          <button
            type="button"
            className="btn btn-accent"
            onClick={() => onNavigate(signedIn ? "setup" : "register")}
          >
            {signedIn ? "View setup" : "Create account"}
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => onNavigate("compare")}>
            See before / after
          </button>
        </div>
      </main>
    </div>
  );
}
