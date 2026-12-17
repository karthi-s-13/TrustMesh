export default function BrandMark({ className = "", light = false, onClick }) {
  const Tag = onClick ? "button" : "span";
  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick}
      className={`flex items-center gap-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue rounded-sm ${className}`}
    >
      <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
        <rect width="28" height="28" rx="2" fill="#024D87" />
        <path d="M7 9H21V12H15.5V20H12.5V12H7V9Z" fill="#FFFFFF" />
        <rect x="18" y="17" width="3" height="3" fill="#3CC4DA" />
      </svg>
      <span
        className={`font-headline text-title-lg tracking-tight ${
          light ? "text-light-on-primary" : "text-congress-blue"
        }`}
      >
        TrustMesh
      </span>
    </Tag>
  );
}
