import { useMemo, useState } from "react";
import BrandMark from "./BrandMark";

const PRODUCT = [
  { id: "keys", label: "API keys", icon: "key" },
  { id: "setup", label: "Setup", icon: "tune" },
];

const DEMO = [
  { id: "live", label: "Live agent", icon: "account_tree" },
  { id: "runs", label: "Runs", icon: "history" },
  { id: "compare", label: "Before/after", icon: "compare_arrows" },
];

const SUBTITLES = {
  keys: "DEVELOPER // CREDENTIALS",
  setup: "DEVELOPER // INTEGRATION",
  live: "JUDGE DEMO // RUNTIME",
  runs: "JUDGE DEMO // HISTORY",
  run: "JUDGE DEMO // DETAIL",
  compare: "JUDGE DEMO // VERIFICATION",
};

function scoreTone(label) {
  const n = Number.parseFloat(String(label || "").replace(/[^\d.]/g, ""));
  if (!Number.isFinite(n)) return "bg-scooter";
  return n < 0.7 ? "bg-light-error" : "bg-scooter";
}

export default function Shell({
  page,
  user,
  onNavigate,
  onOpenRun,
  onLogout,
  title,
  children,
  recents = [],
  activeRunId = null,
}) {
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);

  const visibleRecents = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return recents.slice(0, 8);
    return recents
      .filter((r) =>
        String(r.label || "")
          .toLowerCase()
          .includes(q),
      )
      .slice(0, 8);
  }, [recents, query]);

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-steel-surface">
      <aside
        aria-label="Console navigation"
        className="w-full lg:w-64 shrink-0 min-h-screen bg-light-inverse-surface text-light-inverse-on-surface flex flex-col justify-between border-r border-light-primary-container"
      >
        <div className="flex flex-col gap-6 p-5">
          <BrandMark light onClick={() => onNavigate("home")} className="pb-4 border-b border-light-secondary/30" />

          <button
            type="button"
            onClick={() => onNavigate("live")}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded bg-congress-blue text-light-on-primary hover:bg-light-secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cornflower transition-colors duration-state-change ease-state-change"
          >
            <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
              add
            </span>
            <span className="font-label text-label-lg">New ask</span>
          </button>

          <nav aria-label="Developer" className="flex flex-col gap-1.5">
            <span className="px-3 pb-1 font-mono text-mono-sm text-cornflower uppercase tracking-wider">
              Developer
            </span>
            {PRODUCT.map((item) => {
              const active = page === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onNavigate(item.id)}
                  className={
                    active
                      ? "flex items-center gap-3 px-3 py-2 rounded bg-congress-blue text-light-on-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-cornflower"
                      : "flex items-center gap-3 px-3 py-2 rounded text-light-inverse-on-surface hover:bg-light-primary-container transition-colors duration-state-change ease-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-cornflower"
                  }
                >
                  <span
                    className={`material-symbols-outlined text-title-lg ${
                      active ? "text-light-on-primary" : "text-cornflower"
                    }`}
                    aria-hidden="true"
                  >
                    {item.icon}
                  </span>
                  <span className="font-label text-label-lg">{item.label}</span>
                </button>
              );
            })}
          </nav>

          <nav aria-label="Judge demo" className="flex flex-col gap-1.5">
            <span className="px-3 pb-1 font-mono text-mono-sm text-cornflower uppercase tracking-wider">
              Judge demo
            </span>
            {DEMO.map((item) => {
              const active = page === item.id || (page === "run" && item.id === "runs");
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-current={active ? "page" : undefined}
                  onClick={() => onNavigate(item.id)}
                  className={
                    active
                      ? "flex items-center justify-between gap-3 px-3 py-2 rounded bg-congress-blue text-light-on-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-cornflower"
                      : "flex items-center gap-3 px-3 py-2 rounded text-light-inverse-on-surface hover:bg-light-primary-container transition-colors duration-state-change ease-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-cornflower"
                  }
                >
                  <span className="flex items-center gap-3">
                    <span
                      className={`material-symbols-outlined text-title-lg ${
                        active ? "text-light-on-primary" : "text-cornflower"
                      }`}
                      aria-hidden="true"
                    >
                      {item.icon}
                    </span>
                    <span className="font-label text-label-lg">{item.label}</span>
                  </span>
                  {active && item.id === "live" ? (
                    <span className="w-2 h-2 rounded-sm bg-scooter" aria-hidden="true" />
                  ) : null}
                </button>
              );
            })}
          </nav>

          {recents.length ? (
            <div className="flex flex-col gap-2 pt-3 border-t border-light-secondary/30">
              <div className="px-3 flex items-center justify-between gap-2">
                {!searchOpen ? (
                  <span className="font-mono text-mono-sm text-cornflower uppercase tracking-wider">
                    Recent runs
                  </span>
                ) : (
                  <span className="font-mono text-mono-sm text-cornflower uppercase tracking-wider">
                    Search
                  </span>
                )}
                <button
                  type="button"
                  aria-label="Search recent runs"
                  aria-expanded={searchOpen}
                  onClick={() => {
                    setSearchOpen((v) => !v);
                    if (searchOpen) setQuery("");
                  }}
                  className="inline-flex items-center justify-center w-7 h-7 rounded-sm text-cornflower hover:bg-light-primary-container focus-visible:outline focus-visible:outline-2 focus-visible:outline-cornflower"
                >
                  <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                    search
                  </span>
                </button>
              </div>
              {searchOpen ? (
                <div className="px-3">
                  <input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search runs"
                    aria-label="Search recent runs"
                    onKeyDown={(e) => {
                      if (e.key === "Escape") {
                        setSearchOpen(false);
                        setQuery("");
                      }
                    }}
                    className="w-full px-2.5 py-1.5 rounded border border-light-secondary/40 bg-light-inverse-surface font-body text-label-sm text-light-inverse-on-surface placeholder:text-cornflower/70 focus:border-cornflower focus:outline-none"
                  />
                </div>
              ) : null}
              <ul className="flex flex-col gap-1">
                {visibleRecents.map((item) => {
                  const active = activeRunId === item.id;
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        title={item.label}
                        onClick={() => onOpenRun?.(item.id)}
                        className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded transition-colors duration-state-change ease-state-change ${
                          active
                            ? "bg-light-primary-container"
                            : "hover:bg-light-primary-container"
                        }`}
                      >
                        <span className="flex items-center gap-2 min-w-0">
                          <span
                            className={`w-1.5 h-1.5 rounded-sm shrink-0 ${scoreTone(item.score)}`}
                            aria-hidden="true"
                          />
                          <span className="font-body text-label-sm text-light-inverse-on-surface truncate">
                            {item.label}
                          </span>
                        </span>
                        {item.score != null ? (
                          <span className="font-mono text-mono-sm text-cornflower tabular-nums shrink-0">
                            {item.score}
                          </span>
                        ) : null}
                      </button>
                    </li>
                  );
                })}
                {query && !visibleRecents.length ? (
                  <li className="px-3 py-2 font-body text-label-sm text-cornflower">
                    No runs found
                  </li>
                ) : null}
              </ul>
            </div>
          ) : null}
        </div>

        <div className="p-5 border-t border-light-secondary/30 flex flex-col gap-2">
          <span className="px-3 font-body text-label-sm text-cornflower truncate">
            {user?.email || "Signed in"}
          </span>
          <button
            type="button"
            onClick={onLogout}
            className="flex items-center gap-3 px-3 py-2 rounded text-light-inverse-on-surface hover:bg-light-primary-container transition-colors duration-state-change ease-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-cornflower"
          >
            <span className="material-symbols-outlined text-title-lg text-cornflower" aria-hidden="true">
              logout
            </span>
            <span className="font-label text-label-lg">Sign out</span>
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col bg-steel-surface">
        <header className="w-full bg-light-surface-container-lowest border-b border-steel-border px-8 h-16 flex items-center justify-between gap-6">
          <div className="flex items-center gap-4 min-w-0">
            <h1 className="font-headline text-title-lg text-light-on-surface truncate">
              {title}
            </h1>
            <span className="text-light-outline-variant" aria-hidden="true">
              /
            </span>
            <span className="font-mono text-mono-sm text-congress-blue truncate">
              {SUBTITLES[page] || "CONSOLE"}
            </span>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <span className="w-2 h-2 rounded-sm bg-scooter" aria-hidden="true" />
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
              tau ≥ 0.84
            </span>
          </div>
        </header>

        <main className="flex-1 p-8 flex flex-col gap-6 min-w-0">{children}</main>
      </div>
    </div>
  );
}
