import { useMemo, useState } from "react";
import Shell from "./components/Shell";
import ApiKeys from "./pages/ApiKeys";
import Compare from "./pages/Compare";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import RunDetail from "./pages/RunDetail";
import Runs from "./pages/Runs";
import Setup from "./pages/Setup";
import { clearSession, getUser } from "./lib/session";

const TITLES = {
  keys: "API keys",
  setup: "Setup",
  runs: "Runs",
  run: "Run detail",
  compare: "Before / after",
};

export default function App() {
  const [page, setPage] = useState("home");
  const [runId, setRunId] = useState(null);
  const [user, setUser] = useState(() => getUser());

  const signedIn = Boolean(user);

  function navigate(next) {
    if ((next === "keys" || next === "setup" || next === "runs") && !signedIn) {
      setPage("login");
      return;
    }
    if (next === "compare" && !signedIn) {
      setPage("compare");
      return;
    }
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
      ["keys", "setup", "runs", "run", "compare"].includes(page) &&
      (signedIn || page === "compare"),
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
        page={page === "run" ? "runs" : page}
        user={user || { email: "guest@judge.demo" }}
        onNavigate={navigate}
        onLogout={logout}
        title={TITLES[page] || "Console"}
      >
        {page === "keys" ? <ApiKeys /> : null}
        {page === "setup" ? <Setup /> : null}
        {page === "runs" ? <Runs onOpenRun={openRun} /> : null}
        {page === "run" ? (
          <RunDetail runId={runId} onBack={() => navigate("runs")} />
        ) : null}
        {page === "compare" ? <Compare /> : null}
      </Shell>
    );
  }

  return <Home onNavigate={navigate} signedIn={signedIn} />;
}
