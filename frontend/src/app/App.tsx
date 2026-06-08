/*
 * SkyOps detailed comment: SkyOps source module with comments describing its role in the MVP dashboard, agent orchestration, mock-tool safety model, or operator workflow.
 */
import { type ReactNode, useEffect, useState } from "react";
import { DashboardLayout } from "./layout/DashboardLayout";
import { DashboardPage } from "../pages/DashboardPage";
import { MissionCreatePage } from "../pages/MissionCreatePage";
import { MissionPage } from "../pages/MissionPage";
import { FlightMonitorPage } from "../pages/FlightMonitorPage";
import { FleetPage } from "../pages/FleetPage";
import { AnalysisPage } from "../pages/AnalysisPage";
import { ReportPage } from "../pages/ReportPage";
import { ApprovalPage } from "../pages/ApprovalPage";
import { AuditLogPage } from "../pages/AuditLogPage";
import { SettingsPage } from "../pages/SettingsPage";
import type { DashboardSummary, PageKey } from "../types";
import { getDashboardSummary } from "../api/dashboardApi";

const fallbackSummary: DashboardSummary = {
  active_missions: 3,
  online_drones: 5,
  pending_approvals: 2,
  high_risk_alerts: 1,
  fleet: [],
  recent_missions: [],
  recommendations: [],
  audit_logs: [],
};

export function App() {
  const [page, setPage] = useState<PageKey>("dashboard");
  const [summary, setSummary] = useState<DashboardSummary>(fallbackSummary);
  const [copilotResult, setCopilotResult] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    getDashboardSummary().then(setSummary).catch(() => setSummary(fallbackSummary));
  }, [copilotResult]);

  const pages: Record<PageKey, ReactNode> = {
    dashboard: <DashboardPage summary={summary} onResult={setCopilotResult} />,
    missions: <MissionPage />,
    "mission-create": <MissionCreatePage onResult={setCopilotResult} />,
    flight: <FlightMonitorPage />,
    fleet: <FleetPage fleet={summary.fleet} />,
    analysis: <AnalysisPage />,
    reports: <ReportPage />,
    approvals: <ApprovalPage />,
    audit: <AuditLogPage />,
    settings: <SettingsPage />,
  };

  return (
    <DashboardLayout page={page} onNavigate={setPage} summary={summary} onCopilotResult={setCopilotResult}>
      {pages[page]}
    </DashboardLayout>
  );
}
