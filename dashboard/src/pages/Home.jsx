import BrandMark from "../components/BrandMark";

export default function Home({ onNavigate, signedIn }) {
  return (
    <div className="min-h-screen flex flex-col justify-between bg-light-surface">
      <header className="w-full bg-light-surface-container-lowest border-b border-steel-border sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-page-margin h-16 flex items-center justify-between gap-6">
          <BrandMark onClick={() => onNavigate("home")} />

          <nav aria-label="Primary actions" className="flex items-center gap-4">
            {signedIn ? (
              <button
                type="button"
                onClick={() => onNavigate("keys")}
                className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change"
              >
                <span className="font-label text-label-lg">Open console</span>
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => onNavigate("login")}
                  className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded text-light-on-surface hover:text-congress-blue hover:bg-steel-surface focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change"
                >
                  <span className="font-label text-label-lg">Sign in</span>
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate("register")}
                  className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue transition-colors duration-state-change ease-state-change"
                >
                  <span className="font-label text-label-lg">Get API key</span>
                </button>
              </>
            )}
          </nav>
        </div>
      </header>

      <main id="top" className="flex-1 flex flex-col">
        <section className="relative w-full bg-light-inverse-surface overflow-hidden border-b border-steel-border">
          <div
            className="absolute inset-0 opacity-40"
            style={{
              backgroundImage:
                "linear-gradient(90deg, transparent 0%, transparent 49%, rgba(139,188,226,0.12) 50%, transparent 51%), linear-gradient(0deg, transparent 0%, transparent 49%, rgba(139,188,226,0.08) 50%, transparent 51%)",
              backgroundSize: "48px 48px",
            }}
            aria-hidden="true"
          />
          <div
            className="absolute inset-0 bg-gradient-to-r from-light-inverse-surface via-congress-blue/90 to-congress-blue/45"
            aria-hidden="true"
          />

          <div className="relative z-10 max-w-7xl mx-auto px-page-margin py-24 lg:py-28">
            <div className="max-w-2xl flex flex-col items-start gap-6">
              <div className="flex items-center gap-3">
                <span className="w-8 h-0.5 bg-scooter" aria-hidden="true" />
                <span className="font-mono text-mono-sm text-cornflower tracking-wider uppercase">
                  TrustMesh // Confidence Portal
                </span>
              </div>

              <h1 className="font-display text-display-lg-mobile md:text-display-lg text-light-on-primary text-balance">
                Know when your agent should hesitate.
              </h1>

              <p className="font-body text-body-lg text-light-inverse-on-surface max-w-prose text-pretty">
                Calibrated checkpoint evaluate scores and auditable Trust Cards
                before every high-impact agent action.
              </p>

              <div className="pt-2 flex flex-wrap items-center gap-4">
                <button
                  type="button"
                  onClick={() => onNavigate(signedIn ? "setup" : "register")}
                  className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded bg-light-surface-container-lowest text-congress-blue hover:bg-light-surface-container-low focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cornflower transition-colors duration-state-change ease-state-change"
                >
                  <span className="font-label text-label-lg">
                    {signedIn ? "View setup" : "Get API key"}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => onNavigate("live")}
                  className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded bg-light-inverse-surface/70 text-light-on-primary border border-cornflower hover:bg-congress-blue focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cornflower transition-colors duration-state-change ease-state-change"
                >
                  <span className="font-label text-label-lg">Open live agent</span>
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">
                    arrow_forward
                  </span>
                </button>
              </div>
            </div>
          </div>
        </section>

        <section className="w-full bg-steel-surface py-section">
          <div className="max-w-7xl mx-auto px-page-margin flex flex-col gap-10">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-steel-border pb-6">
              <div className="flex flex-col gap-2">
                <h2 className="font-headline text-headline-lg-mobile md:text-headline-lg text-light-on-surface text-balance">
                  Evaluation Sectors
                </h2>
                <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
                  Three operational modules to score checkpoints, inspect live
                  runtime hesitation, and audit judge verdicts.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-sm bg-scooter" aria-hidden="true" />
                <span className="font-mono text-mono-sm text-congress-blue tabular-nums">
                  API v2.4 // READY
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 items-stretch">
              <button
                type="button"
                onClick={() => onNavigate(signedIn ? "setup" : "register")}
                className="group h-full text-left bg-light-surface-container-lowest border border-steel-border hover:border-congress-blue rounded p-8 flex flex-col justify-between gap-8 transition-colors duration-state-change ease-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue"
              >
                <div className="flex flex-col gap-4">
                  <div className="flex items-center justify-between border-b border-steel-border pb-3">
                    <span className="font-mono text-mono-sm text-congress-blue tabular-nums">
                      01 // CHECKPOINT
                    </span>
                    <span
                      className="material-symbols-outlined text-title-lg text-light-on-surface-variant group-hover:text-congress-blue transition-colors duration-state-change ease-state-change"
                      aria-hidden="true"
                    >
                      arrow_outward
                    </span>
                  </div>
                  <h3 className="font-headline text-headline-md text-light-on-surface group-hover:text-congress-blue transition-colors duration-state-change ease-state-change">
                    Evaluate
                  </h3>
                  <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                    Submit agent state and tool payloads to receive deterministic
                    confidence scores and escalation thresholds.
                  </p>
                </div>
                <div className="pt-4 border-t border-steel-border flex items-center justify-between">
                  <span className="font-label text-label-lg text-congress-blue">
                    Open Evaluate
                  </span>
                  <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                    tau ≥ 0.84
                  </span>
                </div>
              </button>

              <button
                type="button"
                onClick={() => onNavigate("live")}
                className="group h-full text-left bg-light-surface-container-lowest border border-steel-border hover:border-congress-blue rounded p-8 flex flex-col justify-between gap-8 transition-colors duration-state-change ease-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue"
              >
                <div className="flex flex-col gap-4">
                  <div className="flex items-center justify-between border-b border-steel-border pb-3">
                    <span className="font-mono text-mono-sm text-congress-blue tabular-nums">
                      02 // RUNTIME
                    </span>
                    <span
                      className="material-symbols-outlined text-title-lg text-light-on-surface-variant group-hover:text-congress-blue transition-colors duration-state-change ease-state-change"
                      aria-hidden="true"
                    >
                      arrow_outward
                    </span>
                  </div>
                  <h3 className="font-headline text-headline-md text-light-on-surface group-hover:text-congress-blue transition-colors duration-state-change ease-state-change">
                    Live agent
                  </h3>
                  <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                    Observe step-by-step hesitation triggers, fallback routing, and
                    live Trust Card generation in production sandboxes.
                  </p>
                </div>
                <div className="pt-4 border-t border-steel-border flex items-center justify-between">
                  <span className="font-label text-label-lg text-congress-blue">
                    Launch Live agent
                  </span>
                  <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                    18ms p95
                  </span>
                </div>
              </button>

              <button
                type="button"
                onClick={() => onNavigate("compare")}
                className="group h-full text-left bg-light-surface-container-lowest border border-steel-border hover:border-congress-blue rounded p-8 flex flex-col justify-between gap-8 transition-colors duration-state-change ease-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue"
              >
                <div className="flex flex-col gap-4">
                  <div className="flex items-center justify-between border-b border-steel-border pb-3">
                    <span className="font-mono text-mono-sm text-congress-blue tabular-nums">
                      03 // VERIFICATION
                    </span>
                    <span
                      className="material-symbols-outlined text-title-lg text-light-on-surface-variant group-hover:text-congress-blue transition-colors duration-state-change ease-state-change"
                      aria-hidden="true"
                    >
                      arrow_outward
                    </span>
                  </div>
                  <h3 className="font-headline text-headline-md text-light-on-surface group-hover:text-congress-blue transition-colors duration-state-change ease-state-change">
                    Judge demo
                  </h3>
                  <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                    Compare ungated baseline trajectories against TrustMesh-verified
                    runs with side-by-side Trust Card verdicts.
                  </p>
                </div>
                <div className="pt-4 border-t border-steel-border flex items-center justify-between">
                  <span className="font-label text-label-lg text-congress-blue">
                    View Judge demo
                  </span>
                  <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                    Trust Card v2
                  </span>
                </div>
              </button>
            </div>
          </div>
        </section>
      </main>

      <footer className="w-full bg-light-surface-container-lowest border-t border-steel-border">
        <div className="max-w-7xl mx-auto px-page-margin py-5 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="font-headline text-label-lg text-congress-blue">TrustMesh</span>
            <span className="text-light-outline-variant" aria-hidden="true">
              |
            </span>
            <span className="font-body text-label-sm text-light-on-surface-variant">
              AI Agent Confidence Evaluation Portal
            </span>
          </div>

          <div className="flex items-center gap-6">
            <span className="font-label text-label-sm text-light-on-surface-variant">
              Documentation
            </span>
            <span className="font-label text-label-sm text-light-on-surface-variant">
              Trust Cards
            </span>
            <span className="font-label text-label-sm text-light-on-surface-variant">
              API Status
            </span>
            <span className="font-body text-label-sm text-light-on-surface-variant">
              © 2026 TrustMesh Systems
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
