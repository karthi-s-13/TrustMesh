import { useEffect, useState } from "react";

const WORD_MS = 28;

export default function StreamingAnswer({
  text = "",
  animate = true,
  followUps = [],
  onFollowUp,
}) {
  const tokens = (text || "").split(/(\s+)/).filter(Boolean);
  const [count, setCount] = useState(animate ? 0 : tokens.length);
  const done = count >= tokens.length;

  useEffect(() => {
    setCount(animate ? 0 : tokens.length);
  }, [text, animate, tokens.length]);

  useEffect(() => {
    if (!animate || done) return undefined;
    const t = setTimeout(() => setCount((c) => c + 1), WORD_MS);
    return () => clearTimeout(t);
  }, [animate, count, done]);

  return (
    <div>
      <p className="stream-answer">
        {tokens.slice(0, count).join("")}
        {!done ? <span className="stream-cursor" /> : null}
      </p>
      {done && followUps.length ? (
        <div className="follow-ups">
          <h4>Follow-ups</h4>
          {followUps.map((item) => (
            <button
              key={item}
              type="button"
              className="follow-up"
              onClick={() => onFollowUp?.(item)}
            >
              <svg
                width="11"
                height="11"
                viewBox="0 0 24 24"
                fill="none"
                stroke="var(--ink-3)"
                strokeWidth="2"
              >
                <path d="M9 10l-5 5 5 5" />
                <path d="M20 4v7a4 4 0 0 1-4 4H4" />
              </svg>
              {item}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
