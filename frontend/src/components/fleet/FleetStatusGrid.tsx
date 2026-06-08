/*
 * SkyOps detailed comment: Defines a reusable SkyOps dashboard component. The component is intentionally small and typed so pages can compose operational views consistently.
 */
export function FleetStatusGrid({ fleet }: { fleet: Array<Record<string, unknown>> }) {
  const rows = fleet.length ? fleet : [{ drone_id: "uav_001", name: "SkyOps-01", status: "online", battery_percent: 92 }];
  return <div className="grid grid-cols-3 gap-3">{rows.map((drone) => <div key={String(drone.drone_id)} className="panel p-4"><div className="font-semibold">{String(drone.name)}</div><div className="mt-2 text-sm text-slate-600">{String(drone.status)} / Battery {String(drone.battery_percent)}%</div></div>)}</div>;
}
