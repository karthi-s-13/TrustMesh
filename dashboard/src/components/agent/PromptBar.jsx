import { useEffect, useRef, useState } from "react";

const CHIPS = [
  "Which services are unhealthy right now, and why?",
  "What does api-service depend on?",
  "Summarize the last errors in api-service logs.",
  "Is postgres-primary healthy? Show evidence.",
];

export default function PromptBar({
  onSend,
  disabled = false,
  placeholder = "Ask the PocketOS agent…",
  chips = CHIPS,
  initialValue = "",
}) {
  const [draft, setDraft] = useState(initialValue || "");
  const ref = useRef(null);
  const canSend = draft.trim().length > 0 && !disabled;

  useEffect(() => {
    if (initialValue) {
      setDraft(initialValue);
      ref.current?.focus?.();
    }
  }, [initialValue]);

  function send() {
    if (!canSend) return;
    const text = draft.trim();
    setDraft("");
    onSend?.(text);
  }

  return (
    <div className="prompt-bar">
      <textarea
        ref={ref}
        value={draft}
        disabled={disabled}
        placeholder={placeholder}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            send();
          }
        }}
      />
      <div className="prompt-chips">
        {chips.map((chip) => (
          <button
            key={chip}
            type="button"
            className="prompt-chip"
            disabled={disabled}
            onClick={() => setDraft(chip)}
          >
            {chip.length > 36 ? `${chip.slice(0, 36)}…` : chip}
          </button>
        ))}
      </div>
      <div className="prompt-bar-foot">
        <span
          className="mono"
          style={{ fontSize: "11.5px", color: "var(--ink-3)" }}
        >
          gemini · flash-lite · read-only tools
        </span>
        <button
          type="button"
          className="prompt-send"
          disabled={!canSend}
          aria-label="Send"
          onClick={send}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
          >
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </button>
      </div>
    </div>
  );
}
