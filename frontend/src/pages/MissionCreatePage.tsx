/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { useState } from "react";
import { createMission, downloadQgcPlan } from "../api/missionApi";
import { NaturalLanguageMissionInput } from "../components/mission/NaturalLanguageMissionInput";
import { RouteSummaryCard } from "../components/mission/RouteSummaryCard";
import { PreflightChecklist } from "../components/mission/PreflightChecklist";
import { MissionPlanCard } from "../components/mission/MissionPlanCard";
import { ApprovalDialog } from "../components/approval/ApprovalDialog";

export function MissionCreatePage({ onResult }: { onResult: (result: Record<string, unknown>) => void }) {
  const [plan, setPlan] = useState<Record<string, unknown> | undefined>();
  async function submit(message: string) {
    const result = (await createMission(message)) as Record<string, unknown>;
    setPlan(result);
    onResult(result);
  }
  async function downloadPlan() {
    await downloadQgcPlan(plan);
  }
  return (
    <div className="space-y-4">
      <NaturalLanguageMissionInput onSubmit={submit} />
      <div className="flex items-center justify-between rounded-md border border-line bg-white p-3">
        <div>
          <div className="text-sm font-medium text-slate-900">QGC Plan Review</div>
          <div className="text-xs text-slate-500">Download a draft .plan file for manual review in QGroundControl. No upload or vehicle command is sent.</div>
        </div>
        <button onClick={downloadPlan} className="rounded-md bg-skyops px-3 py-2 text-sm font-medium text-white">
          Download QGC Plan
        </button>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <RouteSummaryCard plan={plan} />
        <PreflightChecklist />
      </div>
      <MissionPlanCard />
      <ApprovalDialog />
    </div>
  );
}
