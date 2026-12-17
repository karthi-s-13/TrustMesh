export default function RouteBadge({ route }) {
  const r = String(route || "unknown").toLowerCase();
  const cls =
    r === "answer" || r === "resolved"
      ? "badge-answer"
      : r === "verify"
        ? "badge-verify"
        : r === "escalate" || r === "failed" || r === "unresolved"
          ? "badge-escalate"
          : r === "clarify" ||
              r === "handoff" ||
              r === "needs_clarification" ||
              r === "running"
            ? "badge-clarify"
            : "badge-neutral";
  return <span className={`badge ${cls}`}>{r}</span>;
}
