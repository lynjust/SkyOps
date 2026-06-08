/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
export function ReportSummaryCard() {
  return <div className="panel p-4"><h3 className="font-semibold">Finding Summary / Risk Summary</h3><p className="mt-2 text-sm">High: 1 / Medium: 1 / Status: draft / Agent generated summary ready.</p></div>;
}
