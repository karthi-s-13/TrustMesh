const PRODUCT = [
  { id: "keys", label: "API keys" },
  { id: "setup", label: "Setup" },
];

const DEMO = [
  { id: "runs", label: "Runs" },
  { id: "compare", label: "Before / after" },
];

export default function Shell({ page, user, onNavigate, onLogout, title, children }) {
  return (
    <div className="app-shell">
      <aside className="rail">
        <button type="button" className="rail-brand" onClick={() => onNavigate("home")}>
          TrustMesh
          <span>Confidence evaluation</span>
        </button>
        <nav className="rail-nav" aria-label="Console">
          <div className="rail-label">Developer</div>
          {PRODUCT.map((item) => (
            <button
              key={item.id}
              type="button"
              className={page === item.id ? "active" : ""}
              onClick={() => onNavigate(item.id)}
            >
              {item.label}
            </button>
          ))}
          <div className="rail-label">Judge demo</div>
          {DEMO.map((item) => (
            <button
              key={item.id}
              type="button"
              className={page === item.id ? "active" : ""}
              onClick={() => onNavigate(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
        <div className="rail-foot">
          {user?.email || "Signed in"}
          <div className="row-actions" style={{ marginTop: "0.55rem" }}>
            <button type="button" className="btn btn-ghost btn-sm" onClick={onLogout}>
              Sign out
            </button>
          </div>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <h1>{title}</h1>
          <div className="topbar-meta">{user?.email}</div>
        </header>
        <div className={`content ${page === "compare" || page === "run" ? "wide" : ""}`}>
          {children}
        </div>
      </div>
    </div>
  );
}
