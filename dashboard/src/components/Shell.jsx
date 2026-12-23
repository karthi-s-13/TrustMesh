import BrandMark from "./BrandMark";

const PRODUCT = [
  { id: "keys", label: "API keys", icon: "key" },
  { id: "setup", label: "Setup", icon: "tune" },
];

const DEMO = [{ id: "live", label: "Live agent", icon: "account_tree" }];

const SUBTITLES = {
  keys: "DEVELOPER // CREDENTIALS",
  setup: "DEVELOPER // INTEGRATION",
  live: "JUDGE DEMO // RUNTIME",
  run: "JUDGE DEMO // DETAIL",
};

export default function Shell({
  page,
  user,
  onNavigate,
  onLogout,
  title,
  children,
}) {
  const live = page === "live";
  return (
    <div
      className={`flex flex-col lg:flex-row bg-steel-surface ${
        live ? "h-dvh overflow-hidden" : "min-h-dvh"
      }`}
    >
      <aside
        aria-label="Console navigation"
        className={`w-full lg:w-64 shrink-0 bg-light-inverse-surface text-light-inverse-on-surface flex flex-col justify-between border-r border-light-primary-container ${
          live ? "h-full overflow-y-auto" : "min-h-dvh"
        }`}
      >
        <div className="flex flex-col gap-6 p-5">
          <BrandMark
            light
            onClick={() => onNavigate("home")}
            className="pb-4 border-b border-light-secondary/30"
          />

          <button
            type="button"
            onClick={() => onNavigate("live")}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded bg-congress-blue text-light-on-primary hover:bg-light-secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cornflower transition-colors duration-state-change ease-state-change"
          >
            <span
              className="material-symbols-outlined text-title-lg"
              aria-hidden="true"
            >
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
              const active = page === item.id || page === "run";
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
                    <span className="font-label text-label-lg">
                      {item.label}
                    </span>
                  </span>
                  {active && item.id === "live" ? (
                    <span
                      className="w-2 h-2 rounded-sm bg-scooter"
                      aria-hidden="true"
                    />
                  ) : null}
                </button>
              );
            })}
          </nav>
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
            <span
              className="material-symbols-outlined text-title-lg text-cornflower"
              aria-hidden="true"
            >
              logout
            </span>
            <span className="font-label text-label-lg">Sign out</span>
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 min-h-0 flex flex-col bg-steel-surface w-full">
        {live ? null : (
          <header className="w-full bg-light-surface-container-lowest border-b border-steel-border flex items-center justify-between gap-6 shrink-0 px-8 h-16">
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
              <span
                className="w-2 h-2 rounded-sm bg-scooter"
                aria-hidden="true"
              />
              <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                tau ≥ 0.84
              </span>
            </div>
          </header>
        )}

        <main
          className={`flex-1 flex flex-col min-w-0 min-h-0 w-full ${
            live ? "p-0 overflow-hidden" : "p-8 gap-6 overflow-auto"
          }`}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
