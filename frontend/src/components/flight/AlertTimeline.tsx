/*
 * SkyOps detailed comment: Displays the simulated flight alert timeline. It is
 * a static MVP view that explains why the copilot recommends operator approval.
 */
export function AlertTimeline() {
  return <div className="panel p-4"><h3 className="mb-3 font-semibold">Alert Timeline</h3><div className="space-y-2 text-sm"><div>09:10 Battery 55%, telemetry stable</div><div className="text-danger">09:20 Battery 32%, wind 8.5 m/s, return-to-home approval recommended</div></div></div>;
}