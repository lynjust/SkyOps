/*
 * SkyOps detailed comment: Displays the route draft returned by the mission
 * planning agent. These values are draft-only until an operator approves them.
 */
export function RouteSummaryCard({ plan }: { plan?: Record<string, unknown> }) {
  return (
    <div className="panel p-4">
      <h3 className="mb-3 font-semibold">Generated Route Summary</h3>
      <div className="grid grid-cols-2 gap-3 text-sm">
        <div>Route type: {String(plan?.route_type ?? "grid")}</div>
        <div>Altitude: {String(plan?.altitude_m ?? 80)} m</div>
        <div>Waypoints: {String(plan?.waypoint_count ?? 42)}</div>
        <div>Duration: {String(plan?.estimated_duration_min ?? 38)} min</div>
        <div>Battery use: {String(plan?.estimated_battery_usage_percent ?? 52)}%</div>
        <div>Risk: {String(plan?.risk_level ?? "medium")}</div>
      </div>
    </div>
  );
}