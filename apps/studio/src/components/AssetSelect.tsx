import type { ProjectSnapshot } from "../types";

export default function AssetSelect({
  value,
  kind,
  snapshot,
  onChange,
}: {
  value: string | null | undefined;
  kind: "image" | "audio" | "font";
  snapshot: ProjectSnapshot;
  onChange: (value: string | null) => void;
}) {
  const candidates = snapshot.assets.assets.filter((asset) => asset.kind === kind);
  const current = value || "";
  const known = candidates.some((asset) => asset.path === current);
  return (
    <select value={current} onChange={(event) => onChange(event.target.value || null)}>
      <option value="">(none)</option>
      {current && !known && <option value={current}>Unregistered: {current}</option>}
      {candidates.map((asset) => (
        <option key={asset.id} value={asset.path}>
          {asset.name} · {asset.path}
        </option>
      ))}
    </select>
  );
}
