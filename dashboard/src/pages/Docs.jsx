import DocsShell from "../docs/DocsShell";

export default function Docs({ initialPageId = "overview", onNavigate }) {
  return <DocsShell initialPageId={initialPageId} onNavigateApp={onNavigate} />;
}
