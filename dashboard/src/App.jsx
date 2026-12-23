import { useEffect, useMemo, useState } from "react";
import Shell from "./components/Shell";
import ApiKeys from "./pages/ApiKeys";
import Home from "./pages/Home";
import LiveAgent from "./pages/LiveAgent";
import Login from "./pages/Login";
import Register from "./pages/Register";
import RunDetail from "./pages/RunDetail";
import Setup from "./pages/Setup";
import { clearSession, getUser } from "./lib/session";

const TITLES = {
  keys: "API keys",
  setup: "Setup",
  live: "Live agent",
  run: "Run detail",
};

function pageFromHash() {
  const h = (window.location.hash || "").replace(/^#/, "");
  if (h === "runs" || h === "compare" || h === "before-after") {
    return "live";
  }
  if (["live", "keys", "setup", "home", "login", "register"].includes(h)) {
    return h;
  }
  return "home";
}

export default function App() {
  const [page, setPage] = useState(() => pageFromHash());
  const [runId, setRunId] = useState(null);
  const [user, setUser] = useState(() => getUser());

  const signedIn = Boolean(user);

  useEffect(() => {
    function onHash() {
      const raw = (window.location.hash || "").replace(/^#/, "");
      if (raw === "runs" || raw === "compare" || raw === "before-after") {
        window.location.hash = "live";
        setPage("live");
        return;
      }
      setPage(pageFromHash());
    }
    onHash();
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  function navigate(next) {
    if (next === "runs" || next === "compare" || next === "before-after") {
      next = "live";
    }
    if ((next === "keys" || next === "setup") && !signedIn) {
      window.location.hash = "login";
      setPage("login");
      return;
    }
    if (next === "live" && !signedIn) {
      window.location.hash = next;
      setPage(next);
      return;
    }
    window.location.hash = next;
    setPage(next);
  }

  function openRun(id) {
    setRunId(id);
    setPage("run");
  }

  function logout() {
    clearSession();
    setUser(null);
    setPage("home");
  }

  const consolePage = useMemo(
    () =>
      ["keys", "setup", "live", "run"].includes(page) &&
      (signedIn || page === "live"),
    [page, signedIn],
  );

  if (page === "home") {
    return <Home onNavigate={navigate} signedIn={signedIn} />;
  }
  if (page === "login") {
    return (
      <Login
        onNavigate={navigate}
        onAuthed={(data) =>
          setUser({ email: data.email, id: data.user_id || data.id })
        }
      />
    );
  }
  if (page === "register") {
    return (
      <Register
        onNavigate={navigate}
        onAuthed={(data) =>
          setUser({ email: data.email, id: data.user_id || data.id })
        }
      />
    );
  }

  if (consolePage) {
    return (
      <Shell
        page={page}
        user={user || { email: "guest@judge.demo" }}
        onNavigate={navigate}
        onLogout={logout}
        title={TITLES[page] || "Console"}
      >
        {page === "keys" ? <ApiKeys /> : null}
        {page === "setup" ? <Setup /> : null}
        {page === "live" ? <LiveAgent /> : null}
        {page === "run" ? (
          <RunDetail runId={runId} onBack={() => navigate("live")} />
        ) : null}
      </Shell>
    );
  }

  return <Home onNavigate={navigate} signedIn={signedIn} />;
}
