function TrustMeshMark({ size = 28 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="7" fill="#024D87" />
      <g
        stroke="#FFFFFF"
        strokeWidth="1.6"
        strokeLinecap="round"
        opacity="0.92"
      >
        <path d="M8 10.5h16" />
        <path d="M8 16h16" />
        <path d="M8 21.5h16" />
        <path d="M10.5 8v16" />
        <path d="M16 8v16" />
        <path d="M21.5 8v16" />
      </g>
      <circle cx="10.5" cy="10.5" r="2.1" fill="#FFFFFF" />
      <circle cx="21.5" cy="21.5" r="2.1" fill="#FFFFFF" />
      <circle cx="10.5" cy="21.5" r="2.1" fill="#FFFFFF" />
      <circle cx="21.5" cy="10.5" r="2.1" fill="#FFFFFF" />
      <circle cx="16" cy="16" r="3.35" fill="#3CC4DA" />
      <circle cx="16" cy="16" r="1.35" fill="#024D87" />
    </svg>
  );
}

export default function BrandMark({ className = "", light = false, onClick }) {
  const Tag = onClick ? "button" : "span";
  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick}
      className={`flex items-center gap-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-congress-blue rounded-sm ${className}`}
    >
      <TrustMeshMark size={28} />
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

export { TrustMeshMark };
