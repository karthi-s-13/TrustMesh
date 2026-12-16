import { useEffect, useState } from "react";
import { api } from "./api";
import Admin from "./pages/Admin";
import Console from "./pages/Console";
import Docs from "./pages/Docs";
import Install from "./pages/Install";
import Lab from "./pages/Lab";
import Landing from "./pages/Landing";

const PAGES = [
  { id: "home", label: "Home" },
  { id: "docs", label: "Docs" },
  { id: "install", label: "Install" },
  { id: "console", label: "Console" },
  { id: "admin", label: "Admin" },
  { id: "lab", label: "Lab" },
];

export default function App() {
  const [page, setPage] = useState("home");
  const [health, setHealth] = useState(null);

  useEffect(() => {
    let alive = true;
    api
      .getHealth()
      .then((h) => {
        if (alive) setHealth(h);
      })
      .catch(() => {
        if (alive) setHealth(null);
      });
    return () => {
      alive = false;
    };
  }, [page]);

  return (
    <div className="app">
      <header className="nav">
        <button
          type="button"
          className="nav-brand"
          onClick={() => setPage("home")}
        >
          TrustMesh
        </button>
        <nav className="nav-links" aria-label="Primary">
          {PAGES.map((p) => (
            <button
              key={p.id}
              type="button"
              className={page === p.id ? "active" : ""}
              onClick={() => setPage(p.id)}
            >
              {p.label}
            </button>
          ))}
        </nav>
        <div className="nav-status">
          <span className={`dot ${health ? "on" : ""}`} />
          {health
            ? `${health.store_backend || "api"} · v${health.version}`
            : "API offline"}
        </div>
      </header>

      {page === "home" ? <Landing onNavigate={setPage} /> : null}
      {page === "docs" ? <Docs /> : null}
      {page === "install" ? <Install /> : null}
      {page === "console" ? <Console /> : null}
      {page === "admin" ? <Admin /> : null}
      {page === "lab" ? <Lab /> : null}

      <footer className="footer">
        TrustMesh · Confidence Evaluation Service · Admin + Lab for operators
      </footer>
    </div>
  );
}
