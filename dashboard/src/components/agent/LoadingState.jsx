import { useEffect, useState } from "react";

const CHEVRON = Array.from({ length: 9 }, (_, i) => {
  const r = Math.floor(i / 3);
  const c = i % 3;
  return (c + Math.abs(r - 1)) * 90;
});

function useElapsed(active) {
  const [ds, setDs] = useState(0);
  useEffect(() => {
    if (!active) return undefined;
    const t = setInterval(() => setDs((d) => d + 1), 100);
    return () => clearInterval(t);
  }, [active]);
  const total = ds / 10;
  if (total < 60) return `${total.toFixed(1)}s`;
  return `${Math.floor(total / 60)}m ${(total % 60).toFixed(1)}s`;
}

export default function LoadingState({
  label = "Working",
  active = true,
  startedAt,
}) {
  const elapsed = useElapsed(active);
  const display =
    startedAt && !active
      ? formatDuration(Date.now() - new Date(startedAt).getTime())
      : elapsed;

  return (
    <div className="agent-loader" role="status">
      <span className="agent-loader-grid" aria-hidden>
        {CHEVRON.map((delay, index) => (
          <span
            key={index}
            className="agent-loader-cell"
            style={{
              opacity: active ? 0.15 : 0.2,
              animation: active
                ? `pixel-on 650ms ease-in-out ${delay}ms infinite`
                : "none",
            }}
          />
        ))}
      </span>
      {active ? (
        <span className="agent-shimmer">{label}</span>
      ) : (
        <span className="think-done">{label}</span>
      )}
      <span className="agent-elapsed">{display}</span>
    </div>
  );
}

function formatDuration(ms) {
  const total = Math.max(0, ms) / 1000;
  if (total < 60) return `${total.toFixed(1)}s`;
  return `${Math.floor(total / 60)}m ${(total % 60).toFixed(1)}s`;
}
