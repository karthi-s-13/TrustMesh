import { useState } from "react";

export default function SearchList({
  items = [],
  labels = {},
  onPick,
  onQueryChange,
  maxIdle = 6,
}) {
  const [query, setQuery] = useState("");
  const copy = {
    placeholder: "Search…",
    ariaLabel: "Search",
    emptyTitle: "No results found",
    emptyHint: "Adjust your search to try again",
    ...labels,
  };
  const results = query
    ? items.filter((i) => String(i).toLowerCase().includes(query.toLowerCase()))
    : items.slice(0, maxIdle);
  const empty = query.length > 2 && results.length === 0;

  function setQ(next) {
    setQuery(next);
    onQueryChange?.(next);
  }

  return (
    <div className="search-list">
      <div className="search-list-field">
        <svg
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="var(--ink-3)"
          strokeWidth="2"
          strokeLinecap="round"
          aria-hidden
        >
          <circle cx="11" cy="11" r="7" />
          <path d="M21 21l-4.3-4.3" />
        </svg>
        <input
          value={query}
          onChange={(e) => setQ(e.target.value)}
          placeholder={copy.placeholder}
          aria-label={copy.ariaLabel}
        />
        {query ? (
          <button
            type="button"
            aria-label="Clear search"
            className="search-clear"
            onClick={() => setQ("")}
          >
            ×
          </button>
        ) : null}
      </div>
      {empty ? (
        <div className="search-empty">
          <strong>{copy.emptyTitle}</strong>
          <span>{copy.emptyHint}</span>
        </div>
      ) : (
        <div className="search-results">
          {results.map((item) => (
            <button
              key={item}
              type="button"
              className="search-result"
              onClick={() => {
                setQ(item);
                onPick?.(item);
              }}
            >
              {item}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
