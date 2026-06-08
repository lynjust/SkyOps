/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
export function RiskFilter() {
  return <select className="rounded-md border border-line px-3 py-2 text-sm"><option>All Risk Levels</option><option>High</option><option>Medium</option><option>Low</option></select>;
}
