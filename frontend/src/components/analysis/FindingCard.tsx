/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
export function FindingCard({ type, risk }: { type: string; risk: string }) {
  return <div className="rounded-md border border-line p-3 text-sm"><strong>{type}</strong><span className="ml-3 text-danger">{risk}</span><p className="mt-1 text-slate-600">confidence 0.91 / human review pending</p></div>;
}
