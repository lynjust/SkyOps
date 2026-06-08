/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { MissionPlanCard } from "../components/mission/MissionPlanCard";
import { RouteSummaryCard } from "../components/mission/RouteSummaryCard";
import { PreflightChecklist } from "../components/mission/PreflightChecklist";
import { downloadQgcPlan } from "../api/missionApi";

export function MissionPage() {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between rounded-md border border-line bg-white p-3">
        <div>
          <div className="text-sm font-medium text-slate-900">QGC Plan Review</div>
          <div className="text-xs text-slate-500">Export a draft QGroundControl .plan file for manual review only.</div>
        </div>
        <button onClick={() => downloadQgcPlan()} className="rounded-md bg-skyops px-3 py-2 text-sm font-medium text-white">
          Download QGC Plan
        </button>
      </div>
      <div className="grid grid-cols-2 gap-4"><MissionPlanCard /><RouteSummaryCard /><PreflightChecklist /></div>
    </div>
  );
}
