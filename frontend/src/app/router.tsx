/*
 * SkyOps detailed comment: SkyOps source module with comments describing its role in the MVP dashboard, agent orchestration, mock-tool safety model, or operator workflow.
 */
import type { PageKey } from "../types";

export const routes: Array<{ key: PageKey; label: string }> = [
  { key: "dashboard", label: "Dashboard 总览" },
  { key: "missions", label: "Mission 任务" },
  { key: "flight", label: "Flight Monitor 飞行监控" },
  { key: "fleet", label: "Fleet 机队" },
  { key: "analysis", label: "Analysis 数据分析" },
  { key: "reports", label: "Reports 报告" },
  { key: "approvals", label: "Approvals 审批" },
  { key: "audit", label: "Audit Logs 审计" },
  { key: "settings", label: "Settings 设置" },
];
