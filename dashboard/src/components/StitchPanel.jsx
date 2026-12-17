export default function StitchPanel({
  eyebrow,
  title,
  description,
  meta,
  children,
  className = "",
}) {
  return (
    <section
      className={`flex-1 bg-light-surface-container-lowest border border-steel-border rounded p-8 flex flex-col gap-6 ${className}`}
    >
      {(eyebrow || title || description || meta) && (
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 border-b border-steel-border pb-5">
          <div className="flex flex-col gap-1 min-w-0">
            {eyebrow ? (
              <span className="font-mono text-mono-sm text-congress-blue tracking-wider uppercase">
                {eyebrow}
              </span>
            ) : null}
            {title ? (
              <h2 className="font-headline text-headline-md text-light-on-surface">
                {title}
              </h2>
            ) : null}
            {description ? (
              <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
                {description}
              </p>
            ) : null}
          </div>
          {meta ? (
            <span className="font-mono text-mono-sm text-congress-blue tabular-nums shrink-0">
              {meta}
            </span>
          ) : null}
        </div>
      )}
      <div className="min-w-0 flex-1">{children}</div>
    </section>
  );
}
