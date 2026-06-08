/*
 * SkyOps detailed comment: Defines the top operational status bar. It keeps the
 * mission count, fleet state, alert count, approval backlog, and safety message
 * visible above every dashboard page.
 */
import { AlertTriangle, CheckCircle2, ClipboardList, Plane } from "lucide-react";
import type { DashboardSummary } from "../../types";

export function TopStatusBar({ summary }: { summary: DashboardSummary }) {
  const items = [
    ["Active Missions", summary.active_missions, <ClipboardList size={17} />],
    ["Online Drones", summary.online_drones, <Plane size={17} />],
    ["High Risk Alerts", summary.high_risk_alerts, <AlertTriangle size={17} />],
    ["Pending Approvals", summary.pending_approvals, <CheckCircle2 size={17} />],
  ];
  return (
    <header className="flex h-16 items-center justify-between border-b border-line bg-white px-5">
      <div className="flex items-center gap-3 text-sm font-medium text-ink">
        {items.map(([label, value, icon]) => (
          <div key={String(label)} className="flex items-center gap-2 rounded-md border border-line px-3 py-2">
            {icon}
            <span className="text-slate-600">{label}</span>
            <strong>{String(value)}</strong>
          </div>
        ))}
      </div>
      <div className="max-w-[520px] text-right text-xs text-danger">AI provides planning, analysis, and recommendations only. Safety-critical flight actions require authorized human confirmation.</div>
    </header>
  );
}