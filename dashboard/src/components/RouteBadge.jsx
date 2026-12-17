export default function RouteBadge({ route }) {
  const r = String(route || "unknown").toLowerCase();
  const cls =
    r === "answer"
      ? "badge-answer"
      : r === "verify"
        ? "badge-verify"
        : r === "escalate"
          ? "badge-escalate"
          : r === "clarify" || r === "handoff"
            ? "badge-clarify"
            : "badge-neutral";
  return <span className={`badge ${cls}`}>{r}</span>;
}
