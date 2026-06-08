/*
 * SkyOps detailed comment: Shared TypeScript type definitions for the dashboard. These types keep page navigation and backend summary payloads consistent across components.
 */
export type PageKey = "dashboard" | "missions" | "mission-create" | "flight" | "fleet" | "analysis" | "reports" | "approvals" | "audit" | "settings";

export type DashboardSummary = {
  active_missions: number;
  online_drones: number;
  pending_approvals: number;
  high_risk_alerts: number;
  fleet: Array<Record<string, unknown>>;
  recent_missions: Array<Record<string, string>>;
  recommendations: Array<Record<string, string>>;
  audit_logs: Array<Record<string, unknown>>;
};
