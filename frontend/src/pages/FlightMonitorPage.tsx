/*
 * SkyOps detailed comment: Defines a top-level dashboard page. This page assembles domain-specific cards and controls so operators can inspect missions, fleet state, approvals, reports, or incoming commands.
 */
import { useState } from "react";
import { submitTelemetry } from "../api/telemetryApi";
import { AlertTimeline } from "../components/flight/AlertTimeline";
import { FlightActionRecommendation } from "../components/flight/FlightActionRecommendation";
import { MissionMapPlaceholder } from "../components/flight/MissionMapPlaceholder";
import { RiskScoreCard } from "../components/flight/RiskScoreCard";
import { TelemetryPanel } from "../components/flight/TelemetryPanel";
import { ApprovalDialog } from "../components/approval/ApprovalDialog";

const telemetry = { battery_percent: 32, distance_to_home_m: 2300, wind_speed_mps: 8.5, link_quality: 61, current_waypoint: 31, total_waypoints: 42 };

export function FlightMonitorPage() {
  const [result, setResult] = useState<Record<string, unknown>>();
  async function runMonitor() {
    setResult((await submitTelemetry(telemetry)) as Record<string, unknown>);
  }
  return (
    <div className="space-y-4">
      <MissionMapPlaceholder />
      <TelemetryPanel telemetry={telemetry} />
      <button onClick={runMonitor} className="rounded-md bg-skyops px-3 py-2 text-sm text-white">提交模拟遥测事件</button>
      <div className="grid grid-cols-3 gap-4">
        <RiskScoreCard result={result} />
        <FlightActionRecommendation result={result} />
        <AlertTimeline />
      </div>
      <ApprovalDialog />
    </div>
  );
}
