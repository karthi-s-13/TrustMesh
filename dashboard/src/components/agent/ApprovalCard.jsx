import { useEffect, useRef, useState } from "react";

export default function ApprovalCard({
  questions = [],
  onSubmitted,
  onSkip,
  labels = {},
}) {
  const t = {
    skip: "Skip",
    continue: "Continue",
    send: "Send",
    customPlaceholder: "Something else…",
    sentMessage: "Answers sent",
    ...labels,
  };
  const list = questions.length
    ? questions
    : [{ q: "How should the agent proceed?", type: "radio", options: ["Continue investigating", "Stop here"] }];

  const [qi, setQi] = useState(0);
  const [answers, setAnswers] = useState({});
  const [custom, setCustom] = useState({});
  const [sent, setSent] = useState(false);
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  if (sent) {
    return (
      <div className="approval-sent">
        <span className="task-pill ok">{t.sentMessage}</span>
      </div>
    );
  }

  const q = list[qi];
  const last = qi === list.length - 1;
  const selected = answers[qi] || [];
  const hasAnswer = selected.length > 0 || Boolean(custom[qi]?.trim());

  function toggle(index) {
    const type = q.type || "radio";
    setAnswers((cur) => {
      const picked = cur[qi] || [];
      const next =
        type === "radio"
          ? [index]
          : picked.includes(index)
            ? picked.filter((x) => x !== index)
            : [...picked, index];
      return { ...cur, [qi]: next };
    });
    if ((q.type || "radio") === "radio") {
      setCustom((c) => ({ ...c, [qi]: "" }));
      clearTimeout(timer.current);
      timer.current = setTimeout(() => {
        if (last) finish();
        else setQi((x) => Math.min(list.length - 1, x + 1));
      }, 420);
    }
  }

  function finish() {
    clearTimeout(timer.current);
    setSent(true);
    const resolved = {};
    list.forEach((item, i) => {
      const idxs = answers[i] || [];
      const picks = idxs.map((n) => item.options[n]).filter(Boolean);
      if (custom[i]?.trim()) picks.push(custom[i].trim());
      resolved[item.q] = picks;
    });
    onSubmitted?.(resolved);
  }

  function advance() {
    if (!hasAnswer) return;
    if (last) finish();
    else setQi((x) => x + 1);
  }

  return (
    <div className="approval-card">
      <div className="approval-body">
        <div className="approval-q">{q.q}</div>
        <div className="approval-options">
          {(q.options || []).map((option, i) => {
            const on = selected.includes(i);
            return (
              <button
                key={option}
                type="button"
                className={`approval-option${on ? " on" : ""}`}
                aria-pressed={on}
                onClick={() => toggle(i)}
              >
                <span className={`approval-mark ${(q.type || "radio") === "check" ? "box" : "dot"}`}>
                  {on ? ((q.type || "radio") === "check" ? "✓" : "") : null}
                </span>
                {option}
              </button>
            );
          })}
          <input
            className="approval-custom"
            value={custom[qi] || ""}
            placeholder={t.customPlaceholder}
            onChange={(e) => {
              setCustom((c) => ({ ...c, [qi]: e.target.value }));
              if ((q.type || "radio") === "radio") setAnswers((a) => ({ ...a, [qi]: [] }));
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && hasAnswer) {
                e.preventDefault();
                advance();
              }
            }}
          />
        </div>
      </div>
      <div className="approval-foot">
        <span className="approval-step mono">
          {qi + 1} / {list.length}
        </span>
        <div className="row-actions">
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => (last ? onSkip?.() : setQi((x) => x + 1))}
          >
            {t.skip}
          </button>
          <button type="button" className="btn btn-primary btn-sm" disabled={!hasAnswer} onClick={advance}>
            {last ? t.send : t.continue}
          </button>
        </div>
      </div>
    </div>
  );
}
