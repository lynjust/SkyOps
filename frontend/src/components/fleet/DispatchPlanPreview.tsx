/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
export function DispatchPlanPreview() {
  return <div className="panel p-4"><h3 className="font-semibold">Dispatch Plan Preview</h3><p className="mt-2 text-sm">task_001 assigned to uav_001 from dock_A because thermal payload and battery margin are available.</p></div>;
}
