export default function TaskRows({ rows = [], onOpen }) {
  return (
    <div className="task-list">
      {rows.map((row, i) => (
        <div
          key={row.id}
          className="task-card"
          style={{ animationDelay: `${i * 60}ms` }}
        >
          <button
            type="button"
            className="task-main"
            onClick={() => onOpen?.(row.id)}
          >
            <span
              className={`task-badge ${
                row.status === "running" || row.live
                  ? "run"
                  : row.success ||
                      row.status === "resolved" ||
                      row.status === "answered"
                    ? "ok"
                    : "bad"
              }`}
            >
              {row.status === "running" || row.live
                ? null
                : row.success ||
                    row.status === "resolved" ||
                    row.status === "answered"
                  ? "✓"
                  : "×"}
            </span>
            <span className="task-title">{row.title}</span>
            <span className="task-meta">{row.amount || row.summary || ""}</span>
            <span
              className={`task-pill ${
                row.live || row.status === "running"
                  ? "run"
                  : row.success ||
                      row.status === "resolved" ||
                      row.status === "answered"
                    ? "ok"
                    : "bad"
              }`}
            >
              {row.live || row.status === "running"
                ? "Running"
                : row.success ||
                    row.status === "resolved" ||
                    row.status === "answered"
                  ? "Completed"
                  : row.status || "Failed"}
            </span>
          </button>
        </div>
      ))}
    </div>
  );
}
