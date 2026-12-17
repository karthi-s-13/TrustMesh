import { useEffect, useMemo, useState } from "react";
import Shell from "./components/Shell";
import ApiKeys from "./pages/ApiKeys";
import Compare from "./pages/Compare";
import Home from "./pages/Home";
import LiveAgent from "./pages/LiveAgent";
import Login from "./pages/Login";
import Register from "./pages/Register";
import RunDetail from "./pages/RunDetail";
import Runs from "./pages/Runs";
import Setup from "./pages/Setup";
import { api } from "./lib/api";
import { clearSession, getToken, getUser } from "./lib/session";

const TITLES = {
  keys: "API keys",
  setup: "Setup",
  live: "Live agent",
  runs: "Runs",
  run: "Run detail",
  compare: "Before / after",
};

function pageFromHash() {
  const h = (window.location.hash || "").replace(/^#/, "");
  if (
    [
      "live",
      "runs",
      "compare",
      "keys",
      "setup",
      "home",
      "login",
      "register",
    ].includes(h)
  ) {
    return h;
  }
  return "home";
}

export default function App() {
  const [page, setPage] = useState(() => pageFromHash());
  const [runId, setRunId] = useState(null);
  const [user, setUser] = useState(() => getUser());
  const [recents, setRecents] = useState([]);

  const signedIn = Boolean(user);

  useEffect(() => {
    function onHash() {
      setPage(pageFromHash());
    }
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    if (!signedIn && page !== "live" && page !== "compare") return undefined;
    let cancelled = false;
    async function load() {
      try {
        const data = await api.listRuns(getToken());
        if (cancelled) return;
        const list = (data?.runs || [])
          .filter(
            (r) =>
              r.source === "pocketos" ||
              String(r.id || "").startsWith("ask-") ||
              String(r.id || "").startsWith("pocketos"),
          )
          .slice(0, 12)
          .map((r) => ({
            id: r.id,
            label: r.title || r.summary || r.id,
          }));
        setRecents(list);
      } catch {
        if (!cancelled) setRecents([]);
      }
    }
    load();
    const timer = setInterval(load, 4000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [signedIn, page]);

  function navigate(next) {
    if ((next === "keys" || next === "setup" || next === "runs") && !signedIn) {
      window.location.hash = "login";
      setPage("login");
      return;
    }
    if ((next === "compare" || next === "live") && !signedIn) {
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
      ["keys", "setup", "live", "runs", "run", "compare"].includes(page) &&
      (signedIn || page === "compare" || page === "live"),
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
        onOpenRun={openRun}
        onLogout={logout}
        title={TITLES[page] || "Console"}
        recents={recents}
        activeRunId={page === "run" ? runId : null}
      >
        {page === "keys" ? <ApiKeys /> : null}
        {page === "setup" ? <Setup /> : null}
        {page === "live" ? <LiveAgent onStarted={openRun} /> : null}
        {page === "runs" ? <Runs onOpenRun={openRun} /> : null}
        {page === "run" ? (
          <RunDetail runId={runId} onBack={() => navigate("live")} />
        ) : null}
        {page === "compare" ? <Compare /> : null}
      </Shell>
    );
  }

  return <Home onNavigate={navigate} signedIn={signedIn} />;
}
