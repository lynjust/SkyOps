/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { DispatchPlanPreview } from "../components/fleet/DispatchPlanPreview";
import { DockCard } from "../components/fleet/DockCard";
import { DroneCard } from "../components/fleet/DroneCard";
import { FleetStatusGrid } from "../components/fleet/FleetStatusGrid";

export function FleetPage({ fleet }: { fleet: Array<Record<string, unknown>> }) {
  return <div className="space-y-4"><FleetStatusGrid fleet={fleet} /><div className="grid grid-cols-3 gap-4"><DroneCard /><DockCard /><div className="panel p-4"><h3 className="font-semibold">Battery Health Placeholder</h3><p className="mt-2 text-sm">Pack health normal / cycle count tracked in future adapter.</p></div></div><DispatchPlanPreview /></div>;
}
